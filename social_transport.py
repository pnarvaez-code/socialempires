"""Authenticated HTTP and WebSocket transports for the social game service."""
import json
import os
import re
import secrets
import threading
import time
from collections import Counter, deque
from urllib.parse import urlsplit

from flask import jsonify, request, session
from flask_sock import Sock
from simple_websocket import ConnectionClosed
from werkzeug.exceptions import RequestEntityTooLarge

import social


MAX_FRAME = 8192
MAX_CONNECTION_AGE = 1800
MESSAGE_WINDOW = 10
MESSAGES_PER_WINDOW = 20
IDENTIFIER = re.compile(r'^[A-Za-z0-9_-]{1,64}$')


def error_packet(message_id, code, message, retry_after=None):
    error = {'code': code, 'message': message}
    if retry_after is not None:
        error['retry_after'] = retry_after
    return {'id': message_id, 'ok': False, 'error': error}


def reply(message_id, data):
    return {'id': message_id, 'ok': True, 'data': data}


def http_reply(packet, status=200):
    response = jsonify(packet)
    response.status_code = status
    response.cache_control.no_store = True
    retry_after = packet.get('error', {}).get('retry_after')
    if retry_after is not None:
        response.headers['Retry-After'] = str(retry_after)
    return response


def frame(value):
    if not isinstance(value, dict) or set(value) - {'id', 'action', 'data'}:
        return None
    message_id, action, data = value.get('id'), value.get('action'), value.get('data', {})
    if (not isinstance(message_id, str) or not IDENTIFIER.fullmatch(message_id)
            or not isinstance(action, str) or len(action) > 32 or not isinstance(data, dict)):
        return None
    return message_id, action, data


def socket_frame(sock, timeout):
    raw = sock.receive(timeout=timeout)
    if raw is None:
        return None, True
    if not isinstance(raw, str):
        return None, False
    try:
        return frame(json.loads(raw)), False
    except (ValueError, RecursionError):
        return None, False


def csrf_matches(received):
    expected = session.get('csrf')
    return (isinstance(expected, str) and bool(expected) and isinstance(received, str)
            and received.isascii() and len(received) <= 128 and secrets.compare_digest(expected, received))


def same_origin():
    try:
        origin = urlsplit(request.headers.get('Origin', ''))
        expected = urlsplit(os.environ.get('RENDER_EXTERNAL_URL') or request.host_url)
    except ValueError:
        return False
    expected_scheme = {'ws': 'http', 'wss': 'https'}.get(expected.scheme, expected.scheme)
    return (origin.scheme == expected_scheme and origin.netloc.lower() == expected.netloc.lower()
            and not origin.path and not origin.query and not origin.fragment)


