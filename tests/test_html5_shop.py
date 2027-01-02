"""Tienda completa: personajes sueltos, torres, precios y paquetes de oferta."""
import json
import os
import random
from collections import Counter

import pytest

import html5_api as api
import html5_game as rules
import html5_shop as shop
from get_game_config import get_game_config, get_item_from_id
from html5_names import item_name
from test_html5 import client, player, rich, rows  # noqa: F401  (accesorios de pytest)
from test_html5_legends import REFUSED, ok, prepare

ITEMS = get_game_config()['items']
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOWERS = (199, 214, 243, 270, 376, 384, 395, 413, 426, 447, 474, 1219, 1238, 1251, 1258, 1318, 1426, 1443, 1501)


def cash(player, amount):
    player.edit(lambda save, town: save['playerInfo'].update(cash=amount))


def test_every_drawn_character_is_for_sale_once_except_enemies():
    """Las misiones usaban copias del mismo personaje: en la tienda salían varios «Esqueleto» idénticos."""
    units = [item for item in ITEMS if item['type'] == 'u' and item['img_name'] in shop._drawn() and int(item['id']) not in rules.ENEMY_PATROL_IDS]
    sold = [item for item in units if shop.for_sale(item)]
    pictures = [item['img_name'] for item in sold]
    assert len(pictures) == len(set(pictures)) >= 650
    assert {item['img_name'] for item in units} - set(pictures) == {'657_dragonbigred', 'cuyo', 'john_narvaez', 'pedro_narvaez', get_item_from_id(2003)['img_name']}  # Un jefe repetido y los héroes de los templos.


@pytest.mark.parametrize('language', ['es', 'en'])
def test_no_two_characters_in_the_store_look_or_sound_the_same(language):
    import html5_api
    sold = [item for item in html5_api.catalog_items(language) if item['in_store'] and item['type'] == 'u']
    for field in ('name', 'thumb'):
        values = [item[field] for item in sold]
        assert not {value for value in values if values.count(value) > 1}, field


def test_selling_from_storage_gives_back_the_shop_price(player):
    prepare(player)
    cash(player, 0)
    player.edit(lambda save, town: (town.update(coins=0), save['privateState'].update(gifts=[0] * 27 + [3, 0, 2])))
    sold = player.do('sell_stored', id=27)
    assert sold.json['result'] == {'kind': 'c', 'refund': 15, 'back': {'c': 15}} and player.save()['playerInfo']['cash'] == 15
    assert player.do('sell_stored', id=27, amount=3).status_code in REFUSED and player.do('sell_stored', id=27, amount=-1).status_code in REFUSED
    before = player.save()['map']['stone']
    assert player.do('sell_stored', id=29, amount=2).json['result'] == {'kind': 's', 'refund': 250, 'back': {'s': 250}}
    assert player.save()['map']['stone'] == before + 250
    assert player.do('sell_stored', id=29).status_code != 200 and player.do('sell_stored', id=27, amount=2).json['result']['refund'] == 30


def test_anything_in_storage_can_be_sold_for_nothing(player):
    """También los regalos sin precio, que antes no había forma de quitar."""
    prepare(player)
    gift = next(int(item['id']) for item in ITEMS if item['type'] == 'b' and shop.price(item)[1] <= 0)
    cash(player, 7)
    gifts = [0] * (max(gift, 27) + 1)
    gifts[gift], gifts[27] = 2, 2
    player.edit(lambda save, town: save['privateState'].update(gifts=gifts))
    assert player.do('sell_stored', id=gift, amount=2).json['result']['refund'] == 0
    assert player.do('sell_stored', id=27, amount=2, free=1).json['result']['refund'] == 0
    save = player.save()
    assert save['playerInfo']['cash'] == 7 and not any(save['privateState']['gifts'])


def test_a_cheap_pack_cannot_be_resold_for_more_cash_than_it_cost(player):
    prepare(player)
    for number, pack in shop.packs().items():
        if pack['kind'] != shop.SINGLE:
            continue
        cash(player, pack['prices'][0])
        won = player.do('pack_buy', pack=number).json['result']['items']
        for item_id in won:
            assert player.do('sell_stored', id=item_id).status_code in (200, *REFUSED)
        assert player.save()['playerInfo']['cash'] <= pack['prices'][0], number


def test_everything_for_sale_has_a_price_and_a_drawing():
    for item in filter(shop.for_sale, ITEMS):
        kind, cost = shop.price(item)
        assert kind in 'gwsfc' and cost > 0, item['name']
        assert item['img_name'] in shop._drawn(), item['name']
        assert int(item['id']) not in rules.TOWN_HALLS


