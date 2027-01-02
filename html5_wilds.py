"""Lo silvestre: los bosques, rocas y vetas que rodean el imperio y los animales que andan sueltos por fuera.

Son las cuentas de ``core.MapInitializer``, del cliente de 2011: cada vez que se abre la partida se repone lo que falta,
siempre en parcelas que no son del jugador. Solo añade; nunca mueve ni quita nada de lo que ya hay en el mapa.
"""
import random
from collections import Counter
from itertools import product

from get_game_config import get_game_config
from get_player_info import SPAWN_ANCHORS
from html5_game import (BIG_TILE, GOLDS, REGEN_GOLD, REGEN_STONE, STONES, TREES, Rejected, free_tile_near, grid_columns, integer, is_enemy,
                        is_unit, land_id, num, occupied)

# Piezas, la que se está regenerando, cuántos grupos y de cuántas a cuántas por grupo.
GROUPS = ((GOLDS, {REGEN_GOLD}, 3, 5, 7), (STONES, {REGEN_STONE}, 3, 5, 7), (TREES, set(), 10, 16, 20))
LOOSE_TREES = 100
SHEEP, COW, HORSE, BOAR = 505, 504, 571, 584
HERDS = ((SHEEP, 7, 1), (COW, 7, 1), (HORSE, 6, 11))  # Animal, cuántos a la vez y desde qué nivel.
# El rancho de cada animal. En 2011 eran ellos, y no los aldeanos, quienes vivían dentro.
RANCHES = {SHEEP: (11, 190, 191), COW: (12, 192, 193, 49997), BOAR: (340, 341, 342, 49998)}
REACH = 2  # Parcelas de distancia al territorio: en los mapas grandes, más lejos no se encontrarían.


def grazes(unit_id, building_id):
    return num(building_id) in RANCHES.get(num(unit_id), ())


def parcel(columns, land):
    return (land - 1) % columns, (land - 1) // columns


def outskirts(town):
    """Casillas libres de las parcelas que rodean el territorio: {parcela: {(x, y), …}}."""
    columns = grid_columns(town)
    owned = set(town['expansions'])
    homes = [parcel(columns, land) for land in owned]
    taken = occupied(town) | {(row[1], row[2]) for row in town['items']}
    for x, y in SPAWN_ANCHORS:  # Por aquí llegan las patrullas de trolls.
        taken.update(product(range(x - 2, x + 4), range(y - 2, y + 4)))
    fields = {}
    for land in range(1, columns * columns + 1):
        column, line = parcel(columns, land)
        if land in owned or all(max(abs(column - x), abs(line - y)) > REACH for x, y in homes):
            continue
        left, top = column * BIG_TILE, line * BIG_TILE
        sign = set(product(range(left + 7, left + 13), range(top + 7, top + 13)))  # El centro, para el cartel de «Se vende».
        cells = set(product(range(left, left + BIG_TILE), range(top, top + BIG_TILE))) - taken - sign
        if cells:
            fields[land] = cells
    return fields


def sow(game):
    """Repone vetas, rocas y árboles como al entrar en el juego original."""
    town = game.town
    count = Counter(row[0] for row in town['items'])
    wanted, trees = [], max(0, LOOSE_TREES - sum(count[item_id] for item_id in TREES))
    for kinds, spent, groups, low, high in GROUPS:
        have = sum(count[item_id] for item_id in kinds | spent)
        while have // ((low + high) // 2) < groups:
            amount = random.randrange(low, high)
            wanted.append((sorted(kinds), amount))
            have += amount
    if not wanted and not trees:
        return
    fields = outskirts(town)
    wanted += [(sorted(TREES), 1)] * trees
    for kinds, amount in wanted:
        if not fields:
            return
        land = random.choice(sorted(fields))
        left, top = (side * BIG_TILE for side in parcel(grid_columns(town), land))
        x, y = left + random.randrange(BIG_TILE), top + random.randrange(BIG_TILE)
        for cell in sorted(fields[land], key=lambda cell: (cell[0] - x) ** 2 + (cell[1] - y) ** 2)[:amount]:
            fields[land].discard(cell)
            town['items'].append([random.choice(kinds), *cell, 0, 0, 0, [], {}])
        if not fields[land]:
            del fields[land]


def herd(game):
    """Los animales sueltos, aparte del mapa: [[animal, x, y], …]. No son del jugador hasta que alguien se les acerca."""
    wild = game.state.get('wild')
    if not isinstance(wild, dict):
        wild = game.state['wild'] = {}
    wild.setdefault('animals', [])
    return wild


def tamed(game, beast):
    """La fila del animal ya en casa; si entretanto se construyó encima, aparece al lado."""
    x, y = beast[1:] if (beast[1], beast[2]) not in occupied(game.town) else free_tile_near(game.town, beast)
    return [beast[0], x, y, 0, game.now, 0, [], {}]


def breed(game):
    """Repone los animales, hasta 20 al día de cada uno, y deja en casa los que hayan quedado en tierra propia."""
    town, wild = game.town, herd(game)
    columns, day = grid_columns(town), game.now // 86400
    if num(wild.get('day'), -1) != day:
        wild.update(day=day, born={})
    loose = []
    for beast in wild['animals']:
        if land_id(columns, beast[1], beast[2]) in town['expansions']:
            town['items'].append(tamed(game, beast))
        else:
            loose.append(beast)
    wild['animals'] = loose
    count = Counter(row[0] for row in town['items']) + Counter(beast[0] for beast in loose)
    limit, fields = num(get_game_config()['globals'].get('ANIMALS_PER_DAY'), 20), None
    for animal, herd_size, level in HERDS:
        born = num(wild['born'].get(str(animal)))
        missing = min(herd_size - count[animal], limit - born) if town['level'] >= level else 0
        if missing <= 0:
            continue
        if fields is None:
            taken = {(beast[1], beast[2]) for beast in loose}
            fields = sorted(cell for cells in outskirts(town).values() for cell in cells - taken)
        spots = random.sample(fields, min(missing, len(fields)))
        loose += [[animal, *cell] for cell in spots]
        wild['born'][str(animal)] = born + len(spots)


def grow(game):
    sow(game)
    breed(game)


def cmd_capture(game, args):
    """Quien se acerca a un animal suelto se lo queda. Solo el navegador sabe por dónde va cada unidad."""
    beast, wild = [integer(args, name) for name in ('id', 'x', 'y')], herd(game)
    if beast not in wild['animals']:
        raise Rejected('not_found', 'Ese animal ya no está ahí. Se ha actualizado el mapa.')
    if not any(is_unit(row[0]) and not is_enemy(row[0]) for row in game.town['items']):
        raise Rejected('not_allowed', 'Necesitas una unidad para atraparlo.')
    wild['animals'].remove(beast)
    game.add(tamed(game, beast))
    game.count('capture')
    game.events.append({'type': 'capture', 'id': beast[0]})
