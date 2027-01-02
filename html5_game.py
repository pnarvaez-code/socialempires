"""Reglas del cliente HTML5, aplicadas en el servidor sobre el guardado original.

El navegador solo pide acciones: aquí se comprueban costes, tiempos, espacio y
propiedad antes de tocar el guardado. El formato es el mismo que usaba el
cliente Flash, así que las partidas existentes siguen valiendo:

    map.items = [[id, x, y, orientación, collected_at, nivel, [unidades], {atributos}], ...]

(x, y) es la casilla frontal del edificio: ocupa x-w+1..x, y-h+1..y.
"""
import json
import math
import os
import random
import secrets
from collections import Counter
from functools import lru_cache

import html5_quests as quests
from bundle import QUESTS_DIR
from engine import timestamp_now
from get_game_config import get_game_config, get_item_from_id, get_level_from_xp
from get_player_info import ENEMY_PATROL_IDS, SPAWN_ANCHORS, _maybe_respawn_enemies

TOWN_HALLS = {26, 139, 140, 141, 289, 321, 322, 50001, 50007, 50015, 50018, 50019}
TREES = {19, 20, 21}
STONES = {69, 70, 71, 72}
GOLDS = {73, 74, 75, 76}
REGEN_GOLD, REGEN_STONE = 80, 81
RESOURCES = {'g': 'coins', 'w': 'wood', 'f': 'food', 's': 'stone'}
RESOURCE_NAMES = {'g': 'oro', 'w': 'madera', 'f': 'comida', 's': 'piedra', 'c': 'cash'}
FARM, WORKER = 122, 71
MAX_POPULATION = 175
MAX_QUEUE = 10
BIG_TILE = 20
SELL_RATIO = 0.05
TREE_WOOD = 20
HARVEST_SECONDS = 3  # Segundos por recurso y aldeano libre.
# Enemigos que algún encargo pide derrotar; son los únicos que se cuentan por separado.
SLAIN = {value for entry in quests.OBJECTIVES if entry[3].startswith('slay:') for value in entry[3][5:].split(',')}


class Rejected(Exception):
    """Acción no permitida: se responde con un mensaje y se deshace todo."""

    def __init__(self, code, message):
        super().__init__(code)
        self.code, self.message = code, message


# --------------------------------------------------------------- utilidades

