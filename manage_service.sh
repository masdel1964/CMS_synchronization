#!/usr/bin/env bash
# Nome programma: manage_service.sh
# Data creazione: 2026-11-12
# Data ultima modifica: 2026-11-12
# Creatore: MaxDel & AI
# Note: Installazione e gestione del servizio di sistema; install richiede root.
set -euo pipefail
base_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
service_name=cms-synchronization.service
case "${1:-help}" in
  install)
    if [[ $EUID -ne 0 ]]; then
      echo "Eseguire: sudo bash $base_dir/manage_service.sh install" >&2
      exit 1
    fi
    # Il controllo è di sola lettura: nessun trasferimento prima dell'avvio del servizio.
    /home/master/scan-machine/.venv/bin/python "$base_dir/run_synchronization.py" --check
    /home/master/scan-machine/.venv/bin/python "$base_dir/sync_work_unit_state.py" --check
    install -m 644 "$base_dir/$service_name" "/etc/systemd/system/$service_name"
    systemctl daemon-reload
    systemctl enable --now "$service_name"
    ;;
  start|stop|restart|status)
    systemctl "$1" "$service_name"
    ;;
  disable)
    systemctl disable --now "$service_name"
    ;;
  logs)
    journalctl -u "$service_name" -f
    ;;
  *)
    echo "Uso: $0 {install|start|stop|restart|status|disable|logs}"
    ;;
esac
