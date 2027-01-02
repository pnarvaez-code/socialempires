"""Edificios legendarios: cementerio, templo, altares, nidos, colecciones, jinetes y hechizos.

Usa las mismas claves de `privateState` que el cliente Flash, así que lo que un
jugador tuviera a medias sigue ahí. `html5_game` lo importa cuando sus utilidades
ya están definidas y registra sus acciones `cmd_*` junto a las demás.
"""
import math
import os
import random
from collections import Counter
from functools import lru_cache

from bundle import ASSETS_DIR
from get_game_config import get_game_config, get_item_from_id
from html5_game import (
    Rejected, attr, find, integer, is_enemy, is_unit, is_worker, needs, num, population, subcat,
)

GRAVEYARD, HERO_GRAVE, HERO_ALTAR, TEMPLE, ALTAR = 486, 239, 150, 1394, 225
RIDER_ACADEMY, DRAGON_RIDING, SOUL_MIXER, WIZARDRY = 1345, 1346, 1529, 416
HATCHERY, TRAINING_STABLES, TREASURE_MINE = 226, 227, 218
MINING_ACADEMY, FORESTRY_ACADEMY, ODIN = 222, 223, 366
SIEGE, ANIMALS, HORSE = 81, (74, 75, 88, 90), 88
SUMMONED = {630, 631}
SUPREME, HEART = 2003, 1410


def settings():
    return get_game_config()['globals']


# --------------------------------------------------------------- utilidades

def troops(game):
    """Unidades propias que están en el mapa, por tipo."""
    return Counter(row[0] for row in game.town['items'] if is_unit(row[0]) and not is_enemy(row[0]))


def take(game, unit_id):
    """Saca del mapa una unidad de ese tipo, la que lleve más tiempo en la lista, y devuelve lo que costó."""
    row = next((row for row in game.town['items'] if row[0] == unit_id and is_unit(unit_id) and not is_enemy(unit_id)), None)
    if row is None:
        raise Rejected('not_found', 'Ya no tienes esa unidad en el mapa.')
    game.remove(row)
    return game.worth(unit_id)


def building(game, item_id):
    needs(game, item_id)
    return next(row for row in game.town['items'] if row[0] == item_id)


def welcome(game, unit_id, home):
    """Entrega una unidad junto a su edificio si cabe en la población."""
    used, limit = population(game.town)
    if used + attr(unit_id, 'population') > limit:
        raise Rejected('population', 'No hay población libre. Construye más casas.')
    game.spawn(unit_id, home)
    game.events.append({'type': 'unit', 'id': unit_id})


def store(game, name, kind):
    """Lista o diccionario del guardado; los clientes antiguos dejaban a veces el otro tipo."""
    value = game.private.get(name)
    if not isinstance(value, kind):
        value = {str(index): entry for index, entry in enumerate(value)} if kind is dict and isinstance(value, list) else kind()
        game.private[name] = value
    return value


def pay_mana(game, amount):
    mana = num(game.private.get('mana'))
    if mana < amount:
        raise Rejected('not_enough', f'No tienes suficiente maná: necesitas {amount}.')
    game.private['mana'] = mana - amount


def until(game, clock, wait):
    """Segundo en que termina una espera del guardado, o 0 si no hay ninguna en curso."""
    started = num(game.private.get(clock))
    return started + wait if started > 0 and started + wait > game.now else 0


def ready(game, clock, wait):
    if until(game, clock, wait):
        raise Rejected('not_ready', 'Todavía no ha pasado el tiempo de espera.')


def skip(game, clock, wait, cash):
    if not until(game, clock, wait):
        raise Rejected('not_available', 'No hay ninguna espera que saltar.')
    game.pay('c', cash)
    game.private[clock] = 0


# --------------------------------------------------------------- cementerio y héroes

def heroes():
    return [num(unit) for unit in settings()['HEROES']]


def graveyard_capacity(game):
    return max(10, num(game.private.get('graveyardCapacity'), 10))


def fell(game, unit_id):
    """Una unidad muere en batalla. Devuelve si se podrá revivir."""
    base = num(settings()['RESURRECTABLE_UNITS'].get(str(unit_id)))
    if base:
        dead = store(game, 'deadHeroes', dict)
        dead[str(base)] = num(dead.get(str(base))) + 1
        return True
    if is_worker(unit_id) or subcat(unit_id) in ANIMALS or unit_id in SUMMONED:
        return False
    graves = store(game, 'resurrectableUnits', list)
    if len(graves) >= graveyard_capacity(game):
        return False
    graves.append(unit_id)
    return True


def cmd_revive(game, args):
    home, unit_id = building(game, GRAVEYARD), integer(args, 'unit')
    graves = store(game, 'resurrectableUnits', list)
    grave = next((entry for entry in graves if num(entry) == unit_id), None)
    if grave is None or not is_unit(unit_id):
        raise Rejected('not_found', 'Esa unidad no está en el cementerio.')
    potions, cost = num(game.private.get('potion')), max(1, attr(unit_id, 'potion', 1))
    if potions < cost:
        raise Rejected('not_enough', f'No tienes suficientes pociones: necesitas {cost}.')
    welcome(game, unit_id, home)
    graves.remove(grave)
    game.private['potion'] = potions - cost
    game.count('revive')


def cmd_potion_buy(game, args):
    needs(game, GRAVEYARD)
    offer = settings()['GRAVEYARD_POTIONS']
    game.pay('c', num(offer['price']['c']))
    game.private['potion'] = num(game.private.get('potion')) + num(offer['amount'])


def cmd_graveyard_expand(game, args):
    needs(game, GRAVEYARD)
    offer, room = settings()['GRAVEYARD_CAPACITY'], graveyard_capacity(game)
    if room >= num(settings()['GRAVEYARD_MAX_CAPACITY']):
        raise Rejected('not_available', 'El cementerio ya tiene el tamaño máximo.')
    game.pay('c', num(offer['price']['c']))
    game.private['graveyardCapacity'] = room + num(offer['amount'])


