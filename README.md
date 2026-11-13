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
Ogni esecuzione termina; il servizio periodico descritto sotto gestisce gli aggiornamenti continui.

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


## Servizio automatico e log

`run_synchronization.py` esegue una sincronizzazione alla volta. La pausa dalla
fine di un tentativo all'inizio del successivo è configurata in
`synchronization.conf`, campo `interval_seconds` (default 1 secondo, minimo 1;
ammessi decimali). Il file viene riletto a ogni ciclo senza riavviare il servizio.
La modifica durante una pausa già in corso entra in vigore al ciclo successivo.
Un file non valido all'avvio impedisce la partenza; durante l'esecuzione viene
registrato un errore e mantenuto l'ultimo intervallo valido. Dopo un errore di
sincronizzazione il servizio ritenta alla scadenza della pausa.

Con una pausa di 1 secondo il tempo fra due avvii è la durata del trasferimento
più 1 secondo. Non vengono avviati processi paralleli per recuperare ritardi.

Il servizio di sistema usa l'utente `master` e l'interprete dello scanner.
Installazione e attivazione all'avvio macchina (richiedono privilegi amministrativi):

```bash
sudo bash /home/master/synchronization/manage_service.sh install
```

L'installazione avvia subito i trasferimenti reali e abilita il servizio al boot,
anche senza login. Non occorre un timer systemd: il processo gestisce internamente
la pausa di un secondo, con arresto tramite systemd e riavvio automatico in caso
di errore del processo. Per gestione e diagnosi:

```bash
bash /home/master/synchronization/manage_service.sh status
sudo bash /home/master/synchronization/manage_service.sh stop
sudo bash /home/master/synchronization/manage_service.sh restart
sudo bash /home/master/synchronization/manage_service.sh disable
tail -f /home/master/synchronization/logs/synchronization.log
sudo journalctl -u cms-synchronization.service -f
```

I log locali sono `logs/synchronization.log` e i cinque archivi numerati `.1`–`.5`.
La rotazione è automatica ogni 10 MiB (circa 60 MiB complessivi), senza retention
fissa in giorni; i file persistono dopo il riavvio e sono esclusi da Git.
Anche le esecuzioni senza record pendenti sono registrate. Journald conserva inoltre
l'output secondo la propria configurazione di sistema. Le esecuzioni manuali dirette
di `sync_work_unit_state.py` scrivono solo nel terminale.

Verifiche senza trasferimenti:

```bash
/home/master/scan-machine/.venv/bin/python /home/master/synchronization/run_synchronization.py --check
/home/master/scan-machine/.venv/bin/python /home/master/synchronization/sync_work_unit_state.py --check
```
