#!/usr/bin/env python3
"""Run a 30-player WebSocket scenario against a disposable localhost server."""

import argparse
import asyncio
from contextlib import AsyncExitStack, contextmanager, nullcontext
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosedError, InvalidStatus, WebSocketException


ROOT = Path(__file__).resolve().parents[1]
PLAYER_COUNT = 30
HTTP = build_opener(ProxyHandler({}))


class ScenarioError(RuntimeError):
    """The test could not perform the scenario as expected."""


@dataclass(frozen=True)
class Player:
    username: str
    cookie: str
    csrf: str


@contextmanager
def temporary_postgres():
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    supplied = os.environ.get('SOCIAL_LOAD_POSTGRES_URL')
    if not supplied:
        raise ScenarioError('Define SOCIAL_LOAD_POSTGRES_URL con un servidor PostgreSQL local')
    try:
        options = conninfo_to_dict(supplied)
    except psycopg.ProgrammingError as error:
        raise ScenarioError('SOCIAL_LOAD_POSTGRES_URL es inválida') from error
    if ('service' in options or options.get('host') not in ('localhost', '127.0.0.1', '::1')):
        raise ScenarioError('La prueba PostgreSQL requiere un servidor en la interfaz local')
    # Pin hostaddr even if a shell has PGHOSTADDR set. Only the disposable
    # database gets application tables and test accounts.
    options['hostaddr'] = '::1' if options['host'] == '::1' else '127.0.0.1'
    options['dbname'] = 'postgres'
    options['connect_timeout'] = '5'
    name = 'social_load_' + uuid4().hex
    try:
        maintenance = psycopg.connect(make_conninfo(**options), autocommit=True)
    except psycopg.Error as error:
        raise ScenarioError('No se pudo conectar al PostgreSQL local') from error

    with maintenance:
        try:
            maintenance.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        except psycopg.Error as error:
            raise ScenarioError('El usuario de pruebas de PostgreSQL requiere permiso CREATEDB') from error
        try:
            yield make_conninfo(**{**options, 'dbname': name})
        finally:
            try:
                maintenance.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))
            except psycopg.Error as error:
                raise ScenarioError(f'No se pudo limpiar la base local de pruebas {name}') from error


def seed_players(directory, postgres_url):
    # Ignore production configuration and sign only disposable sessions.
    for name in ('DATABASE_URL', 'RENDER', 'RENDER_EXTERNAL_URL'):
        os.environ.pop(name, None)
    os.environ['LOCAL_DATABASE_PATH'] = str(directory / 'players.sqlite3')
    if postgres_url:
        os.environ['DATABASE_URL'] = postgres_url
    os.environ['SECRET_KEY'] = secrets.token_hex(32)
    os.environ['ADMIN_USERNAME'] = 'load_test_admin'
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))

    from database import initialize
    from server import app

    initialize()
    players = []
    for number in range(PLAYER_COUNT):
        name = f'load_player_{number:02d}'
        # Separate fixture clients avoid hitting the registration IP quota.
        # This uses Flask's in-process test client, never an external host.
        address = {'REMOTE_ADDR': f'192.0.2.{number + 1}'}
        client = app.test_client()
        form = client.get('/register', environ_overrides=address)
        token = re.search(r'name="csrf" value="([^"]+)"', form.get_data(as_text=True))
        if form.status_code != 200 or not token:
            raise ScenarioError(f'Formulario de registro para {name}: HTTP {form.status_code}')
        result = client.post('/register', data={
            'csrf': token.group(1), 'username': name, 'email': f'{name}@example.com',
            'password': secrets.token_urlsafe(24),
        }, environ_overrides=address)
        if result.status_code != 302:
            raise ScenarioError(f'Registro para {name}: HTTP {result.status_code}')
        cookie_name = app.config['SESSION_COOKIE_NAME']
        cookie = client.get_cookie(cookie_name)
        with client.session_transaction() as session:
            csrf = session.get('csrf')
        if cookie is None or not csrf:
            raise ScenarioError(f'No se creó la sesión de {name}')
        players.append(Player(name, f'{cookie_name}={cookie.value}', csrf))
    return players