def cmd_hero_revive(game, args):
    home, unit_id = building(game, HERO_GRAVE), integer(args, 'unit')
    dead = store(game, 'deadHeroes', dict)
    if num(dead.get(str(unit_id))) < 1 or unit_id not in heroes():
        raise Rejected('not_found', 'Ese héroe no está en la tumba.')
    game.pay('g', attr(unit_id, 'cost_unit_cash') * num(settings()['RESURRECT_COST_MULT']))
    welcome(game, unit_id, home)
    dead[str(unit_id)] = num(dead[str(unit_id)]) - 1
    if not dead[str(unit_id)]:
        del dead[str(unit_id)]


def cmd_hero_buy(game, args):
    home, unit_id = building(game, HERO_ALTAR), integer(args, 'unit')
    if unit_id not in heroes():
        raise Rejected('not_available', 'Este elemento no está a la venta.')
    if game.town['level'] < attr(unit_id, 'min_level'):
        raise Rejected('level', f'Necesitas el nivel {attr(unit_id, "min_level")}.')
    game.pay('c', attr(unit_id, 'cost_unit_cash'))
    welcome(game, unit_id, home)


# --------------------------------------------------------------- altar de sacrificio

def ransom(unit_id):
    """Oro que devuelve el altar: la veintena parte de lo que costó, si costó oro."""
    return attr(unit_id, 'cost') // 20 if get_item_from_id(unit_id)['cost_type'] == 'g' else 0


def cmd_sacrifice(game, args):
    home = building(game, ALTAR)
    unit_id, amount = integer(args, 'unit'), integer(args, 'amount', 1, 50) if 'amount' in args else 1
    if not is_unit(unit_id) or subcat(unit_id) == SIEGE:
        raise Rejected('not_allowed', 'Las máquinas de asedio no se pueden sacrificar.')
    for _ in range(amount):
        take(game, unit_id)
    offered(game, home, unit_id, amount)


def offered(game, home, unit_id, amount=1):
    gold = ransom(unit_id) * amount
    game.gain('g', gold)
    game.count('sacrifice', amount)
    game.events.append({'type': 'sacrifice', 'amount': gold, 'x': home[1], 'y': home[2]})


# --------------------------------------------------------------- templos: dragón supremo, Cuyo, John y Pedro

TEMPLE_WAIT, TEMPLE_SKIP = 48 * 3600, 5
HEART_CASH = 100  # El Corazón de Bahamut es el premio de una colección: no tenía precio.
RICHES = (('g', 100000), ('s', 100000), ('w', 100000), ('f', 100000), ('m', 50), ('c', 50))
# Edificio: a quién invoca y sus ofrendas (recurso o tipo, cantidad o unidad que se entrega).
TEMPLES = {
    TEMPLE: (SUPREME, (*RICHES, ('u', 649), ('u', 684), ('u', 695), ('u', 853), ('u', 875), ('i', HEART))),
    # Cuyo llama a la manada: un guerrero perro, los hombres lobo y los dragones lobo.
    9510: (9500, (*RICHES, ('u', 878), ('u', 735), ('u', 791), ('u', 2345), ('u', 2344), ('u', 2346))),
    # John, a los felinos y a los campeones.
    9511: (9501, (*RICHES, ('u', 629), ('u', 2035), ('u', 2059), ('u', 2125), ('u', 742), ('u', 660))),
    # Pedro, el Ingeniero Imperial: a un ingeniero, sus máquinas y los paladines que equipó.
    9512: (9502, (*RICHES, ('u', 570), ('u', 702), ('u', 796), ('u', 655), ('u', 2020), ('u', 2036))),
}

HEROES = {hero: home for home, (hero, _) in TEMPLES.items()}  # Ni se venden ni salen de la mezcladora de almas.


def temple_of(args):
    home = integer(args, 'temple') if 'temple' in args else TEMPLE
    if home not in TEMPLES:
        raise Rejected('invalid_argument', 'La acción enviada no es válida.')
    return home


def temple_keys(home):
    """El del dragón conserva las claves del cliente Flash; los otros llevan las suyas."""
    return ('templeStep', 'timeStampTemple') if home == TEMPLE else (f'templeStep{home}', f'timeStampTemple{home}')


def cash_offer(kind, what):
    """Lo que cuesta en cash una ofrenda que falta: el mismo cambio que en la tienda, sin recargo ni descuento."""
    if kind == 'c':
        return what
    values = get_game_config()['globals']
    if kind == 'm':
        return math.ceil(what / num(values['MANA_PER_PURCHASE'])) * num(values['COST_MANA_CASH'])
    if kind == 'i':
        return HEART_CASH
    currency, cost = shop_price(what) if kind == 'u' else (kind, what)
    return cost if currency == 'c' else max(1, math.ceil(cost * num(values['EXCHANGE_CASH'], 5) / num(values['EXCHANGE_GOLD'], 2500)))


def shop_price(unit_id):
    from html5_shop import price
    return price(get_item_from_id(unit_id))


def temple_steps(game, home=TEMPLE):
    return sorted({num(step) for step in store(game, temple_keys(home)[0], list) if 0 <= num(step, -1) < len(TEMPLES[home][1])})


def cmd_temple_offer(game, args):
    home = temple_of(args)
    needs(game, home)
    (kept, clock), steps = temple_keys(home), TEMPLES[home][1]
    step, done = integer(args, 'step', 0, len(steps) - 1), temple_steps(game, home)
    if step in done:
        raise Rejected('not_available', 'Esa ofrenda ya está entregada.')
    ready(game, clock, TEMPLE_WAIT)
    kind, what = steps[step]
    if integer(args, 'cash', 0, 1) if 'cash' in args else False:
        game.pay('c', cash_offer(kind, what))
        if kind == 'i' and not game.stored().get(str(what)):
            game.change_stored(what, 1)  # Se consume al invocar, como el de la colección.
    elif kind == 'm':
        pay_mana(game, what)
    elif kind == 'u':
        take(game, what)
    elif kind == 'i':  # El corazón solo se consume al invocar.
        if not game.stored().get(str(what)):
            raise Rejected('not_found', 'Completa la colección «Corazón supremo» para conseguir el Corazón de Bahamut.')
    else:
        game.pay(kind, what)
    game.private[kept] = done + [step]
    game.private[clock] = 0 if len(done) + 1 == len(steps) else game.now


