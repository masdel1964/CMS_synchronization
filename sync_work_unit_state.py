#!/usr/bin/env python3
# Nome programma: sync_work_unit_state.py
# Data creazione: 2026-11-12
# Data ultima modifica: 2026-11-12
# Creatore: MaxDel & AI
# Note: Allineamento incrementale dello storico scanner verso il portale.
"""Trasferisce intervalli nuovi e modificati; usare --check per sole letture."""
import argparse
import logging
from uuid import UUID, uuid5

from psycopg import sql
from psycopg.rows import dict_row
from sync_database import connect

SOURCE = 'public."SCN_work_unit_state"'
TARGET = 'public."PRD_work_unit_state"'
COLUMNS = ('work_unit_id', 'state_id', 'area_id', 'started_at', 'ended_at',
           'last_observed_at', 'source', 'quality', 'is_simulated',
           'source_event_id', 'created_at', 'updated_at')
# Namespace fisso per rendere ripetibili anche i trasferimenti di vecchie righe senza UUID.
NAMESPACE = UUID('977fdb6b-b1e1-4b94-b435-579098d4df11')


def transfer_batch(scanner, portale, batch_size):
    """Copia un lotto e restituisce il numero di righe confermate.

    Mantiene il lock delle righe scanner fino alla conferma: una scansione concorrente
    potrà poi modificarle e rimettere il flag a false. Il commit destinazione precede
    quello sorgente; dopo un arresto fra i due commit l'upsert per UUID è ripetibile.
    Gli errori annullano il lotto non confermato e risalgono al chiamante.
    """
    with scanner.transaction():
        with scanner.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(f'''SELECT id, {', '.join(COLUMNS)} FROM {SOURCE}
                WHERE is_transferred IS FALSE ORDER BY started_at, id
                LIMIT %s FOR UPDATE''', (batch_size,)).fetchall()
        if not rows:
            return 0
        with portale.transaction():
            # Serializza gli scrittori sullo storico durante il lotto e limita le attese.
            portale.execute("SET LOCAL lock_timeout = '10s'")
            portale.execute(f'LOCK TABLE {TARGET} IN SHARE ROW EXCLUSIVE MODE')
            for row in rows:
                if row['source_event_id'] is None:
                    row['source_event_id'] = uuid5(
                        NAMESPACE, f"{scanner.info.dbname}:SCN_work_unit_state:{row['id']}")
                    scanner.execute(f'UPDATE {SOURCE} SET source_event_id=%s WHERE id=%s',
                                    (row['source_event_id'], row['id']))
                # id e campi calendario sono generati dal portale, non copiati.
                query = sql.SQL('''INSERT INTO {} ({}) VALUES ({})
                    ON CONFLICT (source_event_id) DO UPDATE SET {}''').format(
                    sql.SQL(TARGET),
                    sql.SQL(', ').join(map(sql.Identifier, COLUMNS)),
                    sql.SQL(', ').join(sql.Placeholder() for _ in COLUMNS),
                    sql.SQL(', ').join(sql.SQL('{} = EXCLUDED.{}').format(
                        sql.Identifier(c), sql.Identifier(c))
                        for c in COLUMNS if c != 'source_event_id'))
                portale.execute(query, [row[c] for c in COLUMNS])
        # Il portale ha completato il commit prima di marcare la sorgente.
        scanner.execute(f'UPDATE {SOURCE} SET is_transferred=true WHERE id = ANY(%s)',
                        ([row['id'] for row in rows],))
    return len(rows)


def main():
    """Valida le opzioni, apre i database e trasferisce una fotografia dei lotti pendenti.

    Un lock advisory di sessione impedisce due esecuzioni contemporanee dello script.
    --check verifica connessioni e colonne senza modificare dati. Restituisce exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-size', type=int, default=500)
    parser.add_argument('--check', action='store_true', help='Verifica configurazione senza scritture')
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error('--batch-size deve essere positivo')
    try:
        with connect('scanner', 'sync_work_unit_state') as scanner, \
                connect('portale', 'sync_work_unit_state') as portale:
            scanner.autocommit = True
            portale.autocommit = True
            if args.check:
                scanner.execute(f'SELECT id, is_transferred, {", ".join(COLUMNS)} FROM {SOURCE} LIMIT 0')
                portale.execute(f'SELECT id, {", ".join(COLUMNS)} FROM {TARGET} LIMIT 0')
                pending = scanner.execute(f'SELECT count(*) FROM {SOURCE} WHERE is_transferred IS FALSE').fetchone()[0]
                logging.info('Connessioni e colonne verificate. Record da trasferire: %s', pending)
                return 0
            if not scanner.execute('SELECT pg_try_advisory_lock(20261112, 1)').fetchone()[0]:
                logging.error('Sincronizzazione già in esecuzione.')
                return 1
            # Limita il lavoro a un numero finito di lotti anche con scanner continuamente attivo.
            pending = scanner.execute(f'SELECT count(*) FROM {SOURCE} WHERE is_transferred IS FALSE').fetchone()[0]
            total = 0
            for _ in range((pending + args.batch_size - 1) // args.batch_size):
                count = transfer_batch(scanner, portale, args.batch_size)
                total += count
                if not count:
                    break
            logging.info('Record trasferiti e confermati: %s', total)
        return 0
    except Exception as exc:
        # Non stampare messaggi PostgreSQL: possono contenere dati e parametri riservati.
        logging.error('Sincronizzazione interrotta (%s, SQLSTATE=%s). I lotti già confermati restano salvati.',
                      type(exc).__name__, getattr(exc, 'sqlstate', None))
        return 1


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    raise SystemExit(main())
