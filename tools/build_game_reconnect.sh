#!/bin/sh
set -eu
: "${FFDEC_JAR:?Set FFDEC_JAR to ffdec.jar from JPEXS FFDec 26.6.0}"
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM
original=assets/flash/SocialEmpires0926bsec.swf
java -Xmx1400m -jar "$FFDEC_JAR" -selectclass managers.CommandManager -export script "$work" "$original"
python3 tools/patch_game_reconnect.py "$work/scripts/managers/CommandManager.as"
java -Xmx1400m -jar "$FFDEC_JAR" -replace "$original" "$work/reconnect.swf" \
  managers.CommandManager "$work/scripts/managers/CommandManager.as"
mv "$work/reconnect.swf" assets/flash/SocialEmpires0926bsec-reconnect.swf