def finish_price(game, home):
    """Pagar de una vez todo lo que falta: las ofrendas y las esperas entre una y otra."""
    done = temple_steps(game, home)
    missing = [entry for index, entry in enumerate(TEMPLES[home][1]) if index not in done]
    waits = len(missing) - (0 if until(game, temple_keys(home)[1], TEMPLE_WAIT) else 1)
    have = game.stored().get(str(HEART))
    return sum(0 if entry == ('i', HEART) and have else cash_offer(*entry) for entry in missing) + max(0, waits) * TEMPLE_SKIP if missing else 0


def cmd_temple_finish(game, args):
    home = temple_of(args)
    needs(game, home)
    cost, (kept, clock), steps = finish_price(game, home), temple_keys(home), TEMPLES[home][1]
    if not cost:
        raise Rejected('not_available', 'Ya están entregadas todas las ofrendas.')
    if integer(args, 'cost') < cost:  # Nunca se cobra más de lo que se confirmó en pantalla.
        raise Rejected('not_available', 'El precio ha cambiado. Vuelve a abrir el templo.')
    game.pay('c', cost)
    if ('i', HEART) in steps and not game.stored().get(str(HEART)):
        game.change_stored(HEART, 1)
    game.private[kept], game.private[clock] = list(range(len(steps))), 0


def cmd_temple_skip(game, args):
    home = temple_of(args)
    needs(game, home)
    skip(game, temple_keys(home)[1], TEMPLE_WAIT, TEMPLE_SKIP)


def cmd_temple_summon(game, args):
    home = temple_of(args)
    place, (unit_id, steps), (kept, clock) = building(game, home), TEMPLES[home], temple_keys(home)
    if len(temple_steps(game, home)) < len(steps):
        raise Rejected('not_ready', 'Faltan ofrendas por entregar.')
    welcome(game, unit_id, place)
    if home == TEMPLE and game.stored().get(str(HEART)):
        game.change_stored(HEART, -1)
    game.private[kept], game.private[clock] = [], 0
    if home == TEMPLE:
        game.count('supreme')


# --------------------------------------------------------------- nidos

NEST_WAIT, NEST_STEPS = 6 * 3600, 10
NESTS = {
    'dragon': {'id': 1233, 'units': (638, 649, 651, 684, 698, 695), 'skip': (3, 15), 'globals': 'ACTIVATE_DRAGON_NEST',
               'keys': ('dragonNestActive', 'dragonNumber', 'stepNumber', 'timeStampTakeCare')},
    'monster': {'id': 1255, 'units': (717, 713, 742, 653), 'skip': (7, 7), 'globals': 'ACTIVATE_MONSTER_NEST',
                'keys': ('monsterNestActive', 'monsterNumber', 'stepMonsterNumber', 'timeStampTakeCareMonster')},
}


def nest_of(game, args):
    nest = NESTS.get(args.get('nest')) if isinstance(args.get('nest'), str) else None
    if nest is None:
        raise Rejected('invalid_argument', 'La acción enviada no es válida.')
    return nest, building(game, nest['id'])


def nest_state(game, nest):
    active, number, step, clock = nest['keys']
    unit = min(max(0, num(game.private.get(number))), len(nest['units']) - 1)
    done = min(max(0, num(game.private.get(step))), NEST_STEPS)
    return {'active': bool(num(game.private.get(active), 1 if active == 'dragonNestActive' else 0)), 'unit': unit, 'step': done,
            'until': until(game, clock, NEST_WAIT), 'skip': nest['skip'][done % 2]}


def awake(game, args):
    nest, home = nest_of(game, args)
    state = nest_state(game, nest)
    if not state['active']:
        raise Rejected('not_available', 'Primero tienes que despertar el nido.')
    return nest, home, state


def cmd_nest_wake(game, args):
    nest, _ = nest_of(game, args)
    if nest_state(game, nest)['active']:
        raise Rejected('not_available', 'El nido ya está despierto.')
    cash = args.get('with') == 'cash'
    game.pay('c' if cash else 'g', num(settings()[nest['globals'] + ('_CASH' if cash else '_GOLD')]))
    active, number, step, clock = nest['keys']
    game.private.update({active: 1, number: 0, step: 0, clock: 0})


def cmd_nest_care(game, args):
    nest, _, state = awake(game, args)
    _, _, step, clock = nest['keys']
    if state['step'] >= NEST_STEPS:
        raise Rejected('not_available', 'Ya ha crecido: recógelo.')
    ready(game, clock, NEST_WAIT)
    game.private[step] = state['step'] + 1
    game.private[clock] = 0 if state['step'] + 1 == NEST_STEPS else game.now


def cmd_nest_skip(game, args):
    nest, _, state = awake(game, args)
    skip(game, nest['keys'][3], NEST_WAIT, state['skip'])


def cmd_nest_hatch(game, args):
    nest, home, state = awake(game, args)
    if state['step'] < NEST_STEPS:
        raise Rejected('not_ready', 'Todavía le faltan cuidados.')
    welcome(game, nest['units'][state['unit']], home)
    active, number, step, clock = nest['keys']
    last = state['unit'] + 1 == len(nest['units'])
    game.private.update({active: 0 if last else 1, number: 0 if last else state['unit'] + 1, step: 0, clock: 0})
    game.count('hatch')


# --------------------------------------------------------------- jinetes de dragón

RIDER_WAIT, RIDER_UNITS = 15 * 3600, {1: 822, 2: 823, 3: 824}


def riders():
    return {num(key): {'unit': RIDER_UNITS[num(key)], 'level': num(value['unlockLevel']), 'steps': num(value['steps']), 'cash': num(value['stepCost'])}
            for key, value in settings()['DRAGON_RIDERS'].items()}


def rider_in_training(game):
    home, rider = building(game, RIDER_ACADEMY), riders().get(num(game.private.get('riderNumber')))
    if rider is None:
        raise Rejected('not_available', 'Elige primero un jinete.')
    return home, rider