def test_towers_of_every_civilization_are_sold():
    assert all(shop.for_sale(get_item_from_id(tower)) for tower in TOWERS)


def test_a_dragon_and_a_tower_can_be_bought_one_by_one(player):
    prepare(player)
    cash(player, 1000)
    before = player.save()['playerInfo']['cash']
    dragon = next(item for item in ITEMS if item['name'] == 'Furious Dragon')
    ok(player.do('buy', id=int(dragon['id']), x=50, y=50))
    ok(player.do('buy', id=199, x=54, y=50))
    assert len(rows(player, int(dragon['id']))) == 1 and len(rows(player, 199)) == 1
    assert player.save()['playerInfo']['cash'] == before - int(dragon['cost']) - 9


def test_units_without_price_in_the_catalog_get_one_from_their_strength(player):
    prepare(player)
    eagle = get_item_from_id(543)
    kind, cost = shop.price(eagle)
    before = player.save()['map']['coins']
    after = ok(player.do('buy', id=543, x=50, y=50))['resources']['coins']
    assert kind == 'g' and cost >= 100 and before - after == cost


@pytest.mark.parametrize('item', [26, 1357, 49987, -1, 999999])
def test_what_is_not_for_sale_is_refused(player, item):
    prepare(player)
    assert player.do('buy', id=item, x=50, y=50).status_code in REFUSED


# ----------------------------------------------------------------- paquetes

def test_packs_are_unique_and_only_hold_real_items():
    packs = shop.packs()
    assert len(packs) > 40 and 70 not in packs
    assert len({(pack['kind'], str(pack['items'])) for pack in packs.values()}) == len(packs)
    for pack in packs.values():
        ids = pack['items'] if pack['kind'] == shop.SINGLE else [i[0] for i in pack['items']] if pack['kind'] == shop.LUCKY else sum(pack['items'], [])
        assert ids and all(get_item_from_id(rules.num(entry)) for entry in ids), pack['id']
        assert all(cost > 0 for cost in pack['prices'])


def test_a_fixed_pack_delivers_everything_and_charges_once(player):
    prepare(player)
    cash(player, 500)
    pack = shop.packs()[1]
    before = player.save()['map']['coins']
    answer = ok(player.do('pack_buy', pack=1))
    stored = Counter(str(rules.num(entry)) for entry in pack['items'])
    assert answer['result']['items'] == [rules.num(entry) for entry in pack['items']]
    assert all(answer['stored'][key] >= amount for key, amount in stored.items())
    assert player.save()['playerInfo']['cash'] == 500 - pack['prices'][0]
    assert answer['resources']['coins'] == before + 5000


def test_boxes_deliver_what_their_size_promises(player):
    prepare(player)
    cash(player, 5000)
    pack = next(pack for pack in shop.packs().values() if pack['kind'] == shop.SUPER and len(pack['prices']) == 3)
    for size, amount in enumerate((1, 2, 4)):
        answer = ok(player.do('pack_buy', pack=pack['id'], size=size))
        won = answer['result']['items']
        assert len(won) == amount and set(won) <= set(sum(pack['items'], []))
        assert all(answer['stored'][str(entry)] for entry in won)
    assert player.save()['playerInfo']['cash'] == 5000 - sum(pack['prices'])


def test_the_large_box_always_has_a_rare_prize_and_lucky_odds_hold():
    rng = random.Random(7)
    pack = next(pack for pack in shop.packs().values() if pack['kind'] == shop.SUPER)
    assert all(set(shop.draw(pack, 2, rng)) & set(pack['items'][0]) for _ in range(200))
    lucky = next(pack for pack in shop.packs().values() if pack['kind'] == shop.LUCKY)
    tally = Counter(shop.draw(lucky, 0, rng)[0] for _ in range(20000))
    last, chances = 0, Counter()
    for item, until in lucky['items']:
        chances[rules.num(item)] += float(until) - last
        last = float(until)
    for item, chance in chances.items():
        assert abs(tally[item] / 200 - chance) < 1.5


@pytest.mark.parametrize('args', [{'pack': 70}, {'pack': 9999}, {'pack': 1, 'size': 1}, {'pack': 1, 'size': -1}, {'pack': 'x'}, {}])
def test_bad_packs_change_nothing(player, args):
    prepare(player)
    cash(player, 5000)
    before = player.save()['playerInfo']['cash']
    assert player.do('pack_buy', **args).status_code in REFUSED
    assert player.save()['playerInfo']['cash'] == before


