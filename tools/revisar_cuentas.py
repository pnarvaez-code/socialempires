"""Compara cada cuenta con todas sus copias de seguridad y devuelve lo que falte.

    python tools/revisar_cuentas.py                          solo lectura
    python tools/revisar_cuentas.py --recuperar [--cuenta X] devuelve lo perdido
    python tools/revisar_cuentas.py --limpiar [--cuenta X]   quita lo que una recuperación trajo de antes de un reinicio

Cuenta edificios y tropas estén donde estén: en el mapa, dentro de un edificio, en
entrenamiento o en un almacén. No distingue lo perdido de lo vendido a propósito.
Las copias anteriores a un reinicio de la partida no se usan.
Lo que falta vuelve a su sitio de la copia más reciente que lo tenía; si ese sitio
está ocupado, al almacén. Un imperio sin ayuntamiento recibe siempre uno en el mapa.
Busca copias en --copias y, dentro de cada base de datos, en la tabla save_backups.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
import uuid
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
with redirect_stdout(sys.stderr):
    import database
    import html5_game as rules
    from html5_names import spanish

IGNORED = rules.TREES | rules.STONES | rules.GOLDS | rules.ENEMY_PATROL_IDS | rules.TOWN_HALLS | {rules.REGEN_GOLD, rules.REGEN_STONE}


def name(item_id):
    return spanish(rules.get_item_from_id(item_id)['name'])


def inventory(save):
    total = Counter()
    for town in save['maps']:
        for row in (town.get('items') or []) + (town.get('unknownItems') or []):
            if not isinstance(row, list) or not row:
                continue
            total[rules.num(row[0], -1)] += 1
            if len(row) > 6 and isinstance(row[6], list):
                total.update(rules.num(unit, -1) for unit in row[6])
            if len(row) > 7 and isinstance(row[7], dict):
                total.update(rules.num(entry[0], -1) for entry in rules.queue_of(row))
        units = town.get('warehousedUnits') or {}
        for unit, amount in units.items() if isinstance(units, dict) else Counter(units).items():
            total[rules.num(unit, -1)] += rules.num(amount)
    for item_id, amount in enumerate(save.get('privateState', {}).get('gifts') or []):
        total[item_id] += rules.num(amount)
    return Counter({key: amount for key, amount in total.items() if amount > 0 and key not in IGNORED
                    and rules.get_item_from_id(key) and rules.attr(key, 'category_id') != 6})


def missing(old, new):
    before, now = inventory(old), inventory(new)
    lost, gained = before - now, now - before
    for item_id in sorted(lost):  # Un edificio mejorado no falta: ahora es otro.
        target, seen = rules.attr(item_id, 'upgrades_to'), set()
        while target and target not in seen and lost[item_id] > 0:
            seen.add(target)
            used = min(lost[item_id], gained[target])
            lost[item_id] -= used
            gained[target] -= used
            target = rules.attr(target, 'upgrades_to')
    return +lost


def read_copy(path):
    """[(fecha, usuario, id, partida)] de un archivo: la partida de entonces (sin id) y las de save_backups."""
    with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        found = []
        for table, moment, key in (('game_saves', 'updated_at', "''"), ('save_backups', 'created_at', 'id')):
            if table in tables:
                found += [(str(at), user, key_id, json.loads(payload)) for user, payload, at, key_id in
                          conn.execute(f'SELECT user_id, payload, {moment}, {key} FROM {table}')]
        return found


def kind_of(key, at):
    """Por qué se guardó una copia interna: el panel la hace al reiniciar; esta herramienta, al recuperar o limpiar."""
    if key.startswith(('recuperar-', 'limpiar-')):
        return key.split('-')[0]
    return 'recuperar' if len(key) == 36 and at >= '2026-12-31' else 'reinicio'


def leftovers(save, before, old, valid):
    """Lo que la recuperación añadió y solo estaba en copias anteriores al reinicio."""
    lost, fair = Counter(), Counter()
    for copy in old:
        lost |= missing(copy, before)
    for copy in valid:
        fair |= missing(copy, before)
    return (lost - fair) & (inventory(save) - inventory(before))


def clean(save, before, extra):
    """Quita `extra`: primero del mapa lo que no estaba antes de recuperar y después del almacén."""
    town, left = save['maps'][0], Counter(extra)
    gifts = save.get('privateState', {}).get('gifts') or []
    known = Counter(tuple(rules.num(value) for value in row[:3]) for row in before['maps'][0]['items'])
    kept = []
    for row in town['items']:
        spot = tuple(row[:3])
        if known[spot] > 0:
            known[spot] -= 1
        elif left[row[0]] > 0 and not row[6] and not rules.queue_of(row):
            left[row[0]] -= 1
            continue
        kept.append(row)
    town['items'] = kept
    for item_id, amount in (+left).items():
        if len(gifts) > item_id:
            used = min(amount, rules.num(gifts[item_id]))
            gifts[item_id] = rules.num(gifts[item_id]) - used
            left[item_id] -= used
    return sum(extra.values()) - sum((+left).values())


def hall_of(save):
    return next((row for row in save['maps'][0].get('items') or [] if isinstance(row, list) and len(row) > 2 and rules.num(row[0], -1) in rules.TOWN_HALLS), None)


def fits(town, item_id, x, y):
    if rules.is_unit(item_id):  # Las tropas también caminan fuera del territorio.
        return max(x, y) < rules.grid_columns(town) * rules.BIG_TILE
    try:
        rules.check_space(town, item_id, x, y)
    except rules.Rejected:
        return False
    return True


def restore_hall(save, copies):
    """Pone el ayuntamiento que tuvo, en su sitio o en el hueco libre más cercano. Devuelve su fila."""
    town = save['maps'][0]
    old = next((hall for hall in (hall_of(copy) for _, copy in copies) if hall), None)
    if old is None:  # Ninguna copia lo tiene: el sitio inicial, y de piedra si el imperio ya es grande.
        old = [141 if rules.num(town.get('level'), 1) >= 20 else 26, 52, 52]
    item_id, x0, y0 = (rules.num(value) for value in old[:3])
    spots = sorted(((x, y) for x in range(180) for y in range(180)), key=lambda spot: (max(abs(spot[0] - x0), abs(spot[1] - y0)), spot))
    spot = next((spot for spot in spots if fits(town, item_id, *spot)), None)
    if spot is None:
        return None
    gifts = save.get('privateState', {}).get('gifts') or []
    if len(gifts) > item_id and rules.num(gifts[item_id]) > 0:
        gifts[item_id] = rules.num(gifts[item_id]) - 1
    row = [item_id, *spot, rules.num(old[3]) if len(old) > 3 else 0, int(time.time()), 0, [], {}]
    town['items'].append(row)
    cells = set(rules.footprint(*row[:3]))
    for unit in town['items']:  # Las tropas que estaban ahí se apartan.
        if rules.is_unit(unit[0]) and (unit[1], unit[2]) in cells:
            unit[1], unit[2] = rules.free_tile_near(town, row)
    return row


def restore_items(save, copies):
    """Devuelve (al mapa, al almacén). De la copia más nueva a la más vieja, para no repetir nada."""
    town, placed, stored = save['maps'][0], Counter(), Counter()
    gifts = save.setdefault('privateState', {}).setdefault('gifts', [])
    for _, copy in copies:
        lost = missing(copy, save)
        here = Counter(tuple(rules.num(value) for value in row[:3]) for row in town['items'])
        for row in copy['maps'][0].get('items') or []:
            if not isinstance(row, list) or len(row) < 3 or lost[rules.num(row[0], -1)] <= 0:
                continue
            spot = tuple(rules.num(value) for value in row[:3])
            if here[spot] > 0:
                here[spot] -= 1
                continue
            used, limit = rules.population(town)
            unit = rules.is_unit(spot[0])
            if not fits(town, *spot) or (unit and used + rules.attr(spot[0], 'population') > limit):
                continue
            town['items'].append([*spot, *(rules.num(row[index]) if len(row) > index else 0 for index in (3, 4, 5)), [], {}])
            lost[spot[0]] -= 1
            placed[spot[0]] += 1
        for item_id, amount in (+lost).items():
            gifts.extend([0] * (item_id + 1 - len(gifts)))
            gifts[item_id] = rules.num(gifts[item_id]) + amount
            stored[item_id] += amount
    return placed, stored


def store(conn, user_id, save, summary):
    # La nueva generación obliga a recargar a quien tuviera el juego abierto.
    database.execute(conn, 'UPDATE game_saves SET payload=%s, updated_at=CURRENT_TIMESTAMP, save_version=save_version+1 WHERE user_id=%s',
                     (json.dumps(save, separators=(',', ':'), ensure_ascii=False), user_id))
    database.execute(conn, 'UPDATE accounts SET game_generation=game_generation+1 WHERE user_id=%s', (user_id,))
    database.record_event(conn, user_id, 'recovery', summary)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--copias', default=str(Path.home() / 'socialempires-backups'))
    parser.add_argument('--copia', help='archivo .sqlite3 concreto')
    parser.add_argument('--cuenta', help='solo este usuario')
    parser.add_argument('--recuperar', action='store_true')
    parser.add_argument('--limpiar', action='store_true')
    options = parser.parse_args()
    if options.limpiar and options.recuperar:
        parser.error('usa --recuperar o --limpiar, no los dos a la vez')
    writing = options.recuperar or options.limpiar

    files = [Path(options.copia)] if options.copia else sorted(Path(options.copias).glob('*/*.sqlite3'))
    history = {}
    for path in files:
        for at, user, key, save in read_copy(path):
            history.setdefault(user, []).append((f'{path.parent.name} ({at[:16]})', at, key, save))
    print('Copias con partidas:', ', '.join(path.parent.name for path in files) or 'ninguna')
    print('Base de datos actual:', 'PostgreSQL' if database.postgres() else os.environ.get('LOCAL_DATABASE_PATH', 'saves/accounts.sqlite3'))
    print('Modo:', 'RECUPERAR' if options.recuperar else 'LIMPIAR' if options.limpiar else 'solo lectura, no cambia nada', '\n')
    if not database.postgres() and not Path(os.environ.get('LOCAL_DATABASE_PATH', 'saves/accounts.sqlite3')).is_file():
        sys.exit('No encuentro la base de datos actual; no hago nada.')

    with database.connection() as conn:
        if writing and not database.postgres():
            conn.execute('BEGIN IMMEDIATE')
        rows = database.execute(conn, '''SELECT a.user_id, a.username, s.payload FROM accounts a
            JOIN game_saves s ON s.user_id=a.user_id ORDER BY a.username''' + (' FOR UPDATE OF s' if writing and database.postgres() else '')).fetchall()
        for user_id, username, payload in rows:
            if options.cuenta and username.lower() != options.cuenta.lower():
                continue
            save = json.loads(payload)
            town = rules.Game(save).town
            stored = sum(rules.Game(json.loads(payload)).stored().values())
            notes = [f"nivel {rules.num(town.get('level'), 1)}", f"{len(town['items'])} elementos en el mapa", f'{stored} en el almacén']
            unread = len(town.get('unknownItems') or [])
            if unread:
                notes.append(f'{unread} no reconocidos')
            own = history.get(user_id, [])
            own += [(f'copia interna ({str(at)[:16]})', str(at), key, json.loads(old)) for old, at, key in
                    database.execute(conn, 'SELECT payload, created_at, id FROM save_backups WHERE user_id=%s', (user_id,)).fetchall()]
            own = sorted((entry for entry in own if entry[3].get('maps')), key=lambda entry: entry[1], reverse=True)
            last = {}  # Último reinicio, recuperación y limpieza: (fecha, partida de justo antes).
            for _, at, key, copy in own:
                if key:
                    last.setdefault(kind_of(key, at), (at, copy))

            def since(moment):
                return [entry for entry in own if entry[1] > moment or (entry[1] == moment and not entry[2])]

            reset, cleaned = last.get('reinicio', ('',))[0], last.get('limpiar', ('',))[0]
            if reset and 'recuperar' in last and last['recuperar'][0] > max(reset, cleaned):
                before, valid = last['recuperar'][1], since(reset)
                extra = leftovers(save, before, [entry[3] for entry in own if entry not in valid],
                                  [entry[3] for entry in valid if entry[1] <= last['recuperar'][0]])
                if extra:
                    print(f'{username}: sobran {sum(extra.values())} que la recuperación trajo de antes del reinicio de {reset[:16]}')
                    for item_id, amount in extra.most_common():
                        print(f'    {amount} × {name(item_id)} (id {item_id})')
                    if options.limpiar:
                        database.execute(conn, 'INSERT INTO save_backups (id,user_id,payload) VALUES (%s,%s,%s)', (f'limpiar-{uuid.uuid4()}', user_id, payload))
                        print(f'    → {clean(save, before, extra)} quitados')
                        store(conn, user_id, save, 'pre-reset items removed')
                        continue
            if options.limpiar:
                print(f'{username}: nada que limpiar')
                continue
            own = [(label, copy) for label, _, _, copy in since(max(reset, cleaned))]
            # La experiencia nunca baja: si la copia tiene más, después se reinició la partida a propósito.
            resets = [label for label, copy in own if rules.num(copy['maps'][0].get('xp')) > town['xp']]
            if resets:
                own = [(label, copy) for label, copy in own if label not in resets]
                print(f'{username}: partida reiniciada después de {resets[0]}; lo anterior no se mezcla con la nueva')
            lost = Counter()
            for _, copy in own:
                lost |= missing(copy, save)
            no_hall = hall_of(save) is None
            if not own and not no_hall:
                print(f"{username}: sin copia con la que comparar ({', '.join(notes)})")
                continue
            if not lost and not no_hall:
                print(f"{username}: completa ({', '.join(notes)})")
                continue
            parts = (['EL AYUNTAMIENTO'] if no_hall else []) + ([f'{sum(lost.values())} elementos'] if lost else [])
            print(f"{username}: faltan {' y '.join(parts)} ({', '.join(notes)})")
            if no_hall:
                seen = next(((label, hall_of(copy)) for label, copy in own if hall_of(copy)), None)
                print(f'    Ayuntamiento: {name(seen[1][0])}, visto por última vez en {seen[0]}' if seen
                      else f'    Ayuntamiento: ya faltaba en las {len(own)} copias que hay, desde {own[-1][0] if own else "siempre"}')
            for item_id, amount in lost.most_common():
                print(f'    {amount} × {name(item_id)} (id {item_id})')
            if options.recuperar:
                database.execute(conn, 'INSERT INTO save_backups (id,user_id,payload) VALUES (%s,%s,%s)', (f'recuperar-{uuid.uuid4()}', user_id, payload))
                if no_hall:
                    hall = restore_hall(save, own)
                    print(f'    → {name(hall[0])} puesto en la casilla {hall[1]},{hall[2]}' if hall
                          else '    → NO hay un hueco libre de 4×4 para el ayuntamiento: deja uno y repite')
                placed, kept = restore_items(save, own)
                store(conn, user_id, save, f'{"town hall, " if no_hall else ""}{sum(placed.values())} items placed, {sum(kept.values())} stored')
                print(f'    → {sum(placed.values())} devueltos a su sitio en el mapa y {sum(kept.values())} a Construir → Almacén')
    print('\nTerminado', time.strftime('%Y-%m-%d %H:%M:%S'))


if __name__ == '__main__':
    main()