def cmd_rider_pick(game, args):
    needs(game, RIDER_ACADEMY)
    number = integer(args, 'rider', 1, 3)
    if num(game.private.get('riderNumber')):
        raise Rejected('busy', 'Ya hay un jinete en formación.')
    if game.town['level'] < riders()[number]['level']:
        raise Rejected('level', f'Necesitas el nivel {riders()[number]["level"]}.')
    game.private.update(riderNumber=number, riderStepNumber=0, riderTimeStamp=0)


def cmd_rider_train(game, args):
    _, rider = rider_in_training(game)
    step = num(game.private.get('riderStepNumber'))
    if step >= rider['steps']:
        raise Rejected('not_available', 'El jinete ya ha terminado: recógelo.')
    ready(game, 'riderTimeStamp', RIDER_WAIT)
    game.private.update(riderStepNumber=step + 1, riderTimeStamp=0 if step + 1 == rider['steps'] else game.now)


def cmd_rider_skip(game, args):
    _, rider = rider_in_training(game)
    skip(game, 'riderTimeStamp', RIDER_WAIT, rider['cash'])


def cmd_rider_finish(game, args):
    home, rider = rider_in_training(game)
    if num(game.private.get('riderStepNumber')) < rider['steps']:
        raise Rejected('not_ready', 'Al jinete le faltan entrenamientos.')
    welcome(game, rider['unit'], home)
    game.private.update(riderNumber=0, riderStepNumber=0, riderTimeStamp=0)


def tamed():
    """{dragón: [jinete que lo monta, unidad resultante]}, solo con unidades del catálogo."""
    result = {}
    for dragon, entry in settings()['DRAGONS'].items():
        rider, unit = RIDER_UNITS.get(num(entry.get('rider'))), num(entry.get('tamedId') or entry.get('tamed_id'))
        if rider and is_unit(dragon) and is_unit(unit):
            result[num(dragon)] = [rider, unit]
    return result


def cmd_tame(game, args):
    home, dragon = building(game, DRAGON_RIDING), integer(args, 'dragon')
    pair = tamed().get(dragon)
    if pair is None:
        raise Rejected('not_available', 'Ese dragón no se deja montar.')
    if not troops(game)[pair[0]]:
        raise Rejected('not_found', 'Te falta el jinete que sabe montar ese dragón.')
    paid = take(game, dragon) + take(game, pair[0])
    welcome(game, pair[1], home)
    game.note(pair[1], dict(paid))


# --------------------------------------------------------------- mezclador de almas

def soul(unit_id):
    return attr(unit_id, 'breeding_order')


@lru_cache(maxsize=1)
def souls():
    """Unidades con dibujo que pueden salir de una mezcla, de menor a mayor poder."""
    return sorted((soul(item['id']), num(item['id'])) for item in get_game_config()['items']
                  if item['type'] == 'u' and not is_enemy(item['id']) and num(item['id']) not in HEROES and num(item.get('breeding_order')) > 0 and num(item.get('life')) > 0
                  and os.path.isfile(os.path.join(ASSETS_DIR, 'html5', 'sprites', item['img_name'] + '.json')))


# Como en 2011: al poner las dos almas ya se sabe qué va a salir y se ve su silueta entre el humo. «Potenciar» la
# cambia por otra más fuerte, tantas veces como se quiera pagar. El resultado lo elige y lo guarda el servidor.
def brewing(game):
    """La mezcla preparada, o None si no hay o si entretanto falta alguna de las dos unidades."""
    mix = game.private.get('soulMixer')
    if not isinstance(mix, dict) or len(mix.get('pair') or []) != 2 or not mix.get('unit'):
        return None
    army = troops(game)
    return mix if all(army[unit] >= count for unit, count in Counter(mix['pair']).items()) else None


def prepared(game):
    mix = brewing(game)
    if mix is None:
        raise Rejected('not_found', 'Elige dos unidades para mezclar.')
    return mix


def mixer(game):
    home = building(game, SOUL_MIXER)
    if game.town['level'] < num(settings()['SOUL_MIXER_MIN_LEVEL']):
        raise Rejected('level', f'Necesitas el nivel {settings()["SOUL_MIXER_MIN_LEVEL"]}.')
    return home


def cmd_mix_souls(game, args):
    """Pone dos almas en la máquina. Cambiarlas pierde las potenciaciones, como avisa el menú."""
    mixer(game)
    pair = [integer(args, 'a'), integer(args, 'b')]
    if any(not is_unit(unit) or is_enemy(unit) or soul(unit) <= 0 or is_worker(unit) for unit in pair):
        raise Rejected('not_allowed', 'Esa unidad no se puede mezclar.')
    army = troops(game)
    if any(army[unit] < count for unit, count in Counter(pair).items()):
        raise Rejected('not_found', 'Ya no tienes esa unidad.')
    order = souls()
    top, low, high = order[-1][0], min(map(soul, pair)), max(map(soul, pair))
    power = max(10, math.ceil(low * 0.3 + high * 0.7)) + random.randint(0, 11)
    power += power == high
    if power > 400:
        power = random.randint(400, top)
    options = [unit for _, unit in order if unit not in pair]
    result = next((unit for strength, unit in order if strength >= power and unit not in pair), options[-1])
    game.private['soulMixer'] = {'pair': pair, 'unit': result, 'level': 0, 'seen': [*pair, result]}


def cmd_mix_boost(game, args):
    """Cambia el resultado por otro más fuerte que no haya salido antes; si ya no queda ninguno, no se cobra."""
    mixer(game)
    mix = prepared(game)
    boosts = settings()['SOUL_MIXER_POWERUPS_LEVELS']
    boost = boosts[min(num(mix.get('level')), len(boosts) - 1)]
    order = souls()
    now = soul(mix['unit'])
    better = [unit for strength, unit in order if strength > now and unit not in mix['seen']]
    if not better:
        raise Rejected('full', 'Ya es la unidad más poderosa que puede salir.')
    game.pay('c', num(boost['cash_cost']))
    # Por debajo de 400 cada nivel salta un número fijo de puestos; por encima decide la suerte.
    result = random.choice(better) if now >= 400 else better[min(num(boost['order_increment']), len(better) - 1)]
    mix.update(unit=result, level=num(mix.get('level')) + 1, seen=[*mix['seen'], result])