def num(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default


def attr(item_id, name, default=0):
    item = get_item_from_id(num(item_id, -1))
    return num(item.get(name), default) if item else default


def subcat(item_id):
    return attr(item_id, 'subcat_functional')


def is_unit(item_id):
    item = get_item_from_id(num(item_id, -1))
    return bool(item) and item.get('type') == 'u'


def is_enemy(item_id):
    return num(item_id) in ENEMY_PATROL_IDS


def is_worker(item_id):
    return is_unit(item_id) and subcat(item_id) == WORKER


# En este cliente las estatuas de Cristiano y Messi son monumentos de 3x3; en Flash siguen siendo de 1x1.
MONUMENTS = {50033: (3, 3), 50034: (3, 3)}


def size_of(item_id):
    if num(item_id) in MONUMENTS:
        return MONUMENTS[num(item_id)]
    return max(1, attr(item_id, 'width', 1)), max(1, attr(item_id, 'height', 1))


def integer(args, name, low=0, high=10 ** 6):
    value = args.get(name)
    if type(value) is not int or not low <= value <= high:
        raise Rejected('invalid_argument', 'La acción enviada no es válida.')
    return value


def normalize_town(town):
    """Completa las filas cortas del cliente antiguo. Las que no se entienden se apartan
    en `unknownItems`, sin borrarlas, y vuelven al mapa si el catálogo las reconoce."""
    rows, unknown = [], []
    for row in (town.get('items') or []) + (town.get('unknownItems') or []):
        if not isinstance(row, list) or len(row) < 3 or get_item_from_id(num(row[0], -1)) is None:
            unknown.append(row)
            continue
        row += [0, 0, 0, [], {}][len(row) - 3:] if len(row) < 8 else []
        for index in range(6):
            row[index] = num(row[index])
        if not isinstance(row[6], list):
            row[6] = []
        if not isinstance(row[7], dict):
            row[7] = {}
        rows.append(row)
    town['items'] = rows
    if unknown or 'unknownItems' in town:
        town['unknownItems'] = unknown
    for key in ('coins', 'wood', 'food', 'stone', 'xp', 'level'):
        town[key] = num(town.get(key), 1 if key == 'level' else 0)
    town['expansions'] = [num(value) for value in town.get('expansions') or [13]]
    return town


def grid_columns(town):
    """5 parcelas por lado (100x100) o 9 (180x180) en imperios ampliados."""
    wide = any(value > 25 for value in town['expansions'])
    return 9 if wide or any(max(row[1], row[2]) >= 100 for row in town['items']) else 5


def land_id(columns, x, y):
    return (y // BIG_TILE) * columns + x // BIG_TILE + 1


def footprint(item_id, x, y):
    width, height = size_of(item_id)
    return [(cx, cy) for cx in range(x - width + 1, x + 1) for cy in range(y - height + 1, y + 1)]


def occupied(town, ignore=None):
    cells = set()
    for row in town['items']:
        if row is ignore or is_unit(row[0]) or attr(row[0], 'category_id') == 6:
            continue
        cells.update(footprint(row[0], row[1], row[2]))
    return cells


def check_space(town, item_id, x, y, ignore=None):
    columns = grid_columns(town)
    limit = columns * BIG_TILE
    owned = set(town['expansions'])
    cells = footprint(item_id, x, y)
    if any(not (0 <= cx < limit and 0 <= cy < limit) or land_id(columns, cx, cy) not in owned for cx, cy in cells):
        raise Rejected('land_not_owned', 'Solo puedes construir dentro de tu territorio.')
    if not is_unit(item_id) and occupied(town, ignore).intersection(cells):
        raise Rejected('occupied', 'Ese espacio está ocupado.')


def find(town, args, prefix=''):
    item_id, x, y = (integer(args, prefix + name) for name in ('id', 'x', 'y'))
    for row in town['items']:
        if row[0] == item_id and row[1] == x and row[2] == y:
            return row
    raise Rejected('not_found', 'Ese elemento ya no está ahí. Se ha actualizado el mapa.')


OPEN_AREA = 150   # Casillas libres seguidas para dar un sitio por abierto: un patio entre torres no llega.
FAR = 40          # Hasta dónde se busca ese sitio.


def free_tile_near(town, building):
    """Casilla libre más cercana al edificio, empezando por el frente, desde la que se puede salir andando y que no
    queda tapada por lo que haya delante. Si no hay ninguna así, vale salir; y si tampoco, cualquiera libre."""
    blocked = occupied(town)
    units = {(row[1], row[2]) for row in town['items'] if is_unit(row[0])}
    columns = grid_columns(town)
    limit = columns * BIG_TILE
    owned = set(town['expansions'])
    width, height = size_of(building[0])
    enclosed = {}

    def free(cell):
        return 0 <= cell[0] < limit and 0 <= cell[1] < limit and cell not in blocked

    def is_open(cell):
        if cell not in enclosed:
            area, border = {cell}, [cell]
            while border and len(area) < OPEN_AREA:
                x, y = border.pop(0)
                for near in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
                    if near not in area and free(near):
                        area.add(near)
                        border.append(near)
            # Solo un hueco cerrado se recorre entero, así que sirve para todas sus casillas.
            enclosed.update(dict.fromkeys([cell] if border else area, len(area) >= OPEN_AREA))
        return enclosed[cell]

    def in_sight(x, y):
        """Nada delante en las cinco diagonales que tapa una torre alta."""
        return all((x + step + side, y + step) not in blocked for step in range(1, 6) for side in (-1, 0, 1))

    fallback, reachable = None, None
    for ring in range(1, FAR):
        x0, x1 = building[1] - width + 1 - ring, building[1] + ring
        y0, y1 = building[2] - height + 1 - ring, building[2] + ring
        cells = [(x, y1) for x in range(x1, x0 - 1, -1)] + [(x1, y) for y in range(y1, y0 - 1, -1)]
        cells += [(x0, y) for y in range(y1, y0 - 1, -1)] + [(x, y0) for x in range(x1, x0 - 1, -1)]
        for cell in cells:
            if not free(cell):
                continue
            if cell in units:
                fallback = fallback or cell
                continue
            if land_id(columns, *cell) not in owned or not is_open(cell):
                fallback = fallback if fallback and fallback not in units else cell
                continue
            if in_sight(*cell):
                return cell
            reachable = reachable or cell
    return reachable or fallback or (building[1], building[2])


def population(town):
    limit = sum(attr(row[0], 'population') for row in town['items'] if not is_unit(row[0]))
    used = 0
    for row in town['items']:
        if is_unit(row[0]):
            used += 0 if is_enemy(row[0]) else attr(row[0], 'population')
        else:
            used += sum(attr(unit, 'population') for unit in row[6])
            used += sum(attr(entry[0], 'population') for entry in queue_of(row))
    return used, min(limit, MAX_POPULATION) + num(town.get('increasedPopulation'))


def queue_of(row):
    queue = row[7].get('queue')
    return queue if isinstance(queue, list) else []


# ------------------------------------------------------------ cambios de estado

class Game:
    """Una partida bloqueada durante una petición, con el registro de cambios."""

    def __init__(self, save, town_index=0, now=None):
        if not 0 <= town_index < len(save['maps']):
            raise Rejected('invalid_argument', 'Ese imperio no existe.')
        self.save, self.player = save, save['playerInfo']
        self.town = normalize_town(save['maps'][town_index])
        self.town_index = town_index
        self.now = timestamp_now() if now is None else now
        self.private = save.setdefault('privateState', {})
        state = self.private.setdefault('html5', {})
        self.state = state
        state.setdefault('stats', {})
        self.changes, self.events = [], []

    # Registro para el navegador: [antes, después] con None en altas y bajas.
    def add(self, row):
        self.town['items'].append(row)
        self.changes.append([None, row])
        return row

    def remove(self, row):
        self.town['items'].remove(row)
        self.changes.append([row[:3], None])

    def touch(self, row, before=None):
        self.changes.append([before or row[:3], row])

    def count(self, key, amount=1):
        stats = self.state['stats']
        stats[key] = num(stats.get(key)) + amount

    def pay(self, kind, amount):
        amount = max(0, int(amount))
        if kind == 'c':
            holder, key = self.player, 'cash'
        elif kind in RESOURCES:
            holder, key = self.town, RESOURCES[kind]
        else:
            raise Rejected('not_available', 'Este elemento no se puede comprar.')
        if num(holder.get(key)) < amount:
            raise Rejected('not_enough', f'No tienes suficiente {RESOURCE_NAMES[kind]}: necesitas {amount}.')
        holder[key] = num(holder.get(key)) - amount

    def gain(self, kind, amount):
        amount = max(0, int(amount))
        if kind == 'c':
            self.player['cash'] = num(self.player.get('cash')) + amount
        elif kind in RESOURCES:
            self.town[RESOURCES[kind]] += amount

    # Lo que no salió de la tienda (un paquete rebajado, el mezclador, el establo) se vende por lo que costó de verdad.
    # Si no, mezclar dos magos de 300 de oro y vender el resultado daría oro y cash sin fin.
    def cheap(self, item_id):
        """Lo que costó cada uno de los que llegaron así: cash (los paquetes) o {moneda: importe}."""
        kept = self.private.get('bundled')
        return (kept.get(str(item_id)) or []) if isinstance(kept, dict) else []

    def note(self, item_id, paid):
        self.private.setdefault('bundled', {}).setdefault(str(item_id), []).append(paid)

    def worth(self, item_id, amount=1):
        """Lo que costaron `amount` iguales, por monedas, primero los más baratos. Como dejan de ser tuyos, los olvida."""
        kind, cost = shop.price(get_item_from_id(item_id))
        noted = self.cheap(item_id)
        gone = noted[:amount]
        if gone:
            self.private['bundled'][str(item_id)] = noted[amount:]
            if not noted[amount:]:
                del self.private['bundled'][str(item_id)]
        paid = Counter({kind: max(0, cost) * (amount - len(gone))})
        for entry in gone:
            paid.update(entry if isinstance(entry, dict) else {kind: num(entry)})
        return +paid

    def refund(self, kind, amount):
        """Devuelve lo que costó algo. Comprar y vender lo mismo sin parar no puede dar experiencia sin límite,
        así que lo siguiente que se pague con ese dinero ya no la da."""
        self.gain(kind, amount)
        if amount:
            back = self.state.setdefault('refunds', {})
            back[kind] = num(back.get(kind)) + amount

    def fresh(self, kind, cost, xp):
        """Experiencia de una compra: solo por la parte pagada con dinero que no venga de una devolución."""
        back = self.state.get('refunds') or {}
        covered = min(cost, num(back.get(kind)))
        if covered <= 0:
            return xp
        back[kind] -= covered
        if not back[kind]:
            del back[kind]
        return xp * (cost - covered) // cost

    def gain_xp(self, amount):
        self.town['xp'] += max(0, int(amount))
        levels = get_game_config()['levels']
        reached = min(get_level_from_xp(self.town['xp']), len(levels) - 1)
        while self.town['level'] < reached:
            self.town['level'] += 1
            reward = levels[self.town['level'] - 1]
            self.gain(reward['reward_type'], num(reward['reward_amount']))
            self.events.append({'type': 'level', 'level': self.town['level'], 'name': reward['name'],
                                'reward': reward['reward_type'], 'amount': num(reward['reward_amount'])})
            legends.level_up(self)

    def spawn(self, unit_id, building):
        x, y = free_tile_near(self.town, building)
        return self.add([num(unit_id), x, y, 0, self.now, 0, [], {}])

    def settle(self):
        """Saca las unidades cuyo entrenamiento terminó, también sin conexión."""
        for row in list(self.town['items']):
            queue = queue_of(row)
            ready = [entry for entry in queue if entry[1] <= self.now]
            if not ready:
                if row[0] in (REGEN_GOLD, REGEN_STONE) and row[4] and self.now - row[4] >= attr(row[0], 'activation'):
                    before = row[:3]
                    row[0] = random.choice(sorted(GOLDS if row[0] == REGEN_GOLD else STONES))
                    row[4] = self.now
                    self.touch(row, before)
                continue
            row[7]['queue'] = [entry for entry in queue if entry[1] > self.now]
            if not row[7]['queue']:
                del row[7]['queue']
            for unit_id, _, *xp in ready:
                self.spawn(unit_id, row)
                self.gain_xp(xp[0] if xp else attr(unit_id, 'xp'))
                self.count(f'train:{num(unit_id)}')
                if is_worker(unit_id):
                    self.count('train:worker')
            self.touch(row)

    def open(self):
        """Puesta al día al entrar: entrenamientos, lo silvestre y patrullas enemigas."""
        self.settle()
        wilds.grow(self)
        # Las patrullas de antes llevaban un curandero vudú, que ahora es una unidad del jugador.
        for row in self.town['items']:
            if row[0] == 590 and any(0 <= row[1] - x < 2 and 0 <= row[2] - y < 2 for x, y in SPAWN_ANCHORS):
                row[0] = 525
        before = len(self.town['items'])
        _maybe_respawn_enemies(self.save, self.town_index, self.now)
        if len(self.town['items']) != before:
            normalize_town(self.town)

    def resources(self):
        used, limit = population(self.town)
        return {key: self.town[key] for key in ('coins', 'wood', 'food', 'stone', 'xp', 'level')} | {
            'cash': num(self.player.get('cash')), 'population': used, 'populationMax': limit}

    def stored(self):
        """Regalos y edificios guardados más las tropas del almacén del cliente antiguo."""
        total = Counter(self.warehouse())
        for index, amount in enumerate(self.private.get('gifts') or []):
            total[str(index)] += num(amount)
        return {key: amount for key, amount in total.items() if amount > 0 and get_item_from_id(num(key, -1))}

    def warehouse(self):
        units = self.town.get('warehousedUnits') or {}
        if isinstance(units, list):  # Formato previo: una entrada por unidad.
            units = Counter(str(num(unit)) for unit in units)
        return {str(key): num(amount) for key, amount in units.items()}

    def change_stored(self, item_id, delta):
        units = self.warehouse()
        if delta < 0 and units.get(str(item_id), 0) > 0:
            units[str(item_id)] += delta
            self.town['warehousedUnits'] = {key: amount for key, amount in units.items() if amount > 0}
            return
        gifts = self.private.setdefault('gifts', [])
        gifts.extend([0] * (item_id + 1 - len(gifts)))
        gifts[item_id] = max(0, num(gifts[item_id]) + delta)
        while gifts and not num(gifts[-1]):
            gifts.pop()


# -------------------------------------------------------------------- acciones

def cmd_buy(game, args):
    item_id, x, y = integer(args, 'id'), integer(args, 'x'), integer(args, 'y')
    item = get_item_from_id(item_id)
    if item_id in shop.TEMPLE_ONLY:
        raise Rejected('not_available', 'Este héroe solo acude a la llamada de su templo.')
    if not shop.for_sale(item):
        raise Rejected('not_available', 'Este elemento no está a la venta.')
    if item_id in MACHINES and any(row[0] == item_id for row in game.town['items']):
        raise Rejected('not_available', 'Solo puedes tener una máquina de este tipo.')
    if game.town['level'] < num(item.get('min_level')):
        raise Rejected('level', f'Necesitas el nivel {item["min_level"]}.')
    check_space(game.town, item_id, x, y)
    if is_unit(item_id):
        used, limit = population(game.town)
        if used + num(item['population']) > limit:
            raise Rejected('population', 'No hay población libre. Construye más casas.')
    kind, cost = shop.price(item)
    game.pay(kind, cost)
    orientation = integer(args, 'o', 0, 9) if 'o' in args else 0
    game.add([item_id, x, y, min(orientation, max(0, num(item['max_frame'], 1) - 1)), game.now, 0, [], {}])
    game.gain_xp(game.fresh(kind, cost, num(item['xp'])))
    game.count(f'build:{num(item["subcat_functional"])}')
    if num(item['category_id']) == 4:
        game.count('build:decoration')


def cmd_place_stored(game, args):
    item_id, x, y = integer(args, 'id'), integer(args, 'x'), integer(args, 'y')
    if not game.stored().get(str(item_id)):
        raise Rejected('not_found', 'No tienes ese elemento en el almacén.')
    if item_id == legends.HEART:  # No es un edificio: se entrega en el templo.
        raise Rejected('not_allowed', 'El Corazón de Bahamut es la última ofrenda del templo del dragón supremo. Guárdalo en el almacén hasta entonces.')
    check_space(game.town, item_id, x, y)
    game.change_stored(item_id, -1)
    game.add([item_id, x, y, 0, game.now, 0, [], {}])


def cmd_move(game, args):
    row = find(game.town, args)
    x, y = integer(args, 'nx'), integer(args, 'ny')
    if row[0] in TREES | STONES | GOLDS | {REGEN_GOLD, REGEN_STONE} or attr(row[0], 'category_id') == 6:
        raise Rejected('not_allowed', 'Los recursos del terreno no se pueden mover.')
    if is_unit(row[0]):
        limit = grid_columns(game.town) * BIG_TILE
        if x >= limit or y >= limit:
            raise Rejected('land_not_owned', 'Esa casilla está fuera del mapa.')
    else:
        check_space(game.town, row[0], x, y, ignore=row)
    before = row[:3]
    row[1], row[2] = x, y
    game.touch(row, before)


def cmd_move_units(game, args):
    """Guarda en bloque las posiciones de las tropas que han caminado."""
    moves = args.get('moves')
    if not isinstance(moves, list) or not 0 < len(moves) <= 200:
        raise Rejected('invalid_argument', 'La acción enviada no es válida.')
    used = set()
    for move in moves:
        if not isinstance(move, list) or len(move) != 5 or any(type(value) is not int for value in move):
            raise Rejected('invalid_argument', 'La acción enviada no es válida.')
        limit = grid_columns(game.town) * BIG_TILE
        if not is_unit(move[0]) or not (0 <= move[3] < limit and 0 <= move[4] < limit):
            continue
        # Un guardado de posición no debe romper la partida si la unidad ya no está.
        for row in game.town['items']:
            if row[:3] == move[:3] and id(row) not in used:
                used.add(id(row))
                row[1], row[2] = move[3], move[4]
                break


def cmd_orient(game, args):
    row = find(game.town, args)
    if is_unit(row[0]):
        raise Rejected('not_allowed', 'Las unidades no se pueden girar.')
    row[3] = (row[3] + 1) % max(1, attr(row[0], 'max_frame', 1))
    game.touch(row)


def _release(game, row):
    for unit in row[6]:
        game.spawn(unit, row)
    row[6] = []


def cmd_sell(game, args):
    row = find(game.town, args)
    item = get_item_from_id(row[0])
    mine = row[0] in STONES | GOLDS | {REGEN_GOLD, REGEN_STONE}
    if row[0] in TOWN_HALLS or is_enemy(row[0]) or attr(row[0], 'category_id') == 6:
        raise Rejected('not_allowed', 'Este elemento no se puede vender.')
    # Una roca solo estorba en tierra propia; al quitarla, el grupo vuelve a salir fuera.
    if mine and land_id(grid_columns(game.town), row[1], row[2]) not in game.town['expansions']:
        raise Rejected('not_allowed', 'Solo puedes quitar las rocas y vetas de tu territorio.')
    if queue_of(row):
        raise Rejected('busy', 'Espera a que termine el entrenamiento.')
    _release(game, row)
    game.remove(row)
    game.worth(row[0])
    if item['cost_type'] != 'c' and row[0] not in TREES and not mine:
        game.gain(item['cost_type'], num(item['cost']) * SELL_RATIO)


def cmd_store(game, args):
    row = find(game.town, args)
    if row[0] in TOWN_HALLS | TREES | STONES | GOLDS | {REGEN_GOLD, REGEN_STONE} or is_enemy(row[0]) or attr(row[0], 'category_id') == 6:
        raise Rejected('not_allowed', 'Este elemento no se puede guardar.')
    if queue_of(row):
        raise Rejected('busy', 'Espera a que termine el entrenamiento.')
    _release(game, row)
    game.remove(row)
    game.change_stored(row[0], 1)
    game.count('store')


def cmd_upgrade(game, args):
    row = find(game.town, args)
    target = get_item_from_id(attr(row[0], 'upgrades_to'))
    if is_unit(row[0]) or not target or not num(target['id']):
        raise Rejected('not_available', 'Este edificio no tiene más mejoras.')
    if game.town['level'] < num(target['min_level']):
        raise Rejected('level', f'Necesitas el nivel {target["min_level"]}.')
    if queue_of(row):
        raise Rejected('busy', 'Espera a que termine el entrenamiento.')
    if size_of(target['id']) != size_of(row[0]):
        check_space(game.town, num(target['id']), row[1], row[2], ignore=row)
    game.pay(target['cost_type'], num(target['cost']))
    old = get_item_from_id(row[0])
    if old['cost_type'] != 'c':
        game.gain(old['cost_type'], num(old['cost']) * SELL_RATIO)
    game.worth(row[0])
    before = row[:3]
    row[0], row[5] = num(target['id']), 0
    row[3] = min(row[3], max(0, num(target['max_frame'], 1) - 1))
    game.touch(row, before)
    game.gain_xp(game.fresh(target['cost_type'], num(target['cost']), num(target['xp'])))
    game.count('upgrade')


def seconds_to_collect(item_id):
    return float(get_item_from_id(item_id).get('activation') or 0)


def production(row, level):
    """Lo que rinde un edificio lleno; más aldeanos y más nivel rinden más."""
    item = get_item_from_id(row[0])
    base = num(item['collect'])
    workers = max(1, len(row[6]))
    amount = math.floor(base + (workers - 1) * base * 0.2)
    if item['collect_type'] == 'g':
        amount *= next((factor for top, factor in ((10, 1), (15, 2), (20, 3), (25, 4)) if level <= top), 5)
    return amount


def cmd_collect(game, args):
    row = find(game.town, args)
    item = get_item_from_id(row[0])
    kind, special = item['collect_type'], legends.gather(game, row)
    if special:
        if game.now - row[4] < int(seconds_to_collect(row[0])):
            raise Rejected('not_ready', 'Todavía se está produciendo.')
        special()
        row[4] = game.now
        game.touch(row)
        return
    if is_unit(row[0]) or row[0] in TREES | STONES | GOLDS or num(item['collect']) <= 0 or kind not in RESOURCE_NAMES:
        raise Rejected('not_available', 'Aquí no hay nada que recoger.')
    if num(item['unit_capacity']) > 0 and not row[6]:
        raise Rejected('no_workers', 'Envía un aldeano a trabajar aquí primero.')
    if game.now - row[4] < int(seconds_to_collect(row[0])):
        raise Rejected('not_ready', 'Todavía se está produciendo.')
    amount = production(row, game.town['level'])
    if subcat(row[0]) == FARM:  # Las granjas se reconstruyen con madera en cada cosecha.
        game.pay('w', round(num(item['collect']) / 3))
    game.gain(kind, amount)
    game.gain_xp(num(item['collect_xp']))
    row[4] = game.now
    game.touch(row)
    game.count(f'collect:{subcat(row[0])}')
    if subcat(row[0]) == 124:
        game.count(f'collect:124{kind}')
    game.events.append({'type': 'collect', 'resource': kind, 'amount': amount, 'x': row[1], 'y': row[2]})


def cmd_harvest(game, args):
    row = find(game.town, args)
    if row[0] not in TREES | STONES | GOLDS:
        raise Rejected('not_available', 'Aquí no hay nada que recoger.')
    workers = sum(1 for other in game.town['items'] if is_worker(other[0]))
    pace = workers * legends.harvest_factor(game, row[0] in TREES)
    if not workers:
        raise Rejected('no_workers', 'Necesitas un aldeano libre.')
    # Cupo temporal: impide talar el mapa de golpe con peticiones fabricadas.
    pool = game.state.setdefault('harvest', {'at': game.now, 'left': workers})
    left = min(pace + 1, float(pool['left']) + max(0, game.now - num(pool['at'])) * pace / HARVEST_SECONDS)
    if left < 1:
        raise Rejected('not_ready', 'Tus aldeanos todavía están trabajando.')
    pool.update(at=game.now, left=round(left - 1, 3))
    item = get_item_from_id(row[0])
    kind = item['collect_type']
    amount = num(item['collect']) or TREE_WOOD
    if row[0] in TREES:
        game.remove(row)
        game.count('harvest:w')
    else:
        before = row[:3]
        row[0] = REGEN_GOLD if row[0] in GOLDS else REGEN_STONE
        row[4] = game.now
        game.touch(row, before)
        game.count('harvest:' + kind)
    game.gain(kind, amount)
    game.gain_xp(num(item['collect_xp']))
    game.events.append({'type': 'collect', 'resource': kind, 'amount': amount, 'x': row[1], 'y': row[2]})
    legends.search(game, legends.HARVEST)


def cmd_push_unit(game, args):
    unit, building = find(game.town, args), find(game.town, args, 'b')
    capacity = attr(building[0], 'unit_capacity')
    if not is_unit(unit[0]) or is_enemy(unit[0]) or is_unit(building[0]) or not capacity or building[0] in TREES | STONES | GOLDS:
        raise Rejected('not_allowed', 'Esa unidad no puede entrar ahí.')
    special = legends.enter(game, unit, building)
    if special:
        return
    if special is None and attr(building[0], 'collect') > 0 and not is_worker(unit[0]) and not wilds.grazes(unit[0], building[0]):
        raise Rejected('not_allowed', 'Solo los aldeanos pueden trabajar aquí.')
    if len(building[6]) >= capacity:
        raise Rejected('full', 'El edificio está lleno.')
    if not building[6] or building[0] == legends.HATCHERY:
        building[4] = game.now  # La producción empieza con el primer trabajador; la cría, con la pareja.
    game.remove(unit)
    building[6].append(unit[0])
    game.touch(building)
    game.count(f'push:{subcat(building[0])}')


def cmd_pop_unit(game, args):
    row = find(game.town, args)
    if not row[6]:
        raise Rejected('not_found', 'No hay unidades dentro.')
    unit = row[6].pop()
    game.touch(row)
    game.spawn(unit, row)


def unit_cost(town, unit_id):
    """[(recurso, cantidad)] para entrenar, con herrería y universidad."""
    unit = get_item_from_id(unit_id)
    cost, kind = num(unit['cost']), unit['cost_type']
    owned = {subcat(row[0]) for row in town['items']}
    functional = subcat(unit_id)
    if (functional in (78, 79, 80) and 131 in owned) or (functional == 81 and 134 in owned):
        cost = math.floor(cost * 0.9)
    prices = [(kind, cost)]
    if kind == 'g' and functional != WORKER:
        prices.append(('f', cost * 2))
    return prices


def cmd_train(game, args):
    row = find(game.town, args)
    unit_id = attr(row[0], 'trains')
    if is_unit(row[0]) or not unit_id or not is_unit(unit_id):
        raise Rejected('not_available', 'Este edificio no entrena unidades.')
    queue = queue_of(row)
    if len(queue) >= MAX_QUEUE:
        raise Rejected('full', 'La cola de entrenamiento está llena.')
    used, limit = population(game.town)
    if used + attr(unit_id, 'population') > limit:
        raise Rejected('population', 'No hay población libre. Construye más casas.')
    prices, xp = unit_cost(game.town, unit_id), attr(unit_id, 'xp')
    for kind, amount in prices:
        game.pay(kind, amount)
    kind, cost = prices[0]
    if cost < shop.price(get_item_from_id(unit_id))[1]:  # La herrería y la universidad la abaratan.
        game.note(unit_id, {kind: cost})
    fresh = game.fresh(kind, cost, xp)
    start = max([game.now] + [entry[1] for entry in queue])
    row[7]['queue'] = queue + [[unit_id, start + max(1, attr(unit_id, 'training_time', 5))] + ([] if fresh == xp else [fresh])]
    game.touch(row)


def cmd_settle(game, args):
    """Recoge entrenamientos terminados; settle() ya se ejecuta siempre."""


def expansion_price(town):
    prices = get_game_config()['expansion_prices']
    return prices[min(max(len(town['expansions']) - 1, 0), len(prices) - 1)]


def cmd_expand(game, args):
    columns = grid_columns(game.town)
    land = integer(args, 'land', 1, columns * columns)
    owned = game.town['expansions']
    if land in owned:
        raise Rejected('not_available', 'Ese territorio ya es tuyo.')
    column, line = (land - 1) % columns, (land - 1) // columns
    if not any(abs((other - 1) % columns - column) + abs((other - 1) // columns - line) == 1 for other in owned):
        raise Rejected('not_available', 'Solo puedes ampliar hacia un territorio contiguo.')
    price = expansion_price(game.town)
    if args.get('with') == 'cash':
        game.pay('c', num(price['cash']))
    else:
        game.pay('g', num(price['coins']))
    owned.append(land)
    game.count('expand')


def cmd_name_map(game, args):
    name = args.get('name')
    name = ' '.join(name.split()) if isinstance(name, str) else ''
    if not 1 <= len(name) <= 24 or not name.isprintable():
        raise Rejected('invalid_argument', 'El nombre debe tener entre 1 y 24 caracteres.')
    names = game.player.setdefault('map_names', [''])
    names.extend([''] * (game.town_index + 1 - len(names)))
    names[game.town_index] = name
    game.count('name')


def cmd_exchange(game, args):
    values = get_game_config()['globals']
    game.pay('c', num(values['EXCHANGE_CASH'], 5))
    game.gain('g', num(values['EXCHANGE_GOLD'], 2500))


# -------------------------------------------------------------------- bono diario

def daily(game):
    """Bono diario del original: cinco premios seguidos; si se salta un día, se empieza otra vez.

    Comparte bonusNextId y timestampLastBonus con el cliente Flash. El día cambia a las 00:00 UTC.
    """
    days = game.now // 86400 - num(game.private.get('timestampLastBonus')) // 86400
    streak = max(0, num(game.private.get('bonusNextId')) - 1) if days <= 1 else 0
    return {'ready': days >= 1, 'day': streak % len(daily_prizes())}


def daily_prizes():
    return get_game_config()['globals']['DAILY_BONUS_CONFIG']


def cmd_daily(game, args):
    state = daily(game)
    if not state['ready']:
        raise Rejected('not_ready', 'Ya has recogido el bono de hoy. Vuelve mañana.')
    prize = daily_prizes()[state['day']]
    hero = None
    if prize['type'] == 'hero':
        hero = random.choice(get_game_config()['globals']['DAILY_BONUS_CONFIG_HEROES'])
        game.change_stored(hero, 1)
    else:
        game.gain(prize['type'], num(prize['qty']))
    game.private['bonusNextId'] = state['day'] + 2
    game.private['timestampLastBonus'] = game.now
    game.count('daily')
    game.events.append({'type': 'daily', 'kind': prize['type'], 'amount': num(prize['qty']), 'id': hero})


# ------------------------------------------------- máquinas del tiempo y del clima

WEATHER_MACHINE, TIME_MACHINE = 373, 1463
MACHINES = {WEATHER_MACHINE, TIME_MACHINE}
SKINS = (0, 1, 2, 4, 5, 6)  # Pradera, desierto, nieve, montaña, jungla y nubes.
# Relojes del cliente Flash que también adelanta un viaje en el tiempo.
OLD_CLOCKS = ('timestampLastBonus', 'kompuLastTimeStamp', 'timeStampTakeCare', 'timeStampTakeCareMonster', 'riderTimeStamp', 'timeStampTemple',
              'timeStampTemple9510', 'timeStampTemple9511', 'timeStampTemple9512',
              'timeStampHeavySiegePeriod', 'timeStampHeavySiegeAttack', 'timeStampDartsReset', 'timeStampDartsNewFree', 'lastEnemySpawn')


def time_packets():
    return [(float(packet['hours']), num(packet['price'])) for packet in get_game_config()['globals']['TIME_MACHINE']]


def hourglasses(game):
    """Relojes de arena guardados, en la misma lista que usaba el cliente Flash."""
    kept = game.private.get('countTimePacket')
    kept = kept if isinstance(kept, list) else []
    return [max(0, num(kept[index])) if index < len(kept) else 0 for index in range(len(time_packets()))]


def needs(game, machine):
    if not any(row[0] == machine for row in game.town['items']):
        raise Rejected('not_available', 'Necesitas construir esa máquina en tu imperio.')


def cmd_time_buy(game, args):
    needs(game, TIME_MACHINE)
    packets, kept = time_packets(), hourglasses(game)
    index = integer(args, 'packet', 0, len(packets) - 1)
    game.pay('c', packets[index][1])
    kept[index] += 1
    game.private['countTimePacket'] = kept


def cmd_time_use(game, args):
    """Viajar al futuro equivale a que todo hubiera empezado antes."""
    needs(game, TIME_MACHINE)
    packets, kept = time_packets(), hourglasses(game)
    index = integer(args, 'packet', 0, len(packets) - 1)
    if not kept[index]:
        raise Rejected('not_available', 'Compra ese reloj de arena antes de usarlo.')
    kept[index] -= 1
    game.private['countTimePacket'] = kept
    seconds = int(packets[index][0] * 3600)
    for row in game.town['items']:
        if row[4] > 0:
            row[4] = max(1, row[4] - seconds)
        if queue_of(row):
            row[7]['queue'] = [[unit, end - seconds, *xp] for unit, end, *xp in queue_of(row)]
    for last in (game.state.get('skirmishes') or {}).values():
        if isinstance(last, dict) and num(last.get('at')):
            last['at'] = num(last['at']) - seconds
    for clock in OLD_CLOCKS:
        if num(game.private.get(clock)) > seconds:
            game.private[clock] = num(game.private[clock]) - seconds
    game.state['travelled'] = num(game.state.get('travelled')) + seconds
    game.settle()
    game.count('travel')
    game.events.append({'type': 'travel', 'seconds': seconds})


def skins_owned(game):
    unlocked = game.private.get('unlockedSkins')
    pairs = enumerate(unlocked) if isinstance(unlocked, list) else (unlocked or {}).items()
    return sorted({0, num(game.town.get('skin'))} | {num(key) for key, value in pairs if value in (True, 'true', 1)})


def cmd_skin(game, args):
    needs(game, WEATHER_MACHINE)
    skin = args.get('skin')
    if type(skin) is not int or skin not in SKINS:
        raise Rejected('invalid_argument', 'La acción enviada no es válida.')
    if skin not in skins_owned(game):
        game.pay('c', num(get_game_config()['globals']['COST_UNLOCK_SKIN']))
        unlocked = game.private.setdefault('unlockedSkins', {})
        if isinstance(unlocked, list):
            unlocked.extend([False] * (skin + 1 - len(unlocked)))
            unlocked[skin] = True
        else:
            unlocked[str(skin)] = True
    game.town['skin'] = skin


def market_day(game):
    return (game.now + num(game.state.get('travelled'))) // 86400


def market_prices(game):
    values = get_game_config()['globals']
    traded = game.state.get('trades') or {}
    if num(traded.get('day')) != market_day(game):
        traded = {}
    result = {}
    for kind in ('w', 's', 'f'):
        base = num(values['MARKET_BASE_COSTS'][kind])
        steps = num(traded.get(kind))
        price = base * (1 + float(values['MARKET_INCREMENT']) * steps)
        result[kind] = {'buy': round(price), 'sell': math.floor(price * float(values['MARKET_SELL_PERCENTAGE'])),
                        'left': max(0, 20 - abs(steps))}
    return result


def cmd_trade(game, args):
    kind, amount, sell = args.get('resource'), integer(args, 'amount', 100, 300), args.get('sell') is True
    if kind not in ('w', 's', 'f') or amount % 100:
        raise Rejected('invalid_argument', 'La acción enviada no es válida.')
    if not any(subcat(row[0]) == 132 for row in game.town['items']):
        raise Rejected('not_available', 'Construye un mercado para comerciar.')
    price = market_prices(game)[kind]
    if price['left'] < 1:
        raise Rejected('not_ready', 'El mercado no acepta más tratos hoy.')
    lots = amount // 100
    if sell:
        game.pay(kind, amount)
        game.gain('g', price['sell'] * lots)
    else:
        game.pay('g', price['buy'] * lots)
        game.gain(kind, amount)
    day = market_day(game)
    traded = game.state.get('trades') or {}
    if num(traded.get('day')) != day:
        traded = {'day': day}
    traded[kind] = num(traded.get(kind)) + (-1 if sell else 1)
    game.state['trades'] = traded
    game.count('trade')


def cmd_kill(game, args):
    """Baja de una patrulla enemiga en el propio imperio."""
    row = find(game.town, args)
    if not is_enemy(row[0]):
        raise Rejected('not_allowed', 'Solo cuentan las tropas enemigas.')
    if not any(attr(other[0], 'attack') > 0 and not is_enemy(other[0]) and other[0] not in TREES for other in game.town['items']):
        raise Rejected('not_allowed', 'No tienes tropas para combatir.')
    # Como mucho una baja por segundo, con un margen de cinco seguidas.
    pool = game.state.setdefault('kills', {'at': game.now, 'left': 5})
    left = min(5, float(pool['left']) + max(0, game.now - num(pool['at'])))
    if left < 1:
        raise Rejected('not_ready', 'Demasiadas bajas seguidas.')
    pool.update(at=game.now, left=left - 1)
    game.remove(row)
    game.gain_xp(attr(row[0], 'collect_xp'))
    game.count('kill')
    if str(row[0]) in SLAIN:
        game.count(f'slay:{row[0]}')
    legends.search(game, legends.MOB)


def cmd_objectives(game, args):
    """Cobra de una vez todos los encargos cumplidos: un imperio veterano llega con decenas."""
    ready = [row for row in objectives(game) if not row['done'] and row['progress'] >= row['goal']]
    if not ready:
        raise Rejected('not_ready', 'Todavía no has completado el objetivo.')
    for key in ('completedMissions', 'rewardedMissions'):
        game.private.setdefault(key, []).extend(row['id'] for row in ready)
    gold = sum(row['reward'] for row in ready)
    game.gain('g', gold)
    game.gain_xp(sum(row['xp'] for row in ready))
    game.events.append({'type': 'objectives', 'count': len(ready), 'amount': gold})


def cmd_objective(game, args):
    wanted = integer(args, 'id')
    index = next((index for index, entry in enumerate(quests.OBJECTIVES) if entry[0] == wanted), None)
    current = None if index is None or wanted in rewarded(game) else objective_row(game, index)
    if current is None:
        raise Rejected('not_available', 'Ese objetivo ya no está activo.')
    if current['progress'] < current['goal']:
        raise Rejected('not_ready', 'Todavía no has completado el objetivo.')
    game.private.setdefault('completedMissions', []).append(current['id'])
    game.private.setdefault('rewardedMissions', []).append(current['id'])
    game.gain('g', current['reward'])
    game.gain_xp(current['xp'])
    game.events.append({'type': 'objective', 'title': current['title'], 'amount': current['reward']})


import html5_legends as legends  # noqa: E402  Usa lo definido hasta aquí.
import html5_shop as shop  # noqa: E402
import html5_wilds as wilds  # noqa: E402

COMMANDS = {name[4:]: function for name, function in list(globals().items()) if name.startswith('cmd_')} | legends.COMMANDS | shop.COMMANDS | {'capture': wilds.cmd_capture}


def execute(game, name, args):
    function = COMMANDS.get(name) if isinstance(name, str) else None
    if function is None or not isinstance(args, dict):
        raise Rejected('unknown_command', 'La acción enviada no es válida.')
    game.settle()
    return function(game, args)


# ------------------------------------------------------------------- objetivos

def chain(item_id):
    """El edificio y todo aquello en lo que puede mejorarse."""
    family = set()
    while item_id and item_id not in family and get_item_from_id(item_id):
        family.add(item_id)
        item_id = attr(item_id, 'upgrades_to')
    return family


def _own(game, wanted):
    total = 0
    for row in game.town['items']:
        if is_unit(row[0]):
            continue
        if wanted.endswith('x'):
            total += str(attr(row[0], 'subcategory_id')) == wanted[:-1]
        elif wanted[-1].isalpha():
            total += subcat(row[0]) == int(wanted[:-1]) and get_item_from_id(row[0])['collect_type'] == wanted[-1]
        else:
            total += subcat(row[0]) == int(wanted)
    return total


def count_for(game, counter):
    """Cuánto lleva el jugador de lo que pide un objetivo; lo que no mira el mapa son contadores."""
    kind, _, wanted = counter.partition(':')
    if kind == 'own':
        return _own(game, wanted)
    if kind == 'has':
        ids = set().union(*(chain(int(value)) for value in wanted.split(',')))
        return sum(row[0] in ids for row in game.town['items'])
    if kind == 'staff':
        ids = {int(value) for value in wanted.split(',')}
        return max((len(row[6]) for row in game.town['items'] if row[0] in ids), default=0)
    if kind == 'people':
        return population(game.town)[0]
    if kind == 'land':
        return len(game.town['expansions']) - 1
    if kind == 'hero':
        return sum(row[0] in legends.heroes() for row in game.town['items'])
    if kind == 'isle':
        return stars_won(game, wanted)
    if kind == 'group':
        return sum(isle.group == wanted and stars_won(game, isle.id) > 0 for isle in quests.ISLES)
    if kind == 'slay':
        return sum(num(game.state['stats'].get('slay:' + value)) for value in wanted.split(','))
    if counter == 'collect':
        return sum(num(game.state['stats'].get(f'collect:{value}')) for value in (121, 122, 123, 124))
    return num(game.state['stats'].get(counter))


def objective_row(game, index):
    mission, title, hint, counter, goal = quests.OBJECTIVES[index]
    return {'id': mission, 'title': title, 'hint': hint, 'goal': goal, 'step': index + 1, 'go': counter,
            'total': len(quests.OBJECTIVES), 'progress': min(goal, count_for(game, counter)),
            'reward': 50 + min(index, 26) * 25 + max(0, index - 26) * 10, 'xp': 5 + index * 3}


def rewarded(game):
    return {num(value) for value in game.private.get('rewardedMissions') or []}


def objective(game):
    """El encargo del rey que se enseña: el primero sin cobrar."""
    done = rewarded(game)
    for index, entry in enumerate(quests.OBJECTIVES):
        if entry[0] not in done:
            return objective_row(game, index)
    return None


def objectives(game):
    done = rewarded(game)
    return [{**objective_row(game, index), 'done': entry[0] in done} for index, entry in enumerate(quests.OBJECTIVES)]


# ----------------------------------------------------------------- escaramuzas

SEA_FRAME = 5
MAX_SQUAD = 100
STARS = 3
PAUSE = 300  # Para repetir una isla por el mismo oro; para la estrella siguiente no se espera.


def isle_by_id(mission):
    return next((isle for isle in quests.ISLES if isle.id == mission), None)


def stars_won(game, mission):
    past = (game.state.get('skirmishes') or {}).get(mission)
    return max(1, num(past.get('stars'))) if isinstance(past, dict) else 0


def is_hall(item_id):
    return num(item_id) in TOWN_HALLS or subcat(item_id) == 135


def goal_of(rows):
    """Otro imperio cae en cuanto cae su ayuntamiento; si no tiene, hay que derrotar a todos."""
    return 'hall' if any(is_hall(row[0]) for row in rows) else 'all'


def is_neutral(item_id):
    return str(get_item_from_id(item_id).get('race')) == 'n'


def nearest_land(rows, tiles, x, y, taken):
    """Casilla de tierra libre más cercana, para lo que el guion ponía sobre la marcha."""
    for reach in range(50):
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                cell = (x + dx, y + dy)
                if (max(abs(dx), abs(dy)) == reach and cell not in taken and 0 <= cell[0] < 5 * BIG_TILE and 0 <= cell[1] < 5 * BIG_TILE
                        and tiles[land_id(5, *cell) - 1] != SEA_FRAME):
                    return cell
    return x, y


def isle_items(isle, stars=1):
    """Escenario de una isla: (elementos, aliados que luchan contigo, poder de cada enemigo)."""
    with open(os.path.join(QUESTS_DIR, isle.id + '.json'), encoding='utf-8') as source:
        rows = json.load(source)['map']['items']
    rows = normalize_town({'items': [list(row) for row in rows], 'expansions': [13]})['items']
    altar = next(((row[1], row[2]) for row in rows if row[0] in isle.drop), None)
    rows = [row for row in rows if row[0] not in isle.drop and (row[1], row[2]) not in isle.drop]
    friends = [row for row in rows if row[0] in isle.lent]
    if isle.group == 'islas':  # Los prisioneros de los trolls pelean de tu lado, como en el original.
        friends = [row for row in rows if is_unit(row[0]) and get_item_from_id(row[0]).get('race') == 'h' and row[0] != quests.RAVAGER]
    taken = {cell for row in rows for cell in footprint(row[0], row[1], row[2])}

    def put(item_id, near):
        cell = nearest_land(rows, isle.tiles, *near, taken)
        taken.update(footprint(item_id, *cell))
        row = [item_id, *cell, 0, 0, 0, [], {}]
        rows.append(row)
        return row

    for item_id, near in isle.add:
        put(item_id, near or altar)
    power = {item_id: list(levels[min(stars, len(levels)) - 1]) for item_id, levels in isle.power.items()}
    enemies = foes(rows, friends, isle.power)
    if isle.goal == 'hall':
        factor = quests.HALL_POWER[stars - 1]
        if factor != 1:
            for item_id in {row[0] for row in enemies}:
                power.setdefault(item_id, [round(attr(item_id, 'life') * factor), round(attr(item_id, 'attack') * factor)])
    elif stars > 1:
        troops = [row for row in enemies if is_unit(row[0]) and row[0] not in isle.power]
        copies = min(len(troops) * (stars - 1), max(0, quests.CROWD - len(enemies)))
        for index in range(copies):
            row = troops[index * len(troops) // copies] if copies < len(troops) else troops[index % len(troops)]
            put(row[0], (row[1], row[2]))
        factor = len(troops) * stars / max(1, len(troops) + copies)
        if factor > 1.01:
            for item_id in {row[0] for row in troops}:
                power.setdefault(item_id, [round(attr(item_id, 'life') * factor), attr(item_id, 'attack')])
    return rows, friends, power


def waves_of(isle, draw):
    """Oleadas de una supervivencia: [segundos hasta la siguiente, [[tropa, x, y]…]]."""
    gate, result = None, []
    for pause, kinds, amount, times in quests.WAVES[isle.id]:
        for _ in range(times):
            gate = draw.choice([place for place in quests.GATES if place != gate])
            result.append([pause, [[draw.choice(kinds), *gate] for _ in range(amount)]])
    return result


def village_items(town):
    town = normalize_town(town)
    rows = [[row[0], row[1], row[2], row[3], 0, 0, [], {}] for row in town['items'] if not is_enemy(row[0])]
    return rows


def foes(rows, friends=(), extra=()):
    """Lo que hay que derrotar: tropas y edificios que atacan, más el ayuntamiento."""
    return [row for row in rows if not any(row is friend for friend in friends)
            and ((is_unit(row[0]) and not is_worker(row[0]) and not is_neutral(row[0])) or is_hall(row[0]) or row[0] in extra
                 or (attr(row[0], 'attack') > 0 and row[0] not in TREES and attr(row[0], 'category_id') != 4))]


def reachable(rows, tiles, columns):
    """Casillas de tierra unidas a pie; las murallas cuentan porque se derriban."""
    limit = columns * BIG_TILE
    solid = set()
    for row in rows:
        if row[0] in TREES or (not is_unit(row[0]) and is_neutral(row[0])):
            solid.update(footprint(row[0], row[1], row[2]))

    def land(cell):
        x, y = cell
        return (0 <= x < limit and 0 <= y < limit and cell not in solid
                and (not tiles or tiles[land_id(columns, x, y) - 1] != SEA_FRAME))
    return land


def spawn_point(rows, tiles, columns):
    """Punto de desembarco: tierra firme alejada del enemigo pero conectada."""
    enemies = foes(rows)
    land = reachable(rows, tiles, columns)
    seeds = [(row[1], row[2]) for row in enemies if land((row[1], row[2]))]
    if not seeds:
        return columns * BIG_TILE // 2, columns * BIG_TILE // 2
    distance, frontier = {seed: 0 for seed in seeds}, list(seeds)
    blocked = {cell for row in rows if not is_unit(row[0]) for cell in footprint(row[0], row[1], row[2])}
    while frontier:
        following = []
        for x, y in frontier:
            for cell in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if cell not in distance and land(cell):
                    distance[cell] = distance[(x, y)] + 1
                    following.append(cell)
        frontier = following

    def room(cell):  # Hueco para desplegar varias unidades juntas.
        around = [(cell[0] + dx, cell[1] + dy) for dx in range(-2, 3) for dy in range(-2, 3)]
        return all(other in distance and other not in blocked for other in around)
    options = [cell for cell in distance if 12 <= distance[cell] <= 30 and room(cell)]
    options = options or [cell for cell in distance if cell not in blocked]
    return max(options, key=lambda cell: (min(distance[cell], 22), cell[0] + cell[1]))


def start_skirmish(game, mission, squad, village=None, stars=1):
    """Registra la batalla en el guardado y devuelve el escenario."""
    friends, power, goal, waves = [], {}, 'all', []
    if village is None:
        isle = isle_by_id(mission)
        if isle is None:
            raise Rejected('not_found', 'Esa batalla no existe.')
        if type(stars) is not int or not 1 <= stars <= len(isle.gold):
            raise Rejected('invalid_argument', 'La acción enviada no es válida.')
        if game.town['level'] < isle.level:
            raise Rejected('level', f'Necesitas el nivel {isle.level}.')
        best = stars_won(game, mission)
        if stars > best + 1:
            raise Rejected('not_available', 'Gana antes la isla con una estrella menos.')
        name, terrain, tiles, goal, columns = isle.name, isle.terrain, isle.tiles, isle.goal, 5
        rows, friends, power = isle_items(isle, stars)
        gold = isle.gold[stars - 1] // (4 if stars <= best else 1)
        if goal == 'relic':
            waves = waves_of(isle, random)
    else:
        rows, columns = village_items(village['town']), grid_columns(village['town'])
        goal = goal_of(rows)
        name, terrain, tiles, mission = village['name'], 1000 + num(village['town'].get('skin')), None, 'v:' + village['id']
        gold = min(1500, 200 + 60 * num(village['town'].get('level'), 1))
    if not isinstance(squad, list) or not 0 < len(squad) <= MAX_SQUAD:
        raise Rejected('no_army', 'Elige al menos una unidad de combate.')
    pool, units = list(game.town['items']), []
    for member in squad:
        row = next((row for row in pool if row[:3] == member), None)
        if row is None or not is_unit(row[0]) or is_enemy(row[0]) or is_worker(row[0]):
            raise Rejected('not_found', 'Una de las unidades elegidas ya no está disponible.')
        pool.remove(row)
        units.append(row[:3])
    last = game.state.setdefault('skirmishes', {}).get(mission) or {}
    # La estatua de Odín daba cuatro ataques al día en vez de tres.
    pause = PAUSE if village is None else 1350 if legends.owns(game, legends.ODIN) else 1800
    wait = pause - (game.now - num(last.get('at'))) if village is not None or stars <= best else 0
    if wait > 0:
        raise Rejected('not_ready', f'Podrás volver a esta batalla en {wait // 60 + 1} min.')
    enemies = [] if waves else foes(rows, friends, power)
    targets = Counter(str(row[0]) for row in enemies) + Counter(str(row[0]) for _, troop in waves for row in troop)
    if not targets:
        raise Rejected('not_available', 'Ese imperio no tiene defensas que combatir.')
    battle = {'token': secrets.token_urlsafe(18), 'mission': mission, 'name': name, 'gold': gold, 'goal': goal, 'stars': stars,
              'at': game.now, 'units': units, 'enemies': dict(targets)}
    game.state['battle'] = battle
    if village is None and isle.spawn:
        x, y = isle.spawn
    else:
        x, y = spawn_point(rows, tiles, columns)
    return {'token': battle['token'], 'name': name, 'gold': gold, 'terrain': terrain, 'tiles': tiles, 'goal': goal, 'stars': stars,
            'columns': columns, 'expansions': None if tiles else village['town']['expansions'], 'power': power, 'waves': waves,
            'hold': quests.HOLD if waves else 0, 'items': rows, 'spawn': [x, y], 'units': units, 'enemies': [row[:3] for row in enemies], 'friends': [row[:3] for row in friends]}


def finish_skirmish(game, args):
    """Valida el resultado contra lo registrado al empezar y paga una sola vez."""
    battle = game.state.get('battle')
    token = args.get('token')
    if not battle or not isinstance(token, str) or not secrets.compare_digest(token.encode(), battle['token'].encode()):
        raise Rejected('not_found', 'Esa batalla ya ha terminado.')
    kills, lost = args.get('kills'), args.get('lost')
    if not isinstance(kills, dict) or not isinstance(lost, list) or len(lost) > MAX_SQUAD:
        raise Rejected('invalid_argument', 'El resultado de la batalla no es válido.')
    enemies, xp, total = battle['enemies'], 0, 0
    for item_id, amount in kills.items():
        if type(amount) is not int or not 0 <= amount <= num(enemies.get(item_id)):
            raise Rejected('invalid_argument', 'El resultado de la batalla no es válido.')
        xp += attr(item_id, 'collect_xp') * amount
        total += amount
    if total and game.now - num(battle['at']) < min(20, max(3, total // 10)):
        raise Rejected('not_ready', 'La batalla ha terminado demasiado pronto.')
    remaining = [list(unit) for unit in battle['units']]
    for unit in lost:
        if unit not in remaining:
            raise Rejected('invalid_argument', 'El resultado de la batalla no es válido.')
        remaining.remove(unit)
    # Gana quien derriba el ayuntamiento o acaba con todos, aunque su último kamikaze caiga en la misma explosión.
    if battle.get('goal') == 'hall':
        won = any(is_hall(item_id) and amount for item_id, amount in kills.items())
    else:
        won = all(num(kills.get(item_id)) == num(amount) for item_id, amount in enemies.items())
    survival = battle.get('goal') == 'relic'
    if survival and args.get('held') is True and game.now - num(battle['at']) >= quests.HOLD:
        won = True
    if survival:  # Como en el original, aquí no se pierde a nadie.
        lost = []
    buried = 0
    for unit in lost:
        row = next((row for row in game.town['items'] if row[:3] == unit), None)
        if row is not None:
            game.remove(row)
            game.worth(row[0])
            buried += legends.fell(game, row[0])
    gold = num(battle['gold']) if won else 0
    if won:
        game.gain('g', gold)
        best = max(stars_won(game, battle['mission']), num(battle.get('stars'), 1))
        game.state['skirmishes'][battle['mission']] = {'at': game.now, 'stars': best}
        game.count('skirmish')
    game.count('kill', total)
    game.gain_xp(min(xp, 7500))
    for item_id, amount in kills.items():
        if item_id in SLAIN and amount:
            game.count('slay:' + item_id, amount)
    invaded = battle['mission'].startswith('v:')
    if invaded:
        game.count('assault')
        if won:
            game.count('raid')
    for _ in range(min(total, 60)):
        legends.search(game, legends.ASSAULT if invaded else legends.MOB)
    if won and not invaded:  # El jefe de la isla guarda un cofre y las piezas del templo.
        legends.search(game, random.choice((legends.BOSS, legends.CHEST)), sure=True)
        legends.search(game, legends.HARDCORE, sure=True)
    del game.state['battle']
    return {'won': won, 'gold': gold, 'xp': min(xp, 7500), 'kills': total, 'lost': len(lost), 'buried': buried}


def list_skirmishes(game):
    history = game.state.get('skirmishes') or {}
    result = []
    for isle in quests.ISLES:
        past = history.get(isle.id)
        best = stars_won(game, isle.id)
        enemies = _isle_enemies(isle.id)
        result.append({'id': isle.id, 'name': isle.name, 'group': isle.group, 'terrain': isle.terrain, 'level': isle.level, 'goal': isle.goal,
                       'gold': [amount // (4 if index < best else 1) for index, amount in enumerate(isle.gold)],
                       'won': bool(past), 'stars': best, 'wait': max(0, PAUSE - (game.now - num(past['at']))) if past else 0,
                       'enemies': enemies})
    return result


@lru_cache(maxsize=None)
def _isle_enemies(mission):
    """Enemigos de cada isla con una estrella; no cambian, así que se cuentan una sola vez."""
    isle = isle_by_id(mission)
    if isle.goal == 'relic':
        count = Counter()
        for _, kinds, amount, times in quests.WAVES[isle.id]:
            for kind in kinds:
                count[kind] += amount * times // len(kinds)
    else:
        rows, friends, power = isle_items(isle)
        count = Counter(row[0] for row in foes(rows, friends, power))
    return [[item_id, amount] for item_id, amount in count.most_common()]