def setup(app):
    transport = Sock(app)
    app.config['SOCK_SERVER_OPTIONS'] = {'ping_interval': 25, 'max_message_size': MAX_FRAME}
    # Production gthread sizing allows approximately 36 sockets and 12 HTTP requests
    # per worker. On smaller existing configurations, keep at least three threads free.
    threads = max(1, int(os.environ.get('GUNICORN_THREADS', '48')))
    capacity = min(36, max(1, threads - max(3, threads // 4)))
    socket_slots = Counter()
    slot_lock = threading.Lock()

    def service(user_id, version, message_id, action, data):
        if action == 'session.check':
            return error_packet(message_id, 'unknown_action', 'Acción no disponible.'), 400
        try:
            result = social.dispatch(action, user_id, data, session_version=version)
        except social.SocialError as exc:
            return error_packet(message_id, exc.code, exc.message, exc.retry_after), exc.status
        except Exception:
            app.logger.exception('Failed to process a social action')
            return error_packet(message_id, 'temporarily_unavailable', 'El servicio social está temporalmente ocupado.', 2), 503
        return reply(message_id, result), 200

    @app.route('/api/social', methods=['GET', 'POST'])
    def social_http():
        user_id = session.get('USERID')
        if not user_id:
            return http_reply(error_packet(None, 'authentication_required', 'Inicia sesión para continuar.'), 401)
        message_id, action, data = None, 'social.list', {}
        if request.method == 'POST':
            if not csrf_matches(request.headers.get('X-CSRF-Token')):
                return http_reply(error_packet(None, 'invalid_csrf', 'La sesión de la página venció.'), 403)
            request.max_content_length = MAX_FRAME
            try:
                parsed = frame(request.get_json(silent=True))
            except RequestEntityTooLarge:
                return http_reply(error_packet(None, 'message_too_large', 'La solicitud es demasiado grande.'), 413)
            except RecursionError:
                parsed = None
            if parsed is None:
                return http_reply(error_packet(None, 'invalid_message', 'La solicitud social es inválida.'), 400)
            message_id, action, data = parsed
        return http_reply(*service(user_id, session.get('session_version', 0), message_id, action, data))

    @app.before_request
    def protect_socket_upgrade():
        if request.endpoint == 'social_socket':
            if not session.get('USERID'):
                return http_reply(error_packet(None, 'authentication_required', 'Inicia sesión para continuar.'), 401)
            if not same_origin():
                return http_reply(error_packet(None, 'invalid_origin', 'El origen de esta conexión no es válido.'), 403)

    @transport.route('/ws/social')
    def social_socket(sock):
        user_id = session['USERID']
        version = session.get('session_version', 0)

        def send(packet):
            sock.send(json.dumps(packet, ensure_ascii=False, separators=(',', ':')))

        with slot_lock:
            reserved = sum(socket_slots.values()) < capacity and socket_slots[user_id] < 2
            if reserved:
                socket_slots[user_id] += 1
        try:
            if not reserved:
                send(error_packet(None, 'socket_capacity', 'Hay demasiadas conexiones abiertas.', 5))
                sock.close(reason=1013)
                return
            parsed, timed_out = socket_frame(sock, timeout=8)
            if timed_out or parsed is None or parsed[1] != 'hello' or not csrf_matches(parsed[2].get('csrf')):
                send(error_packet(parsed[0] if parsed else None, 'invalid_csrf', 'La conexión requiere una sesión válida.'))
                sock.close(reason=1008)
                return
            message_id = parsed[0]
            try:
                social.dispatch('session.check', user_id, {}, session_version=version)
            except social.SocialError as exc:
                send(error_packet(message_id, exc.code, exc.message, exc.retry_after))
                sock.close(reason=1008)
                return
            send(reply(message_id, {'type': 'welcome'}))
            started = time.monotonic()
            arrivals = deque()
            while time.monotonic() - started < MAX_CONNECTION_AGE:
                parsed, timed_out = socket_frame(sock, timeout=35)
                if timed_out:
                    continue  # Protocol Ping/Pong is handled by Flask-Sock.
                if parsed is None:
                    send(error_packet(None, 'invalid_message', 'La solicitud social es inválida.'))
                    sock.close(reason=1008)
                    return
                message_id, action, data = parsed
                now = time.monotonic()
                while arrivals and arrivals[0] <= now - MESSAGE_WINDOW:
                    arrivals.popleft()
                if len(arrivals) >= MESSAGES_PER_WINDOW:
                    send(error_packet(message_id, 'rate_limited', 'Demasiadas solicitudes. Espera unos segundos.', MESSAGE_WINDOW))
                    sock.close(reason=1008)
                    return
                arrivals.append(now)
                if action == 'ping':
                    send(reply(message_id, {'type': 'pong'}))
                    continue
                packet, status = service(user_id, version, message_id, action, data)
                send(packet)
                if status in (401, 403) and packet['error']['code'] in ('authentication_required', 'session_expired', 'not_player'):
                    sock.close(reason=1008)
                    return
            sock.close(reason=1001)
        except (ConnectionClosed, OSError):
            pass  # Normal disconnect: transactions finish before an acknowledgement is sent.
        except Exception:
            app.logger.exception('Unexpected social socket failure')
            try:
                sock.close(reason=1011)
            except (ConnectionClosed, OSError):
                pass
        finally:
            if reserved:
                with slot_lock:
                    socket_slots[user_id] -= 1
                    if not socket_slots[user_id]:
                        del socket_slots[user_id]