def cmd_mix(game, args):
    home = mixer(game)
    mix = prepared(game)
    # La pantalla manda lo que está enseñando: si otra pestaña lo cambió, no se gastan las unidades.
    if 'unit' in args and integer(args, 'unit') != mix['unit']:
        raise Rejected('not_available', 'La mezcla ha cambiado. Mírala otra vez antes de mezclar.')
    paid = sum((take(game, unit) for unit in mix['pair']), Counter())
    welcome(game, mix['unit'], home)
    game.note(mix['unit'], dict(paid))
    del game.private['soulMixer']
    game.count('mix')
    return {'unit': mix['unit']}


# --------------------------------------------------------------- colecciones

MOB, BOSS, ASSAULT, HARVEST, CHEST, HARDCORE = range(6)
EPIC, RARE, UNCOMMON = range(3)
_RES = ((HARVEST, UNCOMMON),) * 5
# Nombre, premio, cash por completarla (None: solo jugando), piezas (es, en) y (origen, rareza) de cada una.
COLLECTIONS = (
    ('Misterios de la arena', 'Mysteries of the Sand', 176, 5, _RES, (
        ('Jeroglífico egipcio', 'Egyptian Hieroglyph'), ('Máscara del faraón', "The Pharaoh's Mask"), ('Cerámica antigua', 'Old Ceramics'),
        ('Papiro escrito', 'Written Papyrus'), ('Estatuilla de Horus', 'Horus Statuette'))),
    ('El viejo baúl', 'Ye Olde Chest', 177, 5, _RES, (
        ('Superficie de madera', 'Wooden Surface'), ('Tabla curva', 'Curved Plank'), ('Cerradura de oro', 'Golden Lock'),
        ('Mapa del tesoro', 'Treasure Map'), ('Clavos largos', 'Large Nails'))),
    ('El poder de las flores', 'Flower Power', 178, 5, _RES, (
        ('Rosa roja', 'Red Rose'), ('Girasol', 'Sunflower'), ('Lirio blanco', 'White Lily'),
        ('Geranio azul', 'Blue Geranium'), ('Fertilizante', 'Soil Fertilizer'))),
    ('Un toque renacentista', 'A Renaissance Touch', 179, 5, _RES, (
        ('Remache de oro', 'Golden Rivet'), ('Estatua de oro', 'Golden Statue'), ('Columna sólida', 'Solid Column'),
        ('Ladrillo decorado', 'Intricate Brick'), ('Agua pura', 'Pure Water'))),
    ('Un descubrimiento antiguo', 'An Ancient Discovery', 180, 5, _RES, (
        ('Piel marrón', 'Brown Pelt'), ('Colmillo de marfil', 'Ivory Tusk'), ('Bloque de hielo', 'Ice Block'),
        ('Cacahuete antiguo', 'Ancient Peanut'), ('Huella fósil', 'Fossil Footprint'))),
    ('La amenaza cazadora', 'The Hunting Threat', 551, 5, ((MOB, RARE),) * 4 + ((BOSS, RARE),), (
        ('Pulseras de cuero', 'Leather Bracers'), ('Colmillo grande', 'Large Fang'), ('Arnés de cuero', 'Leather Harness'),
        ('Casco cornudo', 'Horned Helmet'), ('Hacha afilada', 'Sharp Axe'))),
    ('Un descubrimiento ártico', 'An Arctic Discovery', 546, 5, ((ASSAULT, RARE),) * 4 + ((BOSS, RARE),), (
        ('Agua fría', 'Cold Water'), ('Pescado maloliente', 'Smelly Fish'), ('Iglú sólido', 'Solid Igloo'),
        ('Bola de nieve', 'Snowball'), ('Huevo entero', 'Unhatched Egg'))),
    ('Viaje nevado', 'Snow Journeys', 544, 5, ((ASSAULT, RARE),) * 4 + ((BOSS, RARE),), (
        ('Piel azul', 'Blue Pelt'), ('Colmillo afilado', 'Sharp Tusk'), ('Piel blanca', 'White Fur'),
        ('Cuerno partido', 'Chipped Horn'), ('Garra gigante', 'Giant Claw'))),
    ('La aparición diabólica', 'The Diabolic Appearance', 552, 5, ((MOB, EPIC),) * 4 + ((BOSS, EPIC),), (
        ('Botas de oro', 'Golden Boots'), ('Cinturón de calavera', 'Skull Belt'), ('Pendiente de oro', 'Golden Earring'),
        ('Coleta negra', 'Black Ponytail'), ('Cimitarra', 'Scimitar'))),
    ('Fragancia mágica', 'Scent of Magic', 553, 15, ((ASSAULT, EPIC),) * 2 + ((MOB, EPIC),) * 2 + ((BOSS, EPIC),), (
        ('Gorro de tela', 'Cloth Hat'), ('Túnica de tela', 'Cloth Tunic'), ('Bastón de madera', 'Wooden Rod'),
        ('Barba blanca', 'White Beard'), ('Libro de hechizos', 'Magic Spellbook'))),
    ('Trampa mortal', 'A Mortal Trap', 206, 5, _RES, (
        ('Barro sucio', 'Filthy Mud'), ('Roca sucia', 'Dirty Rock'), ('Sapo marrón', 'Brown Toad'),
        ('Piraña caníbal', 'Cannibal Piranha'), ('Cocodrilo feroz', 'Ferocious Crocodile'))),
    ('El círculo de la vida', 'The Circle of Life', 207, 5, _RES, (
        ('Estatua delicada', 'Delicate Statue'), ('Raíces fuertes', 'Strong Roots'), ('Rama pequeña', 'Small Branch'),
        ('Hojas rosas', 'Pink Leaves'), ('Semillas de vida', 'Life Seeds'))),
    ('Sentencia de muerte', 'Sentence of Death', 208, 5, _RES, (
        ('Cepo de madera', 'Wooden Shackles'), ('Planchas fuertes', 'Strong Planks'), ('Cesto de mimbre', 'Wicker Basket'),
        ('Cuerda fuerte', 'Strong Rope'), ('Hoja de guillotina', 'Guillotine Blade'))),
    ('Atrapado en la oscuridad', 'Trapped in Darkness', 209, 5, _RES, (
        ('Cerradura de hierro', 'Iron Lock'), ('Barra de hierro', 'Iron Bar'), ('Cadenas de hierro', 'Iron Chains'),
        ('Grilletes de hierro', 'Iron Shackles'), ('Traje de preso', 'Prisoner Suit'))),
    ('Tributo al héroe', 'Hero Tribute', 124, 5, ((HARVEST, UNCOMMON), (MOB, UNCOMMON), (ASSAULT, UNCOMMON), (CHEST, RARE), (BOSS, RARE)), (
        ('Pedestal de piedra', 'Stone Pedestal'), ('Piernas de piedra', 'Stone Legs'), ('Pecho de piedra', 'Stone Chest'),
        ('Cabeza de piedra', 'Stone Head'), ('Espada de piedra', 'Stone Sword'))),
    ('El mejor amigo del troll', "Troll's Best Friend", 561, 5, ((HARVEST, RARE), (MOB, RARE), (ASSAULT, RARE), (CHEST, RARE), (BOSS, RARE)), (
        ('Colgante rojo', 'Red Necklace'), ('Hueso rico', 'Tasty Bone'), ('Pelo marrón', 'Brown Fur'),
        ('Globo rojo', 'Red Balloon'), ('Gorro de piloto', 'Pilot Bonnet'))),
    ('Bola de pelo', 'Little Ball of Fur', 562, 5, ((HARVEST, RARE), (MOB, RARE), (ASSAULT, RARE), (CHEST, RARE), (BOSS, RARE)), (
        ('Colgante mono', 'Cute Necklace'), ('Lata de atún', 'Tuna Can'), ('Pelo azul', 'Blue Fur'),
        ('Cascabel pequeño', 'Small Sleigh Bell'), ('Bola de lana', 'Wool Ball'))),
    ('En los huesos', 'Bare Bones', 563, 5, ((HARVEST, RARE), (MOB, RARE), (ASSAULT, RARE), (CHEST, RARE), (BOSS, RARE)), (
        ('Hueso con carne', 'Fleshy Bone'), ('Espada oxidada', 'Rusty Sword'), ('Yelmo podrido', 'Rotten Skullcap'),
        ('Escudo dañado', 'Shriveled Shield'), ('Calavera malvada', 'Evil Skull'))),
    ('Un aliado monstruoso', 'A Monstrous Ally', 564, 5, ((HARVEST, EPIC), (MOB, EPIC), (ASSAULT, EPIC), (CHEST, EPIC), (BOSS, EPIC)), (
        ('Hombrera de cuero', 'Leather Shoulder Pad'), ('Yelmo espeluznante', 'Eerie Helmet'), ('Brazaletes reforzados', 'Reinforced Bracers'),
        ('Mandíbulas de hueso', 'Bone Jaws'), ('Martillo de púas', 'Spiked Hammer'))),
    ('El sonido del bosque', 'Sound of the Forest', 565, 20, ((HARVEST, EPIC), (MOB, EPIC), (ASSAULT, EPIC), (CHEST, EPIC), (BOSS, EPIC)), (
        ('Arco largo', 'Long Bow'), ('Diadema de oro', 'Golden Diadem'), ('Flecha afilada', 'Sharp Arrow'),
        ('Carcaj de cuero', 'Leather Quiver'), ('Ocarina de madera', 'Wooden Ocarina'))),
    ('Bahamut dorado', 'Golden Bahamut', 875, 400, ((HARDCORE, RARE),) * 5, (
        ('Gema dorada', 'Golden Gem'), ('Escamas doradas', 'Golden Scales'), ('Uña de dragón', 'Dragon Nail'),
        ('Plumas doradas', 'Golden Feathers'), ('Cuernos dorados', 'Golden Horns'))),
    ('Bahamut rojo', 'Red Bahamut', 853, 400, ((HARDCORE, RARE),) * 5, (
        ('Gema roja', 'Red Gem'), ('Escamas rojas', 'Red Scales'), ('Fuego de dragón', 'Dragon Fire'),
        ('Púas rojas', 'Red Spikes'), ('Cuernos rojos', 'Red Horns'))),
    ('Corazón supremo', 'Supreme Heart', HEART, None, ((HARDCORE, EPIC),) * 5, (
        ('Gema negra', 'Black Gem'), ('Escamas negras', 'Black Scales'), ('Sangre suprema', 'Supreme Blood'),
        ('Perla roja', 'Red Pearl'), ('Púas negras', 'Black Spikes'))),
)


