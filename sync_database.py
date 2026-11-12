# -----------------------------------------------------------------------------
# Nome programma: sync_database.py
# Data creazione: 2026-11-12
# Data ultima modifica: 2026-11-12
# Creatore: MaxDel & AI
# Note: Lettura del file .env e apertura delle connessioni PostgreSQL condivise dal progetto.
# -----------------------------------------------------------------------------
"""Configurazione condivisa dei database per tutti i programmi del progetto."""
import os
from pathlib import Path

# Percorso assoluto derivato dal modulo, non dalla directory di lancio.
ENV_FILE = Path(__file__).resolve().parent / '.env'


def database_options(database, application_name):
    """Costruisce i parametri libpq per portale oppure scanner senza aprire connessioni.
    Carica il .env del progetto indipendentemente dalla directory corrente; l’ambiente
    ha precedenza e l’interpolazione è disattivata per mantenere letterali le password.
    Verifica i parametri obbligatori e include sslmode soltanto se configurato."""
    from dotenv import dotenv_values

    if database not in ('portale', 'scanner'):
        raise ValueError('Database non riconosciuto')
    # Le variabili già presenti nell'ambiente hanno precedenza sul file.
    # Nessuna espansione ${...}: password e valori restano letterali.
    values = {**dotenv_values(ENV_FILE, interpolate=False), **os.environ}
# I due gruppi PORTALE_DB_* e SCANNER_DB_* restano separati nello stesso file.
    prefix = database.upper() + '_DB_'
    def value(key, default=None):
        """Cerca un parametro con il prefisso del database selezionato e applica il default."""
        return values.get(prefix + key, default)
    options = {
        'host': value('HOST', '127.0.0.1'),
        'port': int(value('PORT', '5432')),
        'dbname': value('NAME', database),
        'user': value('USER'),
        'password': value('PASSWORD'),
        'connect_timeout': int(value('CONNECT_TIMEOUT', '5')),
        'application_name': application_name,
    }
    if not all(options.values()):
        raise ValueError(f'Completare i parametri {prefix} in .env o nell’ambiente')
    if value('SSLMODE'):
        options['sslmode'] = value('SSLMODE')
    return options


def connect(database, application_name):
    """Apre una connessione psycopg usando le opzioni condivise e application_name.
    Il chiamante gestisce chiusura e transazioni; nessun parametro riservato viene stampato."""
    import psycopg
    return psycopg.connect(**database_options(database, application_name))
