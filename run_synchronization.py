#!/usr/bin/env python3
# Nome programma: run_synchronization.py
# Data creazione: 2026-11-12
# Data ultima modifica: 2026-11-12
# Creatore: MaxDel & AI
# Note: Esecuzione periodica con configurazione dinamica e rotazione dei log.
"""Servizio periodico: una sola sincronizzazione alla volta, senza dipendere dal login."""
import argparse
import configparser
import logging
from logging.handlers import RotatingFileHandler
import math
from pathlib import Path
import signal
import subprocess
import sys
import threading

BASE = Path(__file__).resolve().parent
CONFIG = BASE / 'synchronization.conf'


def read_interval():
    """Legge la pausa in secondi; solleva ValueError per valori non finiti o inferiori a 1."""
    config = configparser.ConfigParser()
    with CONFIG.open(encoding='utf-8') as stream:
        config.read_file(stream)
    interval = config.getfloat('service', 'interval_seconds', fallback=1)
    if not math.isfinite(interval) or interval < 1:
        raise ValueError('interval_seconds deve essere finito e almeno 1 secondo')
    return interval


def configure_logging():
    """Crea log locali con limite 10 MiB per file e cinque copie, più invio al journal."""
    directory = BASE / 'logs'
    directory.mkdir(mode=0o750, exist_ok=True)
    handler = RotatingFileHandler(directory / 'synchronization.log',
                                  maxBytes=10 * 1024 * 1024, backupCount=5,
                                  encoding='utf-8')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[handler, logging.StreamHandler()])


def main():
    """Avvia il ciclo; SIGTERM/SIGINT interrompono anche il processo figlio.

    Rilegge la pausa a ogni ciclo; una configurazione errata conserva l'ultimo valore
    valido. Gli errori di sincronizzazione sono registrati e ritentati al ciclo dopo.
    --check valida solo la configurazione locale, senza aprire database o creare log.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    try:
        interval = read_interval()
    except (OSError, ValueError, configparser.Error) as exc:
        print(f'Configurazione non valida ({type(exc).__name__})', file=sys.stderr)
        return 1
    if args.check:
        print(f'Configurazione valida: intervallo {interval:g} secondi')
        return 0
    configure_logging()
    stopped = threading.Event()
    child = None

    def stop(signum, frame):
        """Richiede l'arresto e termina il figlio per non lasciare trasferimenti orfani."""
        stopped.set()
        if child is not None and child.poll() is None:
            child.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    logging.info('Servizio avviato; pausa iniziale %g secondi', interval)
    invalid = False
    while not stopped.is_set():
        try:
            current = read_interval()
            if current != interval or invalid:
                logging.info('Configurazione caricata; pausa %g secondi', current)
            interval, invalid = current, False
        except (OSError, ValueError, configparser.Error) as exc:
            if not invalid:
                logging.error('Configurazione non valida (%s); mantengo pausa %g secondi',
                              type(exc).__name__, interval)
            invalid = True
        try:
            child = subprocess.Popen([sys.executable, str(BASE / 'sync_work_unit_state.py')],
                                     cwd=BASE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True)
            # Copre anche un arresto arrivato durante la creazione del figlio.
            if stopped.is_set():
                child.terminate()
            output, _ = child.communicate()
            for line in output.splitlines():
                logging.info('%s', line)
            if child.returncode and not stopped.is_set():
                logging.error('Sincronizzazione fallita (exit=%s); nuovo tentativo fra %g secondi',
                              child.returncode, interval)
        except OSError as exc:
            logging.error('Avvio sincronizzazione fallito (%s)', type(exc).__name__)
        finally:
            child = None
        stopped.wait(interval)
    logging.info('Servizio arrestato')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