def pieces(game, number):
    """[completada alguna vez, cantidad de cada pieza]: la lista de seis que leía Flash."""
    saved = store(game, 'collections', dict).get(str(number))
    saved = [num(value) for value in saved[:6]] if isinstance(saved, list) else []
    return saved + [0] * (6 - len(saved))


def grant(game, number, piece):
    kept = pieces(game, number)
    kept[piece] += 1
    game.private['collections'][str(number)] = kept
    game.events.append({'type': 'piece', 'collection': number, 'piece': piece})


def search(game, source, sure=False):
    """Busca una pieza con las probabilidades originales: épica 0,5 %, rara 2 % y poco común 1,5 %."""
    luck = random.random() * (2.5 if sure else 100)
    rarity = EPIC if luck < 0.5 else RARE if luck < 2.5 else UNCOMMON if luck < 4 else None
    if rarity is None:
        return
    found = [(number, index + 1, rare) for number, entry in enumerate(COLLECTIONS, 1)
             for index, (origin, rare) in enumerate(entry[4]) if origin == source]
    options = [entry[:2] for entry in found if entry[2] == rarity] or ([entry[:2] for entry in found] if sure else [])
    if source == HARDCORE:  # Son las que pide el templo: no se repiten mientras falte alguna.
        options = [entry for entry in options if not pieces(game, entry[0])[entry[1]]] or options
    if options:
        grant(game, *random.choice(options))


