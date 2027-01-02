"""Qué se vende en la tienda y los paquetes de oferta del juego original."""
import os
import random
from functools import lru_cache

from bundle import ASSETS_DIR
from get_game_config import get_game_config, get_item_from_id
from html5_game import ENEMY_PATROL_IDS, MACHINES, REGEN_GOLD, REGEN_STONE, GOLDS, STONES, TOWN_HALLS, TREES, Rejected, integer, num

SPRITES = os.path.join(ASSETS_DIR, 'html5', 'sprites')
# Aldea, defensa, ejército, adornos, maravillas y edición limitada (las civilizaciones).
SOLD = {1, 2, 3, 4, 5, 12}
TROLL_STORE = '2'
REWARDS = {43}  # Premios de las colecciones.
SAME_LOOK = {657}  # Jefe con otro archivo, pero idéntico al dragón furioso.
# Sin uso en el juego: edificio de aliados antiguo, cúpula descartada y dos carteles de ofertas que ya no existen.
RETIRED = {361, 1357, 3049, 3050}
TEMPLE_ONLY = {2003, 9500, 9501, 9502}  # El dragón supremo, Cuyo, John y Pedro solo acuden a su templo; la tienda los enseña bloqueados (HEROES en html5_legends.py).
SINGLE, LUCKY, SUPER = 0, 1, 2
# Unidades que salen de cada caja y precio de cada tamaño, como en PromotionPacks.as.
BOXES = ((1, 60), (2, 100), (4, 200))
CHEAP_BOXES = {19: (30, 60, 100)}
RESOURCES = (('gold', 'g'), ('stone', 's'), ('food', 'f'), ('wood', 'w'))
NAMES = {1: ('Pack de inicio', 'Starter pack'), 2: ('Pack de torres', 'Tower pack'), 3: ('Pack de héroes', 'Heroes pack'),
         4: ('Pack de civilizaciones', 'Civilizations pack'), 5: ('Ejército poderoso', 'Powerful army'), 6: ('Ejército real', 'Royal army'),
         7: ('Pack prémium', 'Premium pack'), 8: ('Pack de invocaciones', 'Summoning pack'), 9: ('Caja misteriosa 1', 'Mystery box 1'),
         10: ('Caja misteriosa 2', 'Mystery box 2'), 11: ('Caja misteriosa 3', 'Mystery box 3'), 13: ('Pack de dragoncitos', 'Draggy pack'),
         21: ('Pack de hechiceros', 'Wizards pack'), 33: ('Súper defensa', 'Super defense')}
REPEATED = {14, 20}  # Los mismos premios que los paquetes 13 y 21, pero más caros.


@lru_cache(maxsize=1)
def _drawn():
    return {name[:-5] for name in os.listdir(SPRITES) if name.endswith('.json')} if os.path.isdir(SPRITES) else set()


@lru_cache(maxsize=1)
def trained():
    """Unidades que se entrenan en algún edificio: su precio sí era de verdad."""
    return {num(item.get('trains')) for item in get_game_config()['items']}


def price(item):
    """(moneda, importe). Las unidades que el original no vendía ni entrenaba traen un precio de relleno
    (un perforaarenas de 10 000 de vida por 100 de oro) o ninguno: cuestan, como poco, lo que vale su fuerza."""
    cost = num(item.get('cost'))
    if item['type'] != 'u' or (cost > 0 and (item['cost_type'] != 'g' or str(item.get('in_store')) != '0' or num(item['id']) in trained())):
        return item['cost_type'], cost
    strength = (num(item.get('life')) * max(1, num(item.get('attack')))) ** 0.5
    return 'g', max(cost, 100, round(strength * 12 / 50) * 50)


def is_troll(item):
    return str(item.get('in_store')) == TROLL_STORE


@lru_cache(maxsize=1)
def copies():
    """Unidades repetidas: las misiones usaban copias del mismo personaje. En la tienda va una por dibujo,
    la que ya vendía el juego original o, si no, la primera del catálogo."""
    groups = {}
    for item in get_game_config()['items']:
        if item['type'] == 'u' and num(item['id']) not in ENEMY_PATROL_IDS:
            groups.setdefault(item['img_name'], []).append(item)
    order = {'1': 0, TROLL_STORE: 1}
    return SAME_LOOK | {num(item['id']) for group in groups.values()
                        for item in sorted(group, key=lambda item: (order.get(str(item.get('in_store')), 2), num(item['id'])))[1:]}


