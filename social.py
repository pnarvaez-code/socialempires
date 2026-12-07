"""Small transactional service for friends and asynchronous practice attacks."""
import json
import re
import time
import uuid

import database
from social_battle import build_opponent

USERNAME = re.compile(r'^[a-z0-9_]{3,32}$')
MAX_ACTIVE_ATTACKS = 3
ATTACK_TTL = 30 * 60


class SocialError(Exception):
    def __init__(self, code, message, status=400, retry_after=None):
        super().__init__(message)
        self.code, self.message, self.status, self.retry_after = code, message, status, retry_after


def initialize(conn):
    # Limpiar esquema legado de friendships/attacks si no tiene user_id
    try:
        conn.execute('SELECT user_id FROM friendships LIMIT 1')
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.execute('DROP TABLE IF EXISTS friendships')
            conn.execute('DROP TABLE IF EXISTS attacks')
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass

    conn.execute('''CREATE TABLE IF NOT EXISTS friend_requests (
        id TEXT PRIMARY KEY, sender_id TEXT NOT NULL REFERENCES accounts(user_id),
        receiver_id TEXT NOT NULL REFERENCES accounts(user_id), status TEXT NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(sender_id, receiver_id)
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS friendships (
        user_id TEXT NOT NULL REFERENCES accounts(user_id), friend_id TEXT NOT NULL REFERENCES accounts(user_id),
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(user_id, friend_id)
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS attacks (
        id TEXT PRIMARY KEY, attacker_id TEXT NOT NULL REFERENCES accounts(user_id),
        defender_id TEXT NOT NULL REFERENCES accounts(user_id), request_id TEXT,
        status TEXT NOT NULL, snapshot TEXT NOT NULL, created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        expires_at BIGINT NOT NULL, operation_id TEXT UNIQUE
    )''')
    conn.execute('CREATE INDEX IF NOT EXISTS friend_requests_receiver_status ON friend_requests(receiver_id, status)')
    conn.execute('CREATE INDEX IF NOT EXISTS friendships_user ON friendships(user_id)')
    conn.execute('CREATE INDEX IF NOT EXISTS attacks_attacker_status ON attacks(attacker_id, status)')
    conn.execute('CREATE INDEX IF NOT EXISTS attacks_defender_status ON attacks(defender_id, status)')
    # Repair rows created by older builds before adding the invariant. Keep
    # one reservation per defender and mark the rest finished, so deployment
    # cannot fail if the old race already left duplicates behind.
    conn.execute("""UPDATE attacks SET status='expired'
        WHERE status='reserved' AND id NOT IN (
          SELECT MIN(id) FROM attacks WHERE status='reserved' GROUP BY defender_id
        )""")
    # A defender can only have one active attack.  The partial unique index
    # makes this atomic under concurrent requests (the SELECT below is only a
    # fast path and is not sufficient on its own).
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS attacks_one_active_defender ON attacks(defender_id) WHERE status='reserved'")


def _account(conn, user_id):
    return database.execute(conn, 'SELECT user_id, username, disabled, session_version FROM accounts WHERE user_id=%s', (user_id,)).fetchone()


def _require_player(conn, user_id, session_version):
    row = _account(conn, user_id)
    if not row or row[2]:
        raise SocialError('authentication_required', 'La cuenta no está disponible.', 401)
    if session_version is not None and int(row[3]) != int(session_version):
        raise SocialError('session_expired', 'La sesión venció.', 401)
    return row


def _username(value):
    if not isinstance(value, str) or not USERNAME.fullmatch(value.lower()):
        raise SocialError('invalid_username', 'El usuario no es válido.')
    return value.lower()


def _active_cleanup(conn):
    database.execute(conn, "UPDATE attacks SET status='expired' WHERE status='reserved' AND expires_at < %s", (int(time.time()),))


def _player_save(conn, user_id):
    row = database.execute(conn, 'SELECT payload FROM game_saves WHERE user_id=%s', (user_id,)).fetchone()
    if not row:
        raise SocialError('missing_save', 'El imperio rival aún no tiene una partida.', 409)
    try:
        return json.loads(row[0])
    except (TypeError, ValueError):
        raise SocialError('invalid_save', 'La partida rival no está disponible.', 503, 2)