def cmd_collection_claim(game, args):
    number = integer(args, 'collection', 1, len(COLLECTIONS))
    _, _, reward, cash, _, _ = COLLECTIONS[number - 1]
    kept = pieces(game, number)
    if reward in (875, 853, HEART) and game.stored().get(str(reward)):
        raise Rejected('not_available', 'Ya tienes ese premio en el almacén. Úsalo antes de conseguir otro.')
    missing = kept[1:].count(0)
    if missing:
        if args.get('with') != 'cash':
            raise Rejected('not_ready', 'Todavía te faltan piezas de esta colección.')
        if cash is None:
            raise Rejected('not_available', 'Esta colección solo se completa ganando batallas.')
        game.pay('c', collection_price(number, kept))
    game.private['collections'][str(number)] = [1] + [max(0, amount - 1) for amount in kept[1:]]
    done = store(game, 'collectionsCompleted', list)
    if number not in done:
        done.append(number)
    game.change_stored(reward, 1)
    game.count('collection')
    game.events.append({'type': 'reward', 'id': reward})


def collection_price(number, kept):
    cash = COLLECTIONS[number - 1][3]
    if cash is None or number in (10, 20):  # Precio fijo en el original.
        return cash
    return max(1, cash - sum(1 for amount in kept[1:] if amount))


# --------------------------------------------------------------- maná y hechizos

UNUSED_SPELLS = {13}  # «Límite instantáneo» llenaba una barra que este cliente no tiene.


def spells():
    return {num(spell['id']): spell for spell in get_game_config()['magics'] if num(spell['id']) not in UNUSED_SPELLS}


def spell_uses(game, spell_id):
    """Usos de un hechizo aprendido, o None si no se conoce."""
    uses = store(game, 'magics', dict).get(str(spell_id))
    return None if uses is None else num(uses)


def cmd_mana_buy(game, args):
    if not any(row[0] in TEMPLES or row[0] == WIZARDRY for row in game.town['items']):
        raise Rejected('not_available', 'Necesitas la academia de hechicería o el templo para guardar maná.')
    values, cash = settings(), args.get('with') == 'cash'
    game.pay('c' if cash else 'g', num(values['COST_MANA_CASH' if cash else 'COST_MANA_GOLD']))
    game.private['mana'] = num(game.private.get('mana')) + num(values['MANA_PER_PURCHASE'])


def cmd_spell_learn(game, args):
    needs(game, WIZARDRY)
    spell = spells().get(integer(args, 'spell'))
    if spell is None:
        raise Rejected('not_available', 'Ese hechizo no existe.')
    if spell_uses(game, spell['id']) is not None:
        raise Rejected('not_available', 'Ya conoces ese hechizo.')
    # El cash permite aprenderlo antes de tener el nivel, como en el original.
    if args.get('with') == 'cash':
        game.pay('c', num(spell['cash']))
    else:
        if game.town['level'] < num(spell['level']):
            raise Rejected('level', f'Necesitas el nivel {spell["level"]}.')
        game.pay('g', num(spell['gold']))
    game.private['magics'][str(num(spell['id']))] = 0


def cmd_cast(game, args):
    """Lanza un hechizo durante una batalla: gasta el maná en el acto."""
    if not game.state.get('battle'):
        raise Rejected('not_available', 'Los hechizos solo se lanzan en batalla.')
    spell = spells().get(integer(args, 'spell'))
    uses = spell_uses(game, spell['id']) if spell else None
    if uses is None:
        raise Rejected('not_available', 'Todavía no conoces ese hechizo.')
    pay_mana(game, num(spell['mana']))
    game.private['magics'][str(num(spell['id']))] = uses + 1


def level_up(game):
    """Desde el nivel 36 cada subida regala maná."""
    if game.town['level'] >= num(settings()['START_LEVEL_MANA_REWARD']):
        game.private['mana'] = num(game.private.get('mana')) + num(settings()['MANA_REWARD_PER_LEVEL'])


# --------------------------------------------------------------- edificios donde entran unidades

MOUNTED = {516: 572, 517: 515, 518: 573, 540: 574, 509: 512, 510: 513, 511: 514, 539: 541}


def enter(game, unit, home):
    """Entradas especiales. Devuelve True si ya se han resuelto aquí."""
    if home[0] == ALTAR:
        if subcat(unit[0]) == SIEGE:
            raise Rejected('not_allowed', 'Las máquinas de asedio no se pueden sacrificar.')
        game.remove(unit)
        game.worth(unit[0])
        offered(game, home, unit[0])
        return True
    if home[0] in (DRAGON_RIDING, SOUL_MIXER):
        raise Rejected('not_allowed', 'Usa el botón grande de ese edificio.')
    if home[0] == HATCHERY:
        if subcat(unit[0]) not in ANIMALS or any(other != unit[0] for other in home[6]):
            raise Rejected('not_allowed', 'El criadero necesita dos animales iguales.')
        return False
    if home[0] == TRAINING_STABLES:
        if subcat(unit[0]) == HORSE:
            return False
        horse = next((other for other in home[6] if subcat(other) == HORSE), None)
        if unit[0] not in MOUNTED:
            raise Rejected('not_allowed', 'Aquí solo entran caballos, soldados y arqueros.')
        if horse is None:
            raise Rejected('not_allowed', 'Mete primero un caballo y después un soldado o arquero.')
        home[6].remove(horse)
        game.remove(unit)
        game.touch(home)
        game.spawn(MOUNTED[unit[0]], home)
        game.note(MOUNTED[unit[0]], dict(game.worth(unit[0]) + game.worth(horse)))
        game.count('tame')
        game.events.append({'type': 'unit', 'id': MOUNTED[unit[0]]})
        return True
    return None


def gather(game, home):
    """Cosechas que no son un recurso: una cría o una pieza de colección."""
    if home[0] == HATCHERY:
        if len(home[6]) < 2:
            raise Rejected('no_workers', 'El criadero necesita dos animales iguales.')
        return lambda: welcome(game, home[6][0], home)
    if home[0] == TREASURE_MINE:
        return lambda: search(game, CHEST, sure=True)
    return None


