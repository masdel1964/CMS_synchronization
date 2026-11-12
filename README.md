# Sincronizzazione scanner → portale

Creatore: MaxDel & AI. Creazione e ultima modifica: 2026-11-12.

`sync_work_unit_state.py` copia SCN_work_unit_state in PRD_work_unit_state.
Il `.env` locale è copiato da `/home/master/scan-machine/.env`, con permessi 600.
Le variabili PORTALE_DB_* e SCANNER_DB_* dell'ambiente hanno precedenza.

Esecuzione con le dipendenze già presenti nello scanner:

```bash
/home/master/scan-machine/.venv/bin/python /home/master/synchronization/sync_work_unit_state.py --check
/home/master/scan-machine/.venv/bin/python /home/master/synchronization/sync_work_unit_state.py
```

Per un ambiente indipendente installare `requirements.txt` in un virtualenv.
`--batch-size 500` controlla il numero di righe per transazione.
Ogni esecuzione termina; per aggiornamenti continui richiamarla da cron o timer.

Sono selezionate soltanto le righe con is_transferred=false. L'UUID source_event_id
identifica l'evento e permette di aggiornare intervalli già trasferiti senza duplicarli.
Per le vecchie righe senza UUID viene assegnato un UUID deterministico basato su
nome database e ID sorgente: non riutilizzare gli ID dopo una ricreazione dello scanner.
ID numerici e colonne year/month/week sono generati dalla destinazione.
Le anagrafiche macchina, stato e reparto devono essere già allineate.

Ogni lotto mantiene bloccate le righe sorgenti fino al commit sul portale, poi
imposta is_transferred=true e conferma lo scanner. Non è una transazione distribuita:
un'interruzione fra i commit lascia il flag false, e l'esecuzione successiva ripete
l'upsert in sicurezza. Le successive modifiche dello scanner riaprono il trasferimento.
Un lock impedisce esecuzioni concorrenti dello script. Sovrapposizioni con storico
preesistente o violazioni di vincoli fermano il lotto senza cancellare dati o marcare
righe come trasferite. Exit code 0 per successo, 1 per errore.

`--check` verifica connessioni, colonne e conta i record pendenti senza scritture;
non verifica preventivamente tutte le compatibilità dei dati o i permessi di scrittura.
