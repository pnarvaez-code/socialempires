#!/usr/bin/env bash
# Activa «¿Olvidaste tu contraseña?»: pregunta desde qué correo se envían los enlaces,
# manda un mensaje de prueba y comprueba que el juego en marcha ya lo usa.
#
#   bash oci/correo.sh
#
# La contraseña no se ve al escribirla y solo se guarda en saves/correo.json, en este servidor.
set -Eeuo pipefail
APP_DIR="${APP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$APP_DIR"
SERVICE="${SERVICE:-$(grep -lsE "^(WorkingDirectory|ExecStart)=.*$APP_DIR(/|\$| )" /etc/systemd/system/*.service 2>/dev/null \
    | xargs -r grep -LsE 'uvicorn|backup|duckdns' | head -1 | xargs -r basename || true)}"
pid=$([[ -z "$SERVICE" ]] || systemctl show -p MainPID --value "$SERVICE")
[[ "${pid:-0}" != 0 ]] || { echo "No encuentro en marcha el servicio de $APP_DIR; indica SERVICE=nombre.service" >&2; exit 1; }
# El archivo solo lo puede leer quien lo crea, así que debe crearlo el usuario del servicio.
owner=$(ps -o user:64= -p "$pid" | tr -d ' ')
if [[ "$owner" == "$(id -un)" ]]; then
    python3 tools/configurar_correo.py
else
    sudo -u "$owner" python3 tools/configurar_correo.py
fi
pids=$(paste -sd'|' "/sys/fs/cgroup$(systemctl show -p ControlGroup --value "$SERVICE")/cgroup.procs" 2>/dev/null || echo "$pid")
port=$(sudo ss -ltnpH | grep -E "pid=($pids)," | awk '{print $4}' | sed 's/.*://' | sort -un | head -1 || true)
if curl -fsS --max-time 15 "http://127.0.0.1:${port:-5050}/api/html5/site" | grep -qE '"recovery": *true'; then
    echo "Comprobado: el juego ya envía los enlaces. Pruébalo en «¿Olvidaste tu contraseña?»."
else
    echo "Guardado, pero el juego aún no lo usa. Reinícialo con:  sudo systemctl restart $SERVICE" >&2
    exit 1
fi
