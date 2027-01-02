#!/usr/bin/env bash
# Instala la APK en un Android virtual, comprueba que el juego carga, que «atrás» no la cierra a la primera y que sin red avisa.
set -euo pipefail
apk=$1
app=org.duckdns.socialempires
image='system-images;android-34;google_apis;x86_64'
sdk="$ANDROID_HOME/cmdline-tools/latest/bin"
sudo chmod 666 /dev/kvm
yes | "$sdk/sdkmanager" --install "$image" emulator platform-tools > /dev/null
echo no | "$sdk/avdmanager" create avd -n prueba -k "$image" -d pixel_6 --force > /dev/null
export PATH="$ANDROID_HOME/platform-tools:$PATH"
"$ANDROID_HOME/emulator/emulator" -avd prueba -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect > "$RUNNER_TEMP/emulator.log" 2>&1 &
trap 'adb emu kill > /dev/null 2>&1 || true' EXIT
timeout 300 adb wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 2; done'

seen() {  # Espera a que la aplicación escriba algo en el registro.
  for _ in $(seq 60); do
    if adb logcat -d -s SocialEmpires | grep -q "$1"; then echo "bien: $2"; return; fi
    sleep 2
  done
  echo "FALLO: $2"; adb logcat -d | grep -i 'SocialEmpires\|chromium\|AndroidRuntime' | tail -60; exit 1
}
alive() { adb shell dumpsys activity activities | grep -q "ResumedActivity.*$app"; }

adb install -r "$apk"
adb logcat -c
adb shell am start -W -n "$app/.MainActivity" | grep Status
seen 'Pagina lista: Social Empires' 'el juego se abre'
sleep 8
alive && echo 'bien: sigue abierto'
adb shell input keyevent BACK
sleep 1
alive && echo 'bien: «atrás» una vez no lo cierra'
sleep 4
adb shell am force-stop "$app"
adb shell cmd connectivity airplane-mode enable
sleep 4
adb logcat -c
adb shell am start -W -n "$app/.MainActivity" > /dev/null
seen 'Sin conexion' 'sin internet enseña el aviso'
seen 'Pagina lista: Sin conexi' 'el aviso se ve'
if adb logcat -d | grep -q "FATAL EXCEPTION"; then adb logcat -d | grep -A20 'FATAL EXCEPTION'; exit 1; fi