def _public_lists(conn, user_id):
    incoming = database.execute(conn, '''SELECT r.id, a.username FROM friend_requests r JOIN accounts a ON a.user_id=r.sender_id
        WHERE r.receiver_id=%s AND r.status='pending' ORDER BY r.created_at DESC LIMIT 100''', (user_id,)).fetchall()
    outgoing = database.execute(conn, '''SELECT r.id, a.username FROM friend_requests r JOIN accounts a ON a.user_id=r.receiver_id
        WHERE r.sender_id=%s AND r.status='pending' ORDER BY r.created_at DESC LIMIT 100''', (user_id,)).fetchall()
    friends = database.execute(conn, '''SELECT a.username FROM friendships f JOIN accounts a ON a.user_id=f.friend_id
        WHERE f.user_id=%s ORDER BY a.username LIMIT 200''', (user_id,)).fetchall()
    attacks = database.execute(conn, '''SELECT id, attacker_id, defender_id, status, snapshot FROM attacks
        WHERE attacker_id=%s OR defender_id=%s ORDER BY created_at DESC LIMIT 100''', (user_id, user_id)).fetchall()
    result = {'incoming': [{'id': row[0], 'username': row[1]} for row in incoming],
              'outgoing': [{'id': row[0], 'username': row[1]} for row in outgoing],
              'friends': [{'username': row[0]} for row in friends], 'attacks': []}
    for attack_id, attacker, defender, status, snapshot in attacks:
        other = defender if attacker == user_id else attacker
        account = database.execute(conn, 'SELECT username FROM accounts WHERE user_id=%s', (other,)).fetchone()
        item = {'id': attack_id, 'username': account[0] if account else 'Imperio rival',
                'direction': 'outgoing' if attacker == user_id else 'incoming', 'status': status}
        if attacker == user_id and status == 'reserved':
            try:
                item['opponent'] = json.loads(snapshot)
            except (TypeError, ValueError):
                pass
        result['attacks'].append(item)
    return result


def _request_friend(conn, user_id, data):
    username = _username(data.get('username'))
    row = database.execute(conn, 'SELECT user_id, disabled FROM accounts WHERE username=%s', (username,)).fetchone()
    if not row or row[1]:
        raise SocialError('user_not_found', 'No existe un jugador activo con ese nombre.', 404)
    if row[0] == user_id:
        raise SocialError('invalid_target', 'No puedes enviarte una solicitud a ti mismo.')
    existing = database.execute(conn, 'SELECT 1 FROM friendships WHERE user_id=%s AND friend_id=%s', (user_id, row[0])).fetchone()
    if existing:
        raise SocialError('already_friends', 'Ya son amigos.')
    reverse = database.execute(conn, "SELECT 1 FROM friend_requests WHERE sender_id=%s AND receiver_id=%s AND status='pending'", (row[0], user_id)).fetchone()
    if reverse:
        raise SocialError('incoming_request', 'Ese jugador ya te envió una solicitud.')
    request_id = str(uuid.uuid4())
    try:
        database.execute(conn, "INSERT INTO friend_requests(id,sender_id,receiver_id,status) VALUES (%s,%s,%s,'pending')", (request_id, user_id, row[0]))
    except Exception:
        # A concurrent duplicate is reported as a stable result, never as a 500.
        raise SocialError('request_exists', 'Ya enviaste una solicitud a ese jugador.', 409)
    return {'request_id': request_id}


def _accept_friend(conn, user_id, data):
    request_id = data.get('request_id')
    if not isinstance(request_id, str) or len(request_id) > 64 or not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', request_id):
        raise SocialError('invalid_request', 'La solicitud no es válida.')
    row = database.execute(conn, "SELECT sender_id, status FROM friend_requests WHERE id=%s AND receiver_id=%s", (request_id, user_id)).fetchone()
    if not row or row[1] != 'pending':
        raise SocialError('request_not_found', 'La solicitud ya no está disponible.', 404)
    database.execute(conn, "UPDATE friend_requests SET status='accepted' WHERE id=%s AND receiver_id=%s AND status='pending'", (request_id, user_id))
    database.execute(conn, 'INSERT INTO friendships(user_id,friend_id) VALUES (%s,%s) ON CONFLICT DO NOTHING', (user_id, row[0]))
    database.execute(conn, 'INSERT INTO friendships(user_id,friend_id) VALUES (%s,%s) ON CONFLICT DO NOTHING', (row[0], user_id))
    return {'request_id': request_id}


