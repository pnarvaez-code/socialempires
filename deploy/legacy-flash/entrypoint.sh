#!/bin/sh
# Genera la lista blanca a partir de GAME_URL y arranca Xvfb + Firefox + noVNC.
set -eu
origin=$(printf '%s' "$GAME_URL" | sed -E 's#^(https?://[^/]+).*#\1#')
case "$origin" in http://*|https://*) ;; *) echo "GAME_URL inválida: $GAME_URL" >&2; exit 1 ;; esac

# Flash Player: sin actualizaciones ni desinstalación por EOL; solo el origen del juego
# (EnableAllowList / AllowListURLPattern: Flash Player 32 Administration Guide).
cat > /etc/adobe/mms.cfg <<CFG
AutoUpdateDisable=1
SilentAutoUpdateEnable=0
EOLUninstallDisable=1
EnableAllowList=1
AllowListURLPattern=$origin/
CFG

# Firefox: sin actualizaciones, sin telemetría, Flash solo en el origen del juego
# y navegación bloqueada fuera de ese origen.
# Los patrones de WebsiteFilter no admiten puerto: se usa esquema+host.
pattern=$(printf '%s' "$origin" | sed -E 's#:[0-9]+$##')
sed -e "s#__ORIGIN__#$origin#g" -e "s#__PATTERN__#$pattern#g" /opt/legacy/policies.json.template > /opt/firefox/distribution/policies.json

profile="$HOME/profile"
mkdir -p "$profile"
cp /opt/legacy/user.js "$profile/user.js"

Xvfb :99 -screen 0 1280x800x24 -nolisten tcp &
sleep 1
x11vnc -display :99 -localhost -forever -shared -nopw -quiet &
websockify --web /usr/share/novnc 0.0.0.0:6080 127.0.0.1:5900 &
exec /opt/firefox/firefox --no-remote --profile "$profile" --kiosk "$GAME_URL"