def owns(game, item_id):
    return any(row[0] == item_id for row in game.town['items'])


def harvest_factor(game, trees):
    """Las academias minera y forestal hacen que los aldeanos trabajen mucho más rápido."""
    return 4 if owns(game, FORESTRY_ACADEMY if trees else MINING_ACADEMY) else 1


# --------------------------------------------------------------- para el navegador

def payload(game):
    graves = Counter(num(unit) for unit in store(game, 'resurrectableUnits', list) if is_unit(unit))
    dead = {num(unit): num(amount) for unit, amount in store(game, 'deadHeroes', dict).items() if num(amount) > 0 and is_unit(unit)}
    collections = [pieces(game, number) for number in range(1, len(COLLECTIONS) + 1)]
    mix = brewing(game)
    return {
        'mix': mix and {'pair': mix['pair'], 'unit': mix['unit'], 'level': num(mix.get('level'))},
        'graves': sorted(graves.items()), 'graveyard': graveyard_capacity(game), 'potions': num(game.private.get('potion')),
        'deadHeroes': sorted(dead.items()), 'mana': num(game.private.get('mana')),
        'magics': {key: num(value) for key, value in store(game, 'magics', dict).items() if value is not None and num(key) in spells()},
        'temple': temple_state(game, TEMPLE),
        'temples': {home: temple_state(game, home) for home in TEMPLES},
        'templeFinish': {home: finish_price(game, home) for home in TEMPLES},
        'nests': {name: nest_state(game, nest) for name, nest in NESTS.items()},
        'rider': {'number': num(game.private.get('riderNumber')), 'step': num(game.private.get('riderStepNumber')),
                  'until': until(game, 'riderTimeStamp', RIDER_WAIT)},
        'collections': collections, 'prices': [collection_price(number, kept) for number, kept in enumerate(collections, 1)],
    }


def temple_state(game, home):
    return {'done': temple_steps(game, home), 'until': until(game, temple_keys(home)[1], TEMPLE_WAIT)}


def client_config(config, language):
    values, english = settings(), language == 'en'
    known = {num(spell['id']): spell for spell in config['magics']}
    return {
        'potion': num(values['GRAVEYARD_POTIONS']['price']['c']), 'graves': num(values['GRAVEYARD_CAPACITY']['price']['c']),
        'gravesStep': num(values['GRAVEYARD_CAPACITY']['amount']), 'gravesMax': num(values['GRAVEYARD_MAX_CAPACITY']),
        'heroes': heroes(), 'heroGold': num(values['RESURRECT_COST_MULT']), 'temple': TEMPLES[TEMPLE][1],
        'temples': {home: {'unit': unit, 'steps': steps, 'cash': [cash_offer(*entry) for entry in steps]} for home, (unit, steps) in TEMPLES.items()}, 'templeSkip': TEMPLE_SKIP,
        'nests': {name: {'units': nest['units'], 'gold': num(values[nest['globals'] + '_GOLD']), 'cash': num(values[nest['globals'] + '_CASH'])}
                  for name, nest in NESTS.items()}, 'nestSteps': NEST_STEPS,
        'riders': [dict(rider, number=number) for number, rider in sorted(riders().items())], 'tamed': tamed(),
        'mixer': {'level': num(values['SOUL_MIXER_MIN_LEVEL']), 'boosts': [num(level['cash_cost']) for level in values['SOUL_MIXER_POWERUPS_LEVELS']]},
        'mana': [num(values['MANA_PER_PURCHASE']), num(values['COST_MANA_CASH']), num(values['COST_MANA_GOLD'])],
        'collections': [{'name': entry[1 if english else 0], 'reward': entry[2], 'sources': [origin for origin, _ in entry[4]],
                         'pieces': [piece[1 if english else 0] for piece in entry[5]]} for entry in COLLECTIONS],
        'spells': [{'id': key, 'img': spell['img_name'], 'name': known[key]['name'] if english else SPELL_NAMES[key][0],
                    'text': known[key]['description'] if english else SPELL_NAMES[key][1], 'mana': num(spell['mana']), 'level': num(spell['level']),
                    'gold': num(spell['gold']), 'cash': num(spell['cash']), 'area': [num(part) for part in spell['area'].strip('[]').split(',')]}
                   for key, spell in sorted(spells().items(), key=lambda entry: num(entry[1]['level']))],
    }


SPELL_NAMES = {
    2: ('Caos de fuego', 'Una tormenta de fuego cae sobre el campo. Más eficaz contra unidades.'),
    3: ('Granizo definitivo', 'Cientos de rocas caen del cielo. Más eficaz contra edificios.'),
    4: ('Congelación mortal', 'Congela a los enemigos: no pueden moverse ni atacar durante un rato.'),
    5: ('Lluvia sagrada', 'Una lluvia curativa devuelve vida a tus unidades heridas.'),
    6: ('Ira del gólem', 'Invoca un poderoso gólem de piedra que lucha a tu lado.'),
    7: ('Abismo infernal', 'La tierra se abre y se traga unidades y edificios pequeños.'),
    8: ('Marea venenosa', 'Envenena a los enemigos, que pierden vida poco a poco.'),
    9: ('Escudo de éter', 'Un escudo absorbe parte del daño que reciben tus unidades.'),
    10: ('Rastro del yeti', 'Invoca un abominable yeti que destroza a los enemigos.'),
    11: ('Era de colosos', 'Tus unidades crecen y hacen más daño durante un rato.'),
    12: ('Invocar dragón', 'Invoca un poderoso dragón que te ayuda en la batalla.'),
    14: ('Doble velocidad', 'Duplica la velocidad de tus unidades.'),
    15: ('Doble alcance', 'Duplica el alcance de ataque de tus unidades.'),
    16: ('Agujero negro', 'Se traga a los enemigos y edificios que tenga cerca durante un rato.'),
}
COMMANDS = {name[4:]: function for name, function in list(globals().items()) if name.startswith('cmd_')}
