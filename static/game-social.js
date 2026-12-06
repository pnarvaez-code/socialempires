/* The social channel is independent of the Flash save protocol. */
(function () {
    'use strict';

    const permanentSessionErrors = new Set([
        'authentication_required', 'invalid_session', 'session_expired', 'invalid_csrf', 'not_player',
    ]);

    class SocialError extends Error {
        constructor(code, message, uncertain = false) {
            super(message);
            this.code = code;
            this.uncertain = uncertain;
        }
    }

    function readReply(reply) {
        if (reply && reply.ok === true && reply.data && typeof reply.data === 'object') return reply.data;
        if (reply && reply.ok === false && reply.error && typeof reply.error.code === 'string') {
            throw new SocialError(reply.error.code, reply.error.message || 'No se pudo completar la operación.');
        }
        throw new SocialError('invalid_reply', 'La respuesta del servidor no pudo confirmarse.', true);
    }

    class SocialTransport {
        constructor(csrf) {
            this.csrf = csrf;
            this.pending = new Map();
            this.counter = 0;
            this.attempts = 0;
            this.active = false;
            this.authenticated = false;
        }

        identify() {
            this.counter += 1;
            return Date.now().toString(36) + '-' + this.counter.toString(36);
        }

        start() {
            this.active = true;
            this.connect();
        }

        stop() {
            this.active = false;
            window.clearTimeout(this.retryTimer);
            this.retryTimer = null;
            if (this.socket) this.socket.close();
        }

        reconnect() {
            if (!this.active || this.retryTimer || this.sessionError || navigator.onLine === false) return;
            // Jitter keeps a network recovery from bringing back all sockets together.
            const delay = Math.min(30000, 1000 * (2 ** Math.min(this.attempts++, 5)));
            this.retryTimer = window.setTimeout(() => {
                this.retryTimer = null;
                this.connect();
            }, Math.round(delay * (0.75 + Math.random() * 0.25)));
        }

        connect() {
            if (!this.active || this.socket || this.retryTimer || this.sessionError ||
                    navigator.onLine === false || typeof WebSocket !== 'function') return;

            const address = new URL('/ws/social', window.location.href);
            address.protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            let socket;
            try {
                socket = new WebSocket(address.href);
            } catch (_) {
                this.reconnect();
                return;
            }

            this.socket = socket;
            const openTimeout = window.setTimeout(() => socket.close(), 8000);
            socket.addEventListener('open', async () => {
                window.clearTimeout(openTimeout);
                try {
                    await this.sendSocket('hello', {csrf: this.csrf});
                    if (this.socket !== socket || !this.active) return;
                    this.authenticated = true;
                    this.attempts = 0;
                    this.pingTimer = window.setInterval(async () => {
                        try {
                            await this.sendSocket('ping', {});
                        } catch (_) {
                            socket.close();
                        }
                    }, 20000);
                } catch (error) {
                    if (permanentSessionErrors.has(error.code)) this.sessionError = error;
                    socket.close();
                }
            });
            socket.addEventListener('message', event => {
                try {
                    const reply = JSON.parse(event.data);
                    const pending = reply && this.pending.get(reply.id);
                    if (pending) pending.settle(reply);
                } catch (_) {
                    socket.close();
                }
            });
            socket.addEventListener('error', () => socket.close());
            socket.addEventListener('close', () => {
                window.clearTimeout(openTimeout);
                window.clearInterval(this.pingTimer);
                this.socket = null;
                this.authenticated = false;
                for (const pending of this.pending.values()) {
                    pending.reject(new SocialError('connection_lost', 'Se interrumpió la conexión.', true));
                }
                this.reconnect();
            });
        }

        sendSocket(action, data) {
            return new Promise((resolve, reject) => {
                if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
                    reject(new SocialError('connection_lost', 'Se interrumpió la conexión.'));
                    return;
                }
                const id = this.identify();
                const finish = callback => value => {
                    window.clearTimeout(timer);
                    this.pending.delete(id);
                    callback(value);
                };
                const fail = finish(reject);
                const timer = window.setTimeout(() => fail(new SocialError(
                    'timeout', 'El servidor no respondió a tiempo.', true)), 8000);
                this.pending.set(id, {settle: finish(reply => {
                    try {
                        resolve(readReply(reply));
                    } catch (error) {
                        reject(error);
                    }
                }), reject: fail});
                try {
                    this.socket.send(JSON.stringify({id, action, data}));
                } catch (_) {
                    fail(new SocialError('connection_lost', 'No se pudo enviar la operación.', true));
                }
            });
        }

        async sendHttp(action, data) {
            if (typeof fetch !== 'function') {
                throw new SocialError('unsupported_browser', 'Abre el juego en un navegador con Ruffle para usar esta función.');
            }
            const reading = action === 'social.list';
            const controller = typeof AbortController === 'function' ? new AbortController() : null;
            const options = {credentials: 'same-origin', cache: 'no-store', redirect: 'error'};
            if (controller) options.signal = controller.signal;
            if (!reading) {
                options.method = 'POST';
                options.headers = {'Content-Type': 'application/json', 'X-CSRF-Token': this.csrf};
                options.body = JSON.stringify({id: this.identify(), action, data});
            }
            let timer;
            try {
                const timeout = new Promise((_, reject) => {
                    timer = window.setTimeout(() => {
                        if (controller) controller.abort();
                        reject(new SocialError('timeout', 'El servidor no respondió a tiempo.', !reading));
                    }, 8000);
                });
                const request = fetch('/api/social', options).then(response => {
                    if (response.status === 401 || response.redirected) {
                        throw new SocialError('authentication_required', 'Vuelve a iniciar sesión para usar esta función.');
                    }
                    return response.json().then(readReply);
                });
                return await Promise.race([request, timeout]);
            } catch (error) {
                if (error instanceof SocialError) throw error;
                throw new SocialError('connection_lost', 'El servidor no pudo confirmar la operación.', !reading);
            } finally {
                window.clearTimeout(timer);
            }
        }

        async request(action, data = {}) {
            if (this.sessionError) throw this.sessionError;
            try {
                if (!this.authenticated) return await this.sendHttp(action, data);
                try {
                    return await this.sendSocket(action, data);
                } catch (error) {
                    // A lost response does not mean a write was rolled back. Reads can use HTTP.
                    if (action === 'social.list' && error.uncertain) return await this.sendHttp(action, data);
                    throw error;
                }
            } catch (error) {
                if (permanentSessionErrors.has(error.code)) this.sessionError = error;
                throw error;
            }
        }
    }

    function getGameCall(name) {
        const player = window.socialEmpiresPlayer;
        if (player) {
            const api = typeof player.ruffle === 'function' ? player.ruffle() : player;
            if (typeof api.callExternalInterface === 'function') {
                return (...args) => api.callExternalInterface(name, ...args);
            }
        }
        // ExternalInterface publishes callbacks on the native browser plugin too.
        for (const id of ['flash-player', 'flash-player-fallback']) {
            const plugin = document.getElementById(id);
            if (plugin && typeof plugin[name] === 'function') return (...args) => plugin[name](...args);
        }
        return null;
    }

    function operationId() {
        if (window.crypto && typeof window.crypto.getRandomValues === 'function') {
            const bytes = window.crypto.getRandomValues(new Uint8Array(16));
            return Array.from(bytes, byte => ('0' + byte.toString(16)).slice(-2)).join('');
        }
        throw new SocialError('unsupported_browser', 'Este navegador no puede crear ataques. Abre el juego con Ruffle.');
    }

    const attackErrors = {
        not_ready: 'Espera a que cargue tu imperio e inténtalo desde Ataques.',
        busy: 'El juego está preparando una batalla o tiene una ventana abierta.',
        no_troops: 'Entrena tropas para poder atacar.',
        no_attacks: 'Ya utilizaste los ataques disponibles del juego.',
        invalid_opponent: 'El juego no pudo cargar este imperio.',
        unavailable: 'El juego no pudo abrir la batalla. Inténtalo desde Ataques.',
    };

    class SocialPanel {
        constructor(panel) {
            this.panel = panel;
            this.transport = new SocialTransport(panel.getAttribute('data-csrf'));
            this.status = document.getElementById('social-status');
            this.requests = document.getElementById('social-requests');
            this.friends = document.getElementById('social-friends');
            this.attacks = document.getElementById('social-attacks');
            this.openedAttacks = new Set();
            this.busy = false;

            panel.addEventListener('toggle', () => this.toggle());
            window.addEventListener('online', () => {
                if (!panel.open) return;
                this.transport.connect();
                this.refreshQuietly();
            });
            window.addEventListener('pagehide', () => this.stop());
            window.addEventListener('pageshow', event => {
                if (event.persisted && panel.open) this.toggle();
            });
            document.getElementById('social-refresh').addEventListener('click', () => this.run(async () => {
                await this.refresh();
                return 'Lista actualizada.';
            }));
            this.bindUsernameForm('social-friend-form', 'social-friend-username', async username => {
                await this.transport.request('friend.request', {username});
                await this.refreshAfterChange();
                return 'Solicitud registrada.';
            });
            this.bindUsernameForm('social-attack-form', 'social-attack-username', username => this.startAttack(username));
        }

        bindUsernameForm(form, inputId, task) {
            const input = document.getElementById(inputId);
            document.getElementById(form).addEventListener('submit', event => {
                event.preventDefault();
                this.run(async () => {
                    const username = input.value.trim().toLowerCase();
                    if (!/^[a-z0-9_]{3,32}$/.test(username)) {
                        throw new SocialError('invalid_username', 'Escribe un nombre de usuario válido.');
                    }
                    const message = await task(username);
                    input.value = '';
                    return message;
                });
            });
        }

        toggle() {
            if (!this.panel.open) {
                this.stop();
                return;
            }
            this.transport.start();
            if (this.refreshTimer) return;
            this.run(async () => {
                await this.refresh();
                return '';
            });
            this.refreshTimer = window.setInterval(() => this.refreshQuietly(), 30000 + Math.floor(Math.random() * 6000));
        }

        stop() {
            window.clearInterval(this.refreshTimer);
            this.refreshTimer = null;
            this.transport.stop();
        }

        async run(task) {
            if (this.busy) return;
            this.setBusy(true);
            this.announce('Procesando…');
            try {
                this.announce(await task());
            } catch (error) {
                let message = error instanceof SocialError ? error.message : 'No se pudo completar la operación.';
                if (error.uncertain) message += ' Actualiza la lista antes de volver a enviarla.';
                this.announce(message, true);
            } finally {
                this.setBusy(false);
            }
        }

        setBusy(busy) {
            this.busy = busy;
            this.panel.querySelectorAll('[data-social-action]').forEach(button => { button.disabled = busy; });
        }

        announce(message, error = false) {
            this.status.textContent = message;
            this.status.setAttribute('data-state', error ? 'error' : 'ok');
        }

        async refresh() {
            this.render(await this.transport.request('social.list'));
        }

        async refreshQuietly() {
            if (this.busy || this.refreshing || document.hidden || !this.panel.open) return;
            this.refreshing = true;
            try {
                const data = await this.transport.request('social.list');
                // Avoid overwriting a later user action with an earlier list response.
                if (!this.busy && this.panel.open) this.render(data);
            } catch (_) {
                // Leave the current list in place. Manual refresh will report connection errors.
            } finally {
                this.refreshing = false;
            }
        }

        async refreshAfterChange() {
            try {
                await this.refresh();
            } catch (_) {
                // An acknowledged change remains successful if reloading the list fails.
            }
        }

        checkGameReady() {
            let state;
            try {
                const read = getGameCall('readGameSettings');
                state = read && read();
            } catch (_) {
                throw new SocialError('bridge_unavailable', 'No se pudo conectar con el juego. Espera a que cargue.');
            }
            if (!state || !state.mapReady) {
                throw new SocialError('not_ready', 'Espera a que cargue tu imperio para iniciar un ataque.');
            }
            if (state.tutorial) {
                throw new SocialError('tutorial', 'Termina el tutorial antes de atacar otro imperio.');
            }
        }

        async startAttack(username) {
            this.checkGameReady();
            const result = await this.transport.request('attack.start', {username, request_id: operationId()});
            await this.refreshAfterChange();
            return this.openAttack(result.attack);
        }

        openAttack(attack) {
            if (!attack || !attack.opponent) {
                throw new SocialError('missing_opponent', 'Actualiza la lista de ataques para recuperar el rival.');
            }
            let result;
            try {
                const open = getGameCall('openSocialAttack');
                result = open && open(attack.opponent);
            } catch (_) {
                throw new SocialError('bridge_unavailable', 'El ataque está reservado. Puedes volver a abrirlo desde Ataques.');
            }
            if (!result || result.ok !== true) {
                const reason = result && result.reason;
                throw new SocialError('attack_not_opened', attackErrors[reason] || attackErrors.unavailable);
            }
            this.openedAttacks.add(attack.id);
            this.renderSocialAttacks(this.lastAttacks || []);
            const game = document.getElementById('game-frame') || document.getElementById('flash-viewport');
            if (game) game.scrollIntoView();
            return 'Elige el punto de entrada en el mapa del juego.';
        }

        addRow(list, label) {
            const row = document.createElement('li');
            const name = document.createElement('span');
            name.textContent = label;
            row.appendChild(name);
            list.appendChild(row);
            return row;
        }

        addButton(row, label, task) {
            const button = document.createElement('button');
            button.type = 'button';
            button.textContent = label;
            button.disabled = this.busy;
            button.setAttribute('data-social-action', '');
            button.addEventListener('click', () => this.run(task));
            row.appendChild(button);
        }

        render(data) {
            const serialized = JSON.stringify(data);
            if (serialized === this.lastRendered) return;
            this.lastRendered = serialized;
            const incoming = data.incoming || [];
            const outgoing = data.outgoing || [];
            this.requests.textContent = '';
            if (!incoming.length && !outgoing.length) this.addRow(this.requests, 'Sin solicitudes pendientes.');
            for (const request of incoming) {
                const row = this.addRow(this.requests, request.username);
                this.addButton(row, 'Aceptar', async () => {
                    await this.transport.request('friend.accept', {request_id: request.id});
                    await this.refreshAfterChange();
                    return 'Solicitud aceptada.';
                });
            }
            for (const request of outgoing) this.addRow(this.requests, request.username + ' · Enviada');
            this.friends.textContent = '';
            const friends = data.friends || [];
            if (!friends.length) this.addRow(this.friends, 'Aún no tienes amigos.');
            for (const friend of friends) {
                const row = this.addRow(this.friends, friend.username);
                this.addButton(row, 'Atacar amigo', () => this.startAttack(friend.username));
            }
            this.lastAttacks = data.attacks || [];
            this.renderSocialAttacks(this.lastAttacks);
        }

        renderSocialAttacks(attacks) {
            this.attacks.textContent = '';
            if (!attacks.length) this.addRow(this.attacks, 'Sin ataques activos.');
            for (const attack of attacks) {
                const description = attack.direction === 'incoming' ? 'Ataque de ' : 'Ataque contra ';
                const row = this.addRow(this.attacks, description + attack.username);
                if (attack.direction === 'incoming' || attack.status !== 'reserved' || this.openedAttacks.has(attack.id)) continue;
                if (attack.opponent) this.addButton(row, 'Abrir ataque', () => this.openAttack(attack));
                this.addButton(row, 'Cancelar', async () => {
                    await this.transport.request('attack.cancel', {attack_id: attack.id});
                    await this.refreshAfterChange();
                    return 'Ataque cancelado.';
                });
            }
        }
    }

    document.addEventListener('DOMContentLoaded', () => {
        const panel = document.getElementById('social-panel');
        if (!panel) return;
        const social = new SocialPanel(panel);
        // The in-game invite button can use the same accessible browser panel.
        window.gotoNeighbors = () => {
            panel.open = true;
            panel.scrollIntoView();
        };
        if (panel.open) social.toggle();
    });
}());
