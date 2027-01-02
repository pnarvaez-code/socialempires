"""Que ningún camino de comprar, mejorar, entrenar, mezclar, guardar y vender dé dinero o experiencia sin fin."""
import copy
import random
from collections import Counter

import pytest

import html5_game as rules
import html5_legends as legends
import html5_shop as shop
from get_game_config import get_game_config, get_item_from_id
from test_html5 import client, player  # noqa: F401  (accesorios de pytest)
from test_html5_legends import REFUSED, prepare

num = rules.num
ITEMS = [item for item in get_game_config()['items'] if shop.for_sale(item)]
MARKET = {'g': 1, 'f': 0.75, 'w': 0.75, 's': 1.125, 'c': 500}  # Lo más que se saca en oro por cada recurso.
TOP = 9_500_000  # Nivel 99: así no suben los niveles, que regalan cash.


def empire(*rows, cash=10 ** 6, coins=10 ** 9):
    town = {'items': [[26, 52, 52, 0, 0, 0, [], {}]], 'expansions': list(range(1, 26)), 'level': 99, 'xp': TOP, 'increasedPopulation': 5000,
            'coins': coins, 'wood': 10 ** 9, 'stone': 10 ** 9, 'food': 10 ** 9}
    save = {'maps': [town], 'playerInfo': {'cash': cash, 'map_names': ['x']}, 'privateState': {}}
    game = rules.Game(save, 0, now=1_700_000_000)
    town['items'] += [[item, x, y, 0, 0, 0, [], {}] for item, x, y in rows]
    return game


def money(game):
    return Counter({key: num(game.player['cash']) if kind == 'cash' else num(game.town[kind])
                    for key, kind in {'g': 'coins', 'w': 'wood', 's': 'stone', 'f': 'food', 'c': 'cash'}.items()})


def row_of(game, item_id):
    return next(row for row in reversed(game.town['items']) if row[0] == item_id)


def at(row):
    return {'id': row[0], 'x': row[1], 'y': row[2]}


def put_away_and_sell(game, item_id):
    rules.execute(game, 'store', at(row_of(game, item_id)))
    return rules.execute(game, 'sell_stored', {'id': item_id})


def test_buying_and_selling_back_gives_neither_money_nor_repeated_experience():
    """Cada artículo de la tienda, dos veces seguidas."""
    for item in ITEMS:
        game, item_id = empire(), num(item['id'])
        before = money(game)
        for round_ in range(2):
            xp = game.town['xp']
            rules.execute(game, 'buy', {'id': item_id, 'x': 30, 'y': 30})
            gained = game.town['xp'] - xp
            assert gained == (0 if round_ else num(item['xp'])), item['name']
            put_away_and_sell(game, item_id)
            assert money(game) == before, item['name']