def test_a_pack_without_cash_is_refused(player):
    prepare(player)
    cash(player, 1)
    assert player.do('pack_buy', pack=1).status_code in REFUSED
    assert player.save()['playerInfo']['cash'] == 1


# -------------------------------------------------------------- marionetas

def test_puppets_match_their_header_and_are_offered_in_the_catalog():
    import json
    import os
    import struct
    import zlib
    import html5_api
    offered = {item['img']: item for item in html5_api.catalog_items() if item.get('puppet')}
    names = [name[:-4] for name in os.listdir(html5_api.PUPPETS) if name.endswith('.bin')]
    assert len(names) > 1000 and all(os.path.exists(os.path.join(html5_api.PUPPETS, name + '.webp')) for name in names)
    dragons = [item for item in html5_api.catalog_items() if 'dragon' in item['groups'].split() and item['sprite']]
    assert dragons and all('puppet' in item or 'hd' in item for item in dragons)
    for name in sorted(names)[::40]:
        with open(os.path.join(html5_api.PUPPETS, name + '.bin'), 'rb') as source:
            data = zlib.decompress(source.read())
        size = struct.unpack_from('<I', data)[0]
        head = json.loads(data[4:4 + size])
        starts = struct.unpack_from(f"<{head['lists'] + 1}I", data, 4 + size)
        assert (4 + size) % 4 == 0 and len(data) == 4 + size + 4 * len(starts) + 16 * head['poses'] + 2 * starts[-1] + head['strip']
        assert head['own'] <= len(head['parts']) and bool(head['strip']) == (head['own'] < len(head['parts']))
        assert max(max(state) for state in head['states'] if state) < head['lists']
    assert len(offered) > 900


def test_falling_characters_are_as_sharp_as_standing_ones():
    """Al caer, los personajes pasaban al atlas pequeño y se veían pixelados un instante."""
    import json
    import os
    import struct
    import zlib
    import html5_api
    for item in html5_api.catalog_items():
        if item['type'] != 'u' or not item.get('puppet'):
            continue
        with open(os.path.join(html5_api.SPRITES, item['img'] + '.json')) as source:
            states = len(json.load(source)['states'])
        with open(os.path.join(html5_api.PUPPETS, item['img'] + '.bin'), 'rb') as source:
            data = zlib.decompress(source.read())
        head = json.loads(data[4:4 + struct.unpack_from('<I', data)[0]])
        assert len(head['states']) == min(states, 20), item['img']


# ------------------------------------------------------- personajes y dibujos

def test_every_numbered_drawing_of_a_character_is_for_sale():
    """Los dragones épicos adultos y sus jinetes tenían dibujo, pero faltaban en el catálogo."""
    import os
    import re
    import html5_api
    from bundle import ASSETS_DIR
    # De los que comparten dibujo cuenta el que está a la venta.
    items = {item['img']: item for item in sorted(html5_api.catalog_items(), key=lambda item: item['in_store'])}
    drawn = {name[:-4] for name in os.listdir(os.path.join(ASSETS_DIR, 'buildingsprites')) if re.match(r'2[123]\d\d_.*\.swf$', name)}
    assert len(drawn) > 180 and not drawn - set(items)
    for name in drawn:
        item = items[name]
        assert item['in_store'] and item['cost'] > 0 and item['thumb'] and item['sprite'], name
        assert not item['name'].endswith((' Dragon', ' Rider', ' Draggy', ' Colossus', ' Goddess')), item['name']
    dragon, rider = items['2205_jewelEpicDragon'], items['2207_jewelEpicDragonRider']
    assert items['2199_blackEpicDragon']['life'] < dragon['life'] < rider['life'] < items['2256_diamondsSavageDragon']['life']


def test_the_store_only_shows_sharp_thumbnails():
    import os
    import html5_api
    from bundle import ASSETS_DIR
    sold = [item for item in html5_api.catalog_items() if item['in_store'] and item['thumb']]
    assert not [item['name'] for item in sold if not item['thumb'].startswith('/assets/html5/thumbs/')]
    assert all(os.path.getsize(os.path.join(ASSETS_DIR, item['thumb'][len('/assets/'):])) > 1000 for item in sold)


