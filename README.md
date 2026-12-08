![Social Empires](templates/img/logo.png "Social Empires logo")

# Social Empires — Servidor Privado y Proyecto de Preservación

Implementación y mantenimiento del servidor de **Social Empires**, basada en el proyecto de preservación de *The Social Emperors team*, con mejoras enfocadas en **cuentas persistentes**, **interfaz integrada de juego**, **compatibilidad con navegadores actuales**, **estabilidad del backend** y **rendimiento en producción**.

---

## Características principales

- **Inicio de sesión integrado al juego:** pantalla completa con temática de Social Empires para iniciar sesión o crear una cuenta nueva (usuario/correo y contraseña con protección CSRF) sin abrir pestañas adicionales.
- **Menú de engranaje (`⚙`) dentro de la aldea:** botón flotante siempre visible sobre el juego con acceso directo a:
  - Pantalla completa (`⛶`)
  - Recarga rápida de la aldea (`↻`)
  - Cierre de sesión seguro (`POST /logout` con token CSRF y vaciado previo de comandos pendientes)
- **Cuentas y progreso persistente:** sesiones seguras con control de versión, preferencias guardadas por cuenta y panel de administración.
- **Compatibilidad de assets y fuentes Flash:** resolución directa de rutas `/fonts/`, `/swf/` e `/images_new/`, alias de fuentes (`en ErasBold.swf` -> `en_ErasBold.swf`) y serialización JSON en `flashvars`.
- **Optimización para PC y móviles:** mejoras de fluidez, animaciones y controles táctiles en navegadores actuales (PC, Android e iOS).
- **Despliegue listo para producción:** arquitectura con **Nginx** como proxy inverso con caché de estáticos y **Gunicorn** aislado en `127.0.0.1:5050` gestionado por `systemd`.

---

## Cómo jugar

### Opción recomendada: ventana de escritorio sin pestañas web (Windows)

Podés abrir el juego como una aplicación independiente, sin barra de direcciones ni pestañas:

1. Hacé clic derecho en el escritorio -> **Nuevo** -> **Acceso directo**.
2. Pegá la ruta según tu navegador (reemplazando `IP_DEL_SERVIDOR` por la dirección de tu servidor):

- **Microsoft Edge:**

      "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --app=http://IP_DEL_SERVIDOR/

- **Google Chrome:**

      "C:\Program Files\Google\Chrome\Application\chrome.exe" --app=http://IP_DEL_SERVIDOR/

3. Nombralo **Social Empires** e iniciá sesión directamente dentro de la ventana.

### Desde navegador con Flash o extensión Ruffle

1. Abrí `http://IP_DEL_SERVIDOR/` en un navegador compatible con Flash (como [FlashBrowser](https://github.com/radubirsan/FlashBrowser/releases/latest)) o con la extensión de **Ruffle** instalada.
2. Iniciá sesión o creá tu cuenta en el panel central.
3. Usá el engranaje (**⚙**) en la esquina superior derecha para pantalla completa, recargar la aldea o cerrar sesión.

---

## Arquitectura en producción (Linux / Oracle Cloud)

| Componente | Configuración | Función |
| --- | --- | --- |
| **Nginx** | Puerto `80` (proxy inverso) | Expone el juego, sirve estáticos con caché (`max-age=604800`) y bloquea archivos ocultos (`/.env` -> `404`). |
| **Gunicorn (`gthread`)** | `127.0.0.1:5050`, 1 worker, 64 hilos, `keep-alive 5`, `timeout 120` | Ejecuta `server:app` en privado detrás de Nginx. |
| **systemd** | `socialempires.service` | Mantiene el servicio activo, reinicia ante fallos y guarda logs en `journalctl`. |

### Ejecución local rápida

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python3 server.py

Luego abrí `http://127.0.0.1:5050/` en tu navegador compatible.

---

## Documentación del repositorio

| Documento | Contenido |
| --- | --- |
| [CHANGELOG.md](CHANGELOG.md) | Historial detallado de actualizaciones y mejoras recientes. |
| [MULTIPLAYER.md](MULTIPLAYER.md) | Vecinos, continentes, rankings y PvP. |
| [PERFORMANCE.md](PERFORMANCE.md) | Rendimiento, caché y optimización del servidor. |
| [FLASH.md](FLASH.md) | Navegadores compatibles y reproducción Flash. |
| [LINUX.md](LINUX.md) | Instalación y ejecución en GNU/Linux. |
| [DOCKER.md](DOCKER.md) | Despliegue con Docker. |
| [RENDER.md](RENDER.md) | Despliegue en Render + Neon y cuentas de administrador. |
| [AZURE.md](AZURE.md) | Despliegue en Azure. |
| [RELEASES.md](RELEASES.md) | Versiones base del proyecto original. |

---

## Preservación digital y créditos

- Proyecto base por **The Social Emperors team** ([Discord](https://discord.gg/zW5gSbQJBw)).
- [Exemption to PCCPSACT (DMCA)](https://www.federalregister.gov/documents/2018/10/26/2018-23241/exemption-to-prohibition-on-circumvention-of-copyright-protection-systems-for-access-control)
- [EFGAMP](https://efgamp.eu/) · [UNESCO PERSIST](https://unescopersist.org/) · [The Internet Archive](https://archive.org/) · [BlueMaxima's Flashpoint](https://bluemaxima.org/flashpoint/) · [Adobe Flash Player Archive](https://archive.org/download/flashplayerarchive/)

---

## Licencia [![GPL v3](https://img.shields.io/badge/GPL%20v3-blue)](http://www.gnu.org/licenses/gpl-3.0)

    Social Empires preservation project.
    Copyright (C) 2022  The Social Emperors team
    See the GNU General Public License <https://www.gnu.org/licenses/>.
