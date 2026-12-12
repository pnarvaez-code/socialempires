# Navegador legado AISLADO con Flash Player nativo para Social Empires.
#
#   Firefox 84.0 (último con NPAPI/Flash) + Flash Player 32.0.0.371 NPAPI (último
#   sin el bloqueo de fin de vida) dentro de Xvfb, accesible por noVNC en el
#   navegador del anfitrión: http://127.0.0.1:6080/vnc.html
#
# Flash Player no se descarga automáticamente: Adobe retiró sus URLs. Copiá
# flash_player_npapi_linux.x86_64.tar.gz (32.0.0.371, del Flash Player Archive
# de archive.org) en esta carpeta y pasá su SHA-256 como argumento de build.
# Ver COMPATIBILITY.md → "Modo legado en Docker".
FROM debian:bookworm-slim

ARG FIREFOX_VERSION=84.0
ARG FLASH_TARBALL=flash_player_npapi_linux.x86_64.tar.gz
ARG FLASH_SHA256

RUN test -n "$FLASH_SHA256" || { echo "Falta --build-arg FLASH_SHA256=<sha256 del tarball de Flash 32.0.0.371>"; exit 1; }

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl bzip2 \
        xvfb x11vnc novnc websockify \
        libgtk-3-0 libgtk2.0-0 libdbus-glib-1-2 libnss3 libasound2 libxt6 libx11-xcb1 \
        libpci3 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Firefox 84 verificado contra el SHA256SUMS publicado por Mozilla.
RUN set -eu; base="https://ftp.mozilla.org/pub/firefox/releases/${FIREFOX_VERSION}"; \
    curl -fsSLo /tmp/firefox.tar.bz2 "$base/linux-x86_64/en-US/firefox-${FIREFOX_VERSION}.tar.bz2"; \
    curl -fsSLo /tmp/SHA256SUMS "$base/SHA256SUMS"; \
    expected=$(grep " linux-x86_64/en-US/firefox-${FIREFOX_VERSION}.tar.bz2\$" /tmp/SHA256SUMS | cut -d' ' -f1); \
    echo "$expected  /tmp/firefox.tar.bz2" | sha256sum -c -; \
    tar -xjf /tmp/firefox.tar.bz2 -C /opt; rm /tmp/firefox.tar.bz2 /tmp/SHA256SUMS

COPY ${FLASH_TARBALL} /tmp/flash.tar.gz
RUN set -eu; echo "${FLASH_SHA256}  /tmp/flash.tar.gz" | sha256sum -c -; \
    mkdir -p /tmp/flash /usr/lib/mozilla/plugins; tar -xzf /tmp/flash.tar.gz -C /tmp/flash; \
    install -m 0644 /tmp/flash/libflashplayer.so /usr/lib/mozilla/plugins/libflashplayer.so; \
    rm -rf /tmp/flash /tmp/flash.tar.gz

COPY policies.json.template user.js entrypoint.sh /opt/legacy/
RUN chmod 0755 /opt/legacy/entrypoint.sh \
    && mkdir -p /etc/adobe /opt/firefox/distribution \
    && useradd --create-home --uid 10001 player \
    && chown player /etc/adobe /opt/firefox/distribution

USER player
ENV DISPLAY=:99 GAME_URL=http://socialempires:8000/
EXPOSE 6080
ENTRYPOINT ["/opt/legacy/entrypoint.sh"]