@contextmanager
def local_server(directory, workers, threads):
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    origin = f'http://127.0.0.1:{port}'
    with (directory / 'gunicorn.log').open('w+', encoding='utf-8') as log:
        process = subprocess.Popen([
            sys.executable, '-m', 'gunicorn', '--bind', f'127.0.0.1:{port}',
            '--worker-class', 'gthread', '--workers', str(workers), '--threads', str(threads),
            'server:app',
        ], cwd=ROOT, env={**os.environ, 'GUNICORN_THREADS': str(threads)},
            stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    with HTTP.open(origin + '/healthz', timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    time.sleep(0.15)
            else:
                raise ScenarioError('Gunicorn no arrancó o /healthz no respondió HTTP 200')
            yield origin
        except Exception:
            log.seek(0)
            print(log.read()[-4000:], file=sys.stderr)
            raise
        finally:
            process.terminate()
            try:
                process.wait(timeout=6)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


async def group(awaitables):
    results = await asyncio.gather(*awaitables, return_exceptions=True)
    for result in results:
        if isinstance(result, BaseException):
            raise result
    return results


async def send(ws, player, action, data, timings, errors=()):
    request_id = uuid4().hex
    started = time.perf_counter()
    try:
        await ws.send(json.dumps({'id': request_id, 'action': action, 'data': data}))
        reply = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
    except (TimeoutError, WebSocketException, OSError, ValueError) as error:
        raise ScenarioError(f'{player.username} • {action}: {type(error).__name__}') from error
    if not isinstance(reply, dict) or reply.get('id') != request_id:
        raise ScenarioError(f'{player.username} • {action}: la respuesta no coincide con la petición')
    payload = reply.get('data')
    if reply.get('ok') is True and isinstance(payload, dict):
        timings.append((action, (time.perf_counter() - started) * 1000))
        return payload
    detail = reply.get('error')
    code = detail.get('code') if isinstance(detail, dict) else None
    if reply.get('ok') is False and code in errors:
        timings.append((action, (time.perf_counter() - started) * 1000))
        return None
    raise ScenarioError(f'{player.username} • {action}: respuesta inesperada ({code or "sin código"})')


async def open_socket(stack, origin, player, timings):
    try:
        ws = await stack.enter_async_context(connect(
            'ws' + origin[4:] + '/ws/social', origin=origin, proxy=None,
            additional_headers={'Cookie': player.cookie}, open_timeout=8,
            close_timeout=2, max_size=512 * 1024,
        ))
    except (TimeoutError, WebSocketException, OSError) as error:
        raise ScenarioError(f'{player.username} • apertura WebSocket: {type(error).__name__}') from error
    welcome = await send(ws, player, 'hello', {'csrf': player.csrf}, timings)
    if welcome.get('type') != 'welcome':
        raise ScenarioError(f'{player.username} • el servidor no confirmó la sesión')
    return ws


async def verify_rejections(origin, player):
    endpoint = 'ws' + origin[4:] + '/ws/social'
    for supplied_origin, cookie, expected_status in (
        (origin, {}, 401),
        ('https://other.example.com', {'Cookie': player.cookie}, 403),
    ):
        try:
            async with connect(endpoint, origin=supplied_origin, additional_headers=cookie,
                               proxy=None, open_timeout=8):
                raise ScenarioError(f'El upgrade debía rechazar la petición (HTTP {expected_status})')
        except InvalidStatus as error:
            if error.response.status_code != expected_status:
                raise ScenarioError(f'Upgrade: HTTP {error.response.status_code}, se esperaba {expected_status}') from error

    for token, malformed, code in ((secrets.token_urlsafe(32), False, 'invalid_csrf'),
                                   (player.csrf, True, 'invalid_message')):
        try:
            async with connect(endpoint, origin=origin, proxy=None, open_timeout=8,
                               additional_headers={'Cookie': player.cookie}) as ws:
                await ws.send(json.dumps({'id': 'verify', 'action': 'hello', 'data': {'csrf': token}}))
                packet = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
                if malformed:
                    if not packet.get('ok'):
                        raise ScenarioError('La sesión válida fue rechazada antes de probar el mensaje')
                    await ws.send('{')
                    packet = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
                if packet.get('ok') is not False or packet.get('error', {}).get('code') != code:
                    raise ScenarioError(f'El servidor no respondió {code}')
                try:
                    await asyncio.wait_for(ws.recv(), timeout=8)
                except ConnectionClosedError as closed:
                    if closed.rcvd is not None and closed.rcvd.code == 1008:
                        continue
                    raise ScenarioError(f'Cierre inesperado tras {code}') from closed
                raise ScenarioError(f'El servidor mantuvo abierto el socket tras {code}')
        except (TimeoutError, WebSocketException, ValueError) as error:
            raise ScenarioError(f'Validación de WebSocket para {code}: {type(error).__name__}') from error


def game_state(origin, player):
    req = Request(origin + '/api/game-state', headers={'Cookie': player.cookie})
    try:
        with HTTP.open(req, timeout=8) as response:
            if response.status != 200 or not isinstance(json.load(response).get('state'), dict):
                raise ScenarioError(f'{player.username} • API de juego: respuesta inválida')
    except (URLError, TimeoutError, OSError, ValueError) as error:
        raise ScenarioError(f'{player.username} • API de juego: {type(error).__name__}') from error


async def scenario(origin, players):
    timings = []
    await verify_rejections(origin, players[-1])
    async with AsyncExitStack() as stack:
        sockets = await group(open_socket(stack, origin, player, timings) for player in players)

        async def call(index, action, data, errors=()):
            return await send(sockets[index], players[index], action, data, timings, errors)

        pongs = await group(call(index, 'ping', {}) for index in range(PLAYER_COUNT))
        if any(reply.get('type') != 'pong' for reply in pongs):
            raise ScenarioError('Faltó un pong de aplicación')

        # Verify that open sockets leave room for ordinary game HTTP requests.
        await group(asyncio.to_thread(game_state, origin, player) for player in players[:8])

        pairs = tuple(range(0, PLAYER_COUNT, 2))
        invitations = await group(call(index, 'friend.request', {'username': players[index + 1].username})
                                  for index in pairs)
        await group(call(index + 1, 'friend.accept', {'request_id': invitation['request_id']})
                    for index, invitation in zip(pairs, invitations, strict=True))

        attack_requests = [{'username': players[-1].username, 'request_id': uuid4().hex} for _ in range(10)]
        contested = await group(call(index, 'attack.start', payload, errors=('attack_busy',))
                                for index, payload in enumerate(attack_requests))
        winners = [(index, result) for index, result in enumerate(contested) if result is not None]
        if len(winners) != 1:
            raise ScenarioError(f'Se esperaba un único ataque activo contra la misma aldea; hubo {len(winners)}')
        winner, battle = winners[0]
        await sockets[winner].close()
        sockets[winner] = await open_socket(stack, origin, players[winner], timings)
        replay = await call(winner, 'attack.start', attack_requests[winner])
        if replay.get('attack', {}).get('id') != battle.get('attack', {}).get('id'):
            raise ScenarioError('El reenvío de un ataque cambió su identificador')
        await call(winner, 'attack.cancel', {'attack_id': battle['attack']['id']})

        battles = await group(call(index, 'attack.start', {
            'username': players[index + 10].username, 'request_id': uuid4().hex,
        }) for index in range(10))
        await group(call(index, 'attack.cancel', {'attack_id': battle['attack']['id']})
                    for index, battle in enumerate(battles))

        await sockets[0].close()
        sockets[0] = await open_socket(stack, origin, players[0], timings)
        restored = await call(0, 'social.list', {})
        if not any(friend.get('username') == players[1].username for friend in restored.get('friends', [])):
            raise ScenarioError('La amistad aceptada no se recuperó tras reconectar')
    return timings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-p95-ms', type=float, default=100, help='Fail above this p95; 0 only reports')
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--threads', type=int, default=48)
    parser.add_argument('--postgres', action='store_true',
                        help='Create an isolated database on local PostgreSQL using SOCIAL_LOAD_POSTGRES_URL')
    args = parser.parse_args()
    if not math.isfinite(args.max_p95_ms) or args.max_p95_ms < 0:
        parser.error('--max-p95-ms must be finite and nonnegative')
    if not 1 <= args.workers <= 4 or not 40 <= args.threads <= 128:
        parser.error('Use 1–4 workers and 40–128 threads (30 sockets plus HTTP requests)')
    try:
        database_context = temporary_postgres() if args.postgres else nullcontext(None)
        with tempfile.TemporaryDirectory(prefix='socialempires-load-') as temporary, database_context as postgres_url:
            directory = Path(temporary)
            players = seed_players(directory, postgres_url)
            with local_server(directory, args.workers, args.threads) as origin:
                measurements = asyncio.run(scenario(origin, players))
    except (ScenarioError, OSError, KeyError, TypeError) as error:
        print(f'Prueba fallida: {error}', file=sys.stderr)
        return 1

    def percentile(values, percentage):
        ordered = sorted(values)
        return ordered[math.ceil(percentage * len(ordered) / 100) - 1]

    print('Base de datos aislada:', 'PostgreSQL local' if args.postgres else 'SQLite')
    print('30 sockets, 15 amistades, un ganador ante 10 ataques al mismo blanco y 10 ataques válidos independientes.')
    print('Verificadas las solicitudes sin sesión, con otro origen, con CSRF inválido y con JSON malformado.')
    print('Latencias WebSocket de ida y vuelta. Incluyen contención esperada y excluyen el registro.')
    group_p95s = {}
    for action in sorted({action for action, _ in measurements}):
        samples = [ms for name, ms in measurements if name == action]
        group_p95s[action] = percentile(samples, 95)
        print(f'  {action:15} n={len(samples):2} p50={percentile(samples, 50):6.1f} ms '
              f'p95={group_p95s[action]:6.1f} ms máx={max(samples):6.1f} ms')
    p95 = percentile([ms for _, ms in measurements], 95)
    print(f'p95 total: {p95:.1f} ms')
    missed = [action for action, value in group_p95s.items() if args.max_p95_ms and value >= args.max_p95_ms]
    if missed:
        print(f'Objetivo incumplido (< {args.max_p95_ms:g} ms p95): {", ".join(missed)}.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