def _start_attack(conn, user_id, data):
    username = _username(data.get('username'))
    operation_id = data.get('request_id')
    if not isinstance(operation_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', operation_id):
        raise SocialError('invalid_operation', 'El identificador de ataque no es válido.')
    old = database.execute(conn, 'SELECT id, status FROM attacks WHERE operation_id=%s AND attacker_id=%s', (operation_id, user_id)).fetchone()
    if old:
        if old[1] == 'reserved':
            return {'attack': {'id': old[0]}}
        raise SocialError('attack_already_finished', 'Ese ataque ya terminó.', 409)
    target = database.execute(conn, 'SELECT user_id, disabled FROM accounts WHERE username=%s', (username,)).fetchone()
    if not target or target[1] or target[0] == user_id:
        raise SocialError('invalid_opponent', 'No existe un imperio rival activo.', 404)
    _active_cleanup(conn)
    own = database.execute(conn, "SELECT COUNT(*) FROM attacks WHERE attacker_id=%s AND status='reserved'", (user_id,)).fetchone()[0]
    if int(own) >= MAX_ACTIVE_ATTACKS:
        raise SocialError('attack_limit', 'Ya tienes demasiados ataques activos.', 429, 10)
    # SQLite and PostgreSQL both serialize this write under their transaction.
    occupied = database.execute(conn, "SELECT id FROM attacks WHERE defender_id=%s AND status='reserved' LIMIT 1", (target[0],)).fetchone()
    if occupied:
        raise SocialError('attack_busy', 'Ese imperio ya está siendo atacado.', 409, 5)
    snapshot = _player_save(conn, target[0])
    attack_id = str(uuid.uuid4())
    opponent, map_snapshot = build_opponent(snapshot, attack_id, username)
    try:
        database.execute(conn, '''INSERT INTO attacks(id,attacker_id,defender_id,status,snapshot,expires_at,operation_id)
            VALUES (%s,%s,%s,'reserved',%s,%s,%s)''', (attack_id, user_id, target[0], json.dumps(map_snapshot, separators=(',', ':')), int(time.time()) + ATTACK_TTL, operation_id))
    except Exception as exc:
        # The unique partial index above is the authoritative race guard.
        # Convert only a conflicting reservation into a stable 409 response;
        # do not expose driver/database errors to clients.
        message = str(exc).lower()
        if 'attacks_one_active_defender' in message or 'unique' in message or 'duplicate' in message:
            raise SocialError('attack_busy', 'Ese imperio ya está siendo atacado.', 409, 5)
        raise
    return {'attack': {'id': attack_id, 'opponent': opponent, 'expires_at': int(time.time()) + ATTACK_TTL}}


def _cancel_attack(conn, user_id, data):
    attack_id = data.get('attack_id')
    if not isinstance(attack_id, str) or len(attack_id) > 64:
        raise SocialError('invalid_attack', 'El ataque no es válido.')
    changed = database.execute(conn, "UPDATE attacks SET status='cancelled' WHERE id=%s AND attacker_id=%s AND status='reserved'", (attack_id, user_id)).rowcount
    if not changed:
        raise SocialError('attack_not_found', 'El ataque ya no está activo.', 404)
    return {'attack_id': attack_id}


def dispatch(action, user_id, data, *, session_version=None):
    if not isinstance(data, dict) or not isinstance(action, str):
        raise SocialError('invalid_message', 'La operación social no es válida.')
    with database.connection() as conn:
        _require_player(conn, user_id, session_version)
        _active_cleanup(conn)
        if action == 'social.list':
            return _public_lists(conn, user_id)
        if action == 'friend.request':
            return _request_friend(conn, user_id, data)
        if action == 'friend.accept':
            return _accept_friend(conn, user_id, data)
        if action == 'attack.start':
            return _start_attack(conn, user_id, data)
        if action == 'attack.cancel':
            return _cancel_attack(conn, user_id, data)
        if action == 'session.check':
            return {'type': 'session_ok'}
    raise SocialError('unknown_action', 'Acción social desconocida.')