def for_sale(item):
    if item is None:
        return False
    number, picture = num(item['id']), item['img_name']
    if number in MACHINES:
        return True
    if number in ENEMY_PATROL_IDS or price(item)[1] <= 0 or picture not in _drawn():
        return False
    if item['type'] == 'u':
        return number not in copies() | TEMPLE_ONLY
    if str(item.get('in_store')) == '1' or is_troll(item):
        return number not in TOWN_HALLS
    return (num(item['category_id']) in SOLD and num(item['subcategory_id']) not in REWARDS
            and 'chained' not in picture and 'trol' not in picture.lower() and not item['name'].startswith(('Troll', '_'))
            and number not in TOWN_HALLS | TREES | STONES | GOLDS | RETIRED | {REGEN_GOLD, REGEN_STONE})


@lru_cache(maxsize=1)
def packs():
    """Paquetes por id, sin los repetidos. En los de sorteo, `items` son los premios posibles."""
    found, seen = {}, set()
    for pack in get_game_config()['offer_packs']:
        number, kind = num(pack['id']), num(pack['pack_type'])
        if number in REPEATED or kind not in (SINGLE, LUCKY, SUPER) or not pack.get('items'):
            continue
        groups = [list(map(num, group)) for group in pack['items']] if kind == SUPER else pack['items']
        groups = [[num(entry) for entry in tier if get_item_from_id(num(entry))] for tier in groups] if kind == SUPER else groups
        mark = (kind, str(groups))
        if mark in seen or (kind == SUPER and not all(groups)):
            continue
        seen.add(mark)
        prices = CHEAP_BOXES.get(number, tuple(cost for _, cost in BOXES)) if kind == SUPER else (num(pack['cost_cash']),)
        found[number] = {'id': number, 'kind': kind, 'items': groups, 'prices': list(prices), 'xp': num(pack.get('xp')),
                         'extras': [[letter, num(pack.get(name))] for name, letter in RESOURCES if num(pack.get(name)) > 0], 'mana': num(pack.get('mana'))}
    return found


def client_config(language='es'):
    result = []
    for pack in packs().values():
        name = NAMES.get(pack['id'])
        result.append({**pack, 'name': name[language == 'en'] if name else None})
    return result


def draw(pack, size, rng=random):
    """Unidades que tocan. La caja grande asegura una de las raras; las demás salen de los tres grupos."""
    items = pack['items']
    if pack['kind'] == SINGLE:
        return [num(entry) for entry in items]
    if pack['kind'] == LUCKY:
        luck = rng.random() * 100
        return [num(next((entry[0] for entry in items if luck < num(entry[1])), items[-1][0]))]
    rare, good, common = items
    usual = good + common
    if size == 0:
        return [rng.choice(usual)]
    if size == 1:
        return [rng.choice(rare + usual), rng.choice(usual)]
    return [rng.choice(rare)] + [rng.choice(usual) for _ in range(3)]


def cmd_pack_buy(game, args):
    pack = packs().get(integer(args, 'pack'))
    if pack is None:
        raise Rejected('not_available', 'Este paquete ya no está a la venta.')
    size = integer(args, 'size', 0, len(pack['prices']) - 1) if 'size' in args else 0
    game.pay('c', pack['prices'][size])
    won = draw(pack, size)
    for item_id in won:
        game.change_stored(item_id, 1)
    # Un paquete más barato que sus piezas no puede dar cash al venderlas: se anota lo que costó cada una.
    worth = sum(cash_value(item_id) for item_id in won)
    if worth > pack['prices'][size]:
        for item_id in won:
            if cash_value(item_id):
                game.note(item_id, cash_value(item_id) * pack['prices'][size] // worth)
    for kind, amount in pack['extras']:
        game.gain(kind, amount)
    if pack['mana']:
        game.private['mana'] = num(game.private.get('mana')) + pack['mana']
    game.gain_xp(game.fresh('c', pack['prices'][size], pack['xp']))
    return {'items': won}


def cash_value(item_id):
    kind, cost = price(get_item_from_id(item_id))
    return cost if kind == 'c' else 0


def cmd_sell_stored(game, args):
    """Vende algo del almacén: devuelve lo que costó o, con `free`, nada. Los regalos sin precio van por 0."""
    item_id = integer(args, 'id')
    amount = integer(args, 'amount', 1, 100000) if 'amount' in args else 1
    if game.stored().get(str(item_id), 0) < amount:
        raise Rejected('not_found', 'No tienes tantos en el almacén.')
    free = bool(integer(args, 'free', 0, 1)) if 'free' in args else False
    back = game.worth(item_id, amount)
    for _ in range(amount):
        game.change_stored(item_id, -1)
    if free:
        back.clear()
    for kind, refund in back.items():
        game.refund(kind, refund)
    kind = next(iter(back), price(get_item_from_id(item_id))[0])
    return {'kind': kind, 'refund': back[kind], 'back': dict(back)}


COMMANDS = {'pack_buy': cmd_pack_buy, 'sell_stored': cmd_sell_stored}