def test_flash_masks_cut_what_they_cover():
    """El volcán salía como una columna de fuego porque se ignoraban las máscaras."""
    import sys
    from pathlib import Path
    from PIL import Image
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
    from build_html5_sprites import IDENTITY, Movie
    movie = Movie.__new__(Movie)
    movie.sprites, movie.lengths, movie.cuts = {}, {}, {}
    movie.images = {1: Image.new('RGBA', (100, 100), 'red'), 2: Image.new('RGBA', (20, 10), 'blue'), 3: Image.new('RGBA', (8, 8), 'green')}
    movie.bounds = {1: (0, 0, 100, 100), 2: (0, 0, 20, 10), 3: (0, 0, 8, 8)}
    window = (1.0, 0.0, 0.0, 1.0, 30, 40)
    display = {1: (2, window, None, 0, 0, 2), 2: (1, IDENTITY, None, 0, 0, 0), 3: (3, IDENTITY, None, 0, 0, 0)}
    fire, free = movie.parts(display, 0)
    assert movie.extent([fire]) == (30, 40, 50, 50) and free[0] == 3
    assert movie.render([fire])[0].size == (20, 10)
    display[1] = (2, (9.0, 0.0, 0.0, 20.0, -30, -40), None, 0, 0, 2)
    assert movie.parts(display, 0)[0][0] == 1  # La máscara lo cubre entero: sigue siendo la misma forma.


# Nombres propios y palabras que se escriben igual en los dos idiomas.
SAME_IN_BOTH = {'Chichen Itza', 'Machu Picchu', 'Petra', 'Taj Mahal', 'Copa del Mundo', 'Panda', 'Geisha', 'Maneki Neko', 'Stonehenge', 'Angkor', 'Cleopatra', 'Yeti',
                'Kraken', 'Thor', 'Mishy', 'Kamikaze', 'Tornado', 'Ent', 'Balrog', 'T-Rex', 'King Kong', 'Frankenstein', 'Godzilla', 'Medusa', 'Hermes', 'Hades', 'Aquiles',
                'Ulises', 'Ares', 'Ramses II', 'Mini Anubis', 'Social Wars', 'Bandera de Paraguay', 'Estatua CR7', 'Estatua Messi', 'Cristiano Ronaldo'}


def test_everything_for_sale_has_a_spanish_name():
    sold = [item for item in ITEMS if shop.for_sale(item)]
    assert {item_name(item) for item in sold if item_name(item) == item_name(item, 'en')} <= SAME_IN_BOTH
    assert not {3049, 3050} & {int(item['id']) for item in sold}, 'los carteles de ofertas antiguas no se venden'


def test_a_trained_voodoo_healer_fights_for_the_player(player):
    """Compartía número con los curanderos de las patrullas: quien lo entrenaba metía un enemigo en su aldea."""
    lounge, healer = 362, 590
    prepare(player, lounge, units=(healer,))
    player.edit(lambda save, town: town['items'].append([healer, 96, 72, 0, 0, 0]))  # El de una patrulla de antes.
    save = player.save()
    troops = {(row[0], row[1], row[2]) for row in save['map']['items']}
    assert (healer, 42, 56) in troops and (healer, 96, 72) not in troops and (525, 96, 72) in troops
    assert get_item_from_id(lounge)['trains'] == str(healer) and not rules.is_enemy(healer)
    ok(player.do('store', id=healer, x=42, y=56))

def test_every_building_is_drawn_on_its_own_ground():
    """Un volcán de 250 000 de piedra se dibujaba 600 píxeles más abajo de donde se construía y parecía invisible."""
    away = []
    for item in api.catalog_items('es'):
        if item['type'] != 'b' or not item['sprite'] or not (shop.for_sale(get_item_from_id(item['id'])) or item['id'] in (3056,)):
            continue
        with open(os.path.join(ROOT, item['sprite'].split('?')[0].lstrip('/') + '.json'), encoding='utf-8') as file:
            drawing = json.load(file)
        scale, half = drawing.get('scale', 1), 27 * (item['width'] + item['height'])
        for state in drawing['states'][:max(1, item['max_frame'])]:
            frames = [drawing['frames'][frame] for frame in state['f'] if frame >= 0]
            left = min(frame[4] for frame in frames) - state['b'][0] / 2
            right = max(frame[4] + frame[2] / scale for frame in frames) - state['b'][0] / 2
            bottom = max(frame[5] + frame[3] / scale for frame in frames) - state['b'][1]
            if not -75 <= bottom <= 60 or abs(left + right) / 2 > half * .6 + 30:
                away.append((item['id'], item['name'], round((left + right) / 2), round(bottom)))
    assert away == []