def test_only_the_new_part_of_a_purchase_gives_experience():
    house = next(item for item in ITEMS if item['type'] == 'b' and item['cost_type'] == 'g' and num(item['xp']) >= 20 and num(item['cost']) >= 200)
    item_id, cost, xp = num(house['id']), num(house['cost']), num(house['xp'])
    game = empire()
    game.refund('g', cost // 2)
    rules.execute(game, 'buy', {'id': item_id, 'x': 30, 'y': 30})
    assert game.town['xp'] - TOP == xp * (cost - cost // 2) // cost and 'refunds' in game.state and not game.state['refunds']
    rules.execute(game, 'buy', {'id': item_id, 'x': 40, 'y': 40})
    assert game.town['xp'] - TOP == xp * (cost - cost // 2) // cost + xp


def test_upgrading_never_makes_something_worth_more_than_was_paid():
    for item in ITEMS:
        if item['type'] != 'b' or not num(item.get('upgrades_to')):
            continue
        game, item_id = empire(), num(item['id'])
        before = money(game)
        rules.execute(game, 'buy', {'id': item_id, 'x': 30, 'y': 30})
        steps = 0
        while num(rules.attr(item_id, 'upgrades_to')) and steps < 12:
            try:
                rules.execute(game, 'upgrade', at(row_of(game, item_id)))
            except rules.Rejected:
                break
            item_id, steps = num(rules.attr(item_id, 'upgrades_to')), steps + 1
        put_away_and_sell(game, item_id)
        after = money(game)
        assert all(after[kind] <= before[kind] for kind in before), (item['name'], steps)


def test_training_and_selling_back_only_loses_food_and_gives_experience_once():
    schools = [item for item in ITEMS if item['type'] == 'b' and num(item.get('trains')) and rules.is_unit(num(item['trains']))]
    helped = [num(item['id']) for item in get_game_config()['items'] if num(item['subcat_functional']) in (131, 134)][:2]
    for item in schools:
        game = empire((num(item['id']), 30, 30), *((other, 60 + 10 * index, 60) for index, other in enumerate(helped)))
        unit, before = num(item['trains']), money(game)
        for round_ in range(2):
            xp = game.town['xp']
            rules.execute(game, 'train', at(row_of(game, num(item['id']))))
            game.now += 10 ** 6
            game.settle()
            assert game.town['xp'] - xp == (0 if round_ else rules.attr(unit, 'xp')), item['name']
            put_away_and_sell(game, unit)
        after = money(game)
        assert all(after[kind] == before[kind] for kind in before if kind != 'f') and after['f'] <= before['f'], item['name']


def test_what_comes_out_of_the_mixer_or_the_stables_sells_for_what_went_in():
    random.seed(4)
    mixer, stables, riding = legends.SOUL_MIXER, legends.TRAINING_STABLES, legends.DRAGON_RIDING
    game = empire((mixer, 30, 30), (stables, 40, 30), (riding, 50, 30), cash=0)
    before = money(game)
    for _ in range(40):  # Dos magos de 300 de oro dan a veces uno de 35 000 o un dragoncito de cash.
        for x in (60, 62):
            rules.execute(game, 'buy', {'id': 550, 'x': x, 'y': 60})
        rules.execute(game, 'mix_souls', {'a': 550, 'b': 550})
        made = rules.execute(game, 'mix', {})['unit']
        assert put_away_and_sell(game, made)['back'] == {'g': 600}
        assert money(game) == before and not game.private['bundled']
    for unit in (571, 518):
        rules.execute(game, 'buy', {'id': unit, 'x': 60, 'y': 60})
        rules.execute(game, 'push_unit', {'id': unit, 'x': 60, 'y': 60, 'bid': stables, 'bx': 40, 'by': 30})
    assert put_away_and_sell(game, legends.MOUNTED[518])['refund'] == 250 and money(game) == before
    game.player['cash'] = 10
    for unit in (649, 822):
        rules.execute(game, 'buy', {'id': unit, 'x': 60, 'y': 60})
    rules.execute(game, 'tame', {'dragon': 649})
    assert put_away_and_sell(game, legends.tamed()[649][1])['back'] == {'c': 10, 'g': 5000}


def test_losing_a_mixed_unit_does_not_cheapen_the_next_one():
    game = empire((26, 30, 30))
    game.note(649, {'g': 600})
    rules.execute(game, 'buy', {'id': 649, 'x': 60, 'y': 60})
    rules.execute(game, 'sell', {'id': 649, 'x': 60, 'y': 60})
    rules.execute(game, 'buy', {'id': 649, 'x': 60, 'y': 60})
    assert put_away_and_sell(game, 649) == {'kind': 'c', 'refund': 10, 'back': {'c': 10}}


def wealth(game):
    """Oro que se sacaría vendiéndolo todo ahora mismo, y solo el cash."""
    owned = Counter(game.stored())
    for row in game.town['items']:
        owned.update([str(row[0]), *map(str, row[6]), *(str(entry[0]) for entry in rules.queue_of(row))])
    shadow = copy.copy(game)
    shadow.private = copy.deepcopy(game.private)
    total = money(game)
    for item_id, amount in owned.items():
        if not rules.is_enemy(num(item_id)) and num(item_id) not in rules.TOWN_HALLS:
            total += shadow.worth(num(item_id), amount)
    return sum(amount * MARKET[kind] for kind, amount in total.items()), total['c']


@pytest.mark.parametrize('seed', range(4))
def test_no_mixture_of_orders_makes_anybody_richer(seed):
    """Mil quinientas órdenes al azar sin que pase el tiempo: ni el oro ni el cash pueden crecer. Con cash de entrada se mira solo el cash,
    porque un paquete sí cambia cash por recursos."""
    random.seed(seed)
    cash = 0 if seed % 2 else 400
    places = [(legends.SOUL_MIXER, 30, 30), (legends.TRAINING_STABLES, 40, 30), (legends.DRAGON_RIDING, 50, 30), (legends.ALTAR, 60, 30)]
    game = empire(*places, cash=cash, coins=300_000)
    fixed = {row[0] for row in game.town['items']}
    souls = [num(item['id']) for item in ITEMS if item['type'] == 'u' and num(item.get('breeding_order')) > 0]
    gold, held = wealth(game)
    done = Counter()
    for _ in range(1500):
        mine = [row for row in game.town['items'] if row[0] not in fixed]
        units = [row for row in mine if rules.is_unit(row[0]) and not rules.is_enemy(row[0])]
        row = random.choice(mine) if mine else None
        pair = random.choices(units, k=2) if units else None
        name, args = random.choice([
            *[('buy', {'id': random.choice(souls + [571, 516, 517, 518, 822, 649] * 20), 'x': random.randint(5, 90), 'y': random.randint(65, 95)})] * 4,
            ('buy', {'id': num(random.choice(ITEMS)['id']), 'x': random.randint(5, 90), 'y': random.randint(65, 95)}),
            ('store', row and at(row)), ('store', row and at(row)), ('sell', row and at(row)), ('upgrade', row and at(row)), ('train', row and at(row)),
            *[('sell_stored', {'id': num(random.choice(sorted(game.stored()) or ['1']))})] * 2,
            *[('mix_souls', pair and {'a': pair[0][0], 'b': pair[1][0]}), ('mix', {})] * 3, ('mix_boost', {}),
            *[('push_unit', pair and {**at(pair[0]), 'bid': legends.TRAINING_STABLES, 'bx': 40, 'by': 30})] * 2,
            ('tame', pair and {'dragon': pair[0][0]}), ('sacrifice', pair and {'unit': pair[0][0]}), ('exchange', {}),
            ('pack_buy', {'pack': random.choice(sorted(shop.packs()))}), ('collection_claim', {'collection': random.randint(1, 23), 'with': 'cash'})])
        trial = copy.deepcopy(game.save)
        try:
            rules.execute(game, name, args or {})
            done[name] += 1
        except rules.Rejected:  # Como el servidor: una orden rechazada no cambia nada.
            game = rules.Game(trial, 0, now=game.now)
        now, kept = wealth(game)
        assert kept <= held, (name, args)
        assert cash or now <= gold * (1 + 1e-9), (name, args, now - gold)
        gold, held = now, kept
    assert len(done) >= (11 if cash else 7) and done['mix'] > 5, done


def test_a_building_with_units_in_training_is_neither_sold_nor_stored(player):
    barracks = next(item for item in ITEMS if item['type'] == 'b' and rules.is_unit(num(item.get('trains'))) and num(item['min_level']) < 40)
    prepare(player, num(barracks['id']))
    place = {'id': num(barracks['id']), 'x': 44, 'y': 50}
    assert player.do('train', **place).status_code == 200
    for order in ('sell', 'store', 'upgrade'):
        assert player.do(order, **place).status_code in REFUSED, order
    assert get_item_from_id(num(barracks['id'])) and len([row for row in player.save()['map']['items'] if row[0] == num(barracks['id'])]) == 1
