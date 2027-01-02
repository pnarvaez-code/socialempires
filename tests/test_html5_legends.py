"""Cementerio, templo, altares, nidos, colecciones, jinetes, mezclas y hechizos."""
import random
import time

import pytest

import html5_game as rules
import html5_legends as legends
from test_html5 import client, player, rich, rows  # noqa: F401  (accesorios de pytest)

REFUSED = (400, 409)


def prepare(player, *buildings, units=(), level=60, **private):
    """Imperio con recursos de sobra, los edificios pedidos y unidades en casillas libres."""
    def change(save, town):
        rich(save, town)
        town.update(level=level, increasedPopulation=400)
        town['items'] = [row for row in town['items'] if row[0] not in rules.ENEMY_PATROL_IDS]
        town['items'] += [[item, 44 + 6 * index, 50, 0, 0, 0, [], {}] for index, item in enumerate(buildings)]
        town['items'] += [[unit, 42 + index % 16, 56 + index // 16, 0, 0, 0, [], {}] for index, unit in enumerate(units)]
        save['privateState'].update(private)
    player.edit(change)


def ok(answer):
    assert answer.status_code == 200, answer.data
    return answer.json


def private(player):
    return player.save()['privateState']


def rewind(player, clock, seconds):
    player.edit(lambda save, town: save['privateState'].update({clock: save['privateState'][clock] - seconds}))


# ------------------------------------------------------------ cementerio y héroes

def fight(player, lost):
    """Pelea contra la primera isla y pierde las unidades indicadas."""
    squad = [row[:3] for row in player.save()['map']['items'] if rules.is_unit(row[0]) and not rules.is_worker(row[0])
             and not rules.is_enemy(row[0]) and row[2] >= 56]
    battle = ok(player.post('/api/html5/skirmish/start', {'id': '100000006', 'units': squad}))['result']
    player.edit(lambda save, town: save['privateState']['html5']['battle'].update(at=int(time.time()) - 100))
    dead = [unit for unit in squad if unit[0] in lost]
    return ok(player.post('/api/html5/skirmish-reward', {'token': battle['token'], 'kills': {}, 'lost': dead}))


def test_units_lost_in_battle_can_be_revived(player):
    prepare(player, 486, units=[509, 509, 684, 533, 516], potion=6)
    answer = fight(player, (509, 684, 533))
    assert answer['result']['lost'] == 4 and answer['result']['buried'] == 4
    assert answer['legends']['graves'] == [[509, 2], [684, 1]] and answer['legends']['deadHeroes'] == [[533, 1]]
    assert not rows(player, 684)
    back = ok(player.do('revive', unit=684))
    cost = rules.attr(684, 'potion')
    assert len(rows(player, 684)) == 1 and back['legends']['potions'] == 6 - cost and back['legends']['graves'] == [[509, 2]]
    assert player.do('revive', unit=684).status_code in REFUSED
    assert player.do('revive', unit='509').status_code in REFUSED


def test_graveyard_needs_its_building_potions_and_room(player):
    prepare(player, units=[509], resurrectableUnits=[509])
    assert player.do('revive', unit=509).status_code in REFUSED
    assert player.do('potion_buy').status_code in REFUSED
    prepare(player, 486)
    assert 'pociones' in player.do('revive', unit=509).json['message']
    assert ok(player.do('potion_buy'))['resources']['cash'] == 900
    player.edit(lambda save, town: town.update(increasedPopulation=-500))
    assert player.do('revive', unit=509).status_code in REFUSED
    assert private(player)['potion'] == 1  # Un rechazo no gasta la poción.
    player.edit(lambda save, town: town.update(increasedPopulation=400))
    ok(player.do('revive', unit=509))
    assert private(player)['resurrectableUnits'] == [] and private(player)['potion'] == 0


def test_graveyard_has_a_limit_that_can_grow(player):
    prepare(player, 486, units=[509] * 13)
    assert fight(player, (509,))['result']['buried'] == 10
    grown = ok(player.do('graveyard_expand'))
    assert grown['legends']['graveyard'] == 15 and grown['resources']['cash'] == 990
    player.edit(lambda save, town: save['privateState'].update(graveyardCapacity=100))
    assert player.do('graveyard_expand').status_code in REFUSED


def test_animals_workers_and_summoned_units_are_not_buried(player):
    prepare(player)
    game = rules.Game({'maps': [{'items': []}], 'playerInfo': {}, 'privateState': {}})
    assert not any(legends.fell(game, unit) for unit in (500, 504, 505, 571, 630, 631))
    assert legends.fell(game, 553) and game.private['deadHeroes'] == {'550': 1}


def test_heroes_are_hired_and_revived(player):
    prepare(player, 150, 239, deadHeroes={'534': 1})
    assert ok(player.do('hero_buy', unit=534))['resources']['cash'] == 995
    assert player.do('hero_buy', unit=2003).status_code in REFUSED
    back = ok(player.do('hero_revive', unit=534))
    assert back['resources']['coins'] == 10 ** 6 - 2500 and back['legends']['deadHeroes'] == []
    assert len(rows(player, 534)) == 2
    assert player.do('hero_revive', unit=534).status_code in REFUSED


# ------------------------------------------------------------ altar y edificios donde entran unidades

def test_altar_returns_part_of_the_gold(player):
    prepare(player, 225, units=[533, 533, 533])
    gold = 3 * (rules.attr(533, 'cost') // 20)
    answer = ok(player.do('sacrifice', unit=533, amount=3))
    assert answer['resources']['coins'] == 10 ** 6 + gold and gold > 0 and not rows(player, 533)
    assert private(player).get('deadHeroes', {}) == {}
    assert player.do('sacrifice', unit=533).status_code in REFUSED
    for bad in (0, -1, 51, '1'):
        assert player.do('sacrifice', unit=533, amount=bad).status_code in REFUSED


def test_a_unit_sent_into_the_altar_is_sacrificed(player):
    prepare(player, 225, units=[533])
    x, y = rows(player, 533)[0][1:3]
    answer = ok(player.do('push_unit', id=533, x=x, y=y, bid=225, bx=44, by=50))
    assert answer['resources']['coins'] > 10 ** 6 and not rows(player, 533) and rows(player, 225)[0][6] == []


def test_siege_machines_and_asking_for_too_many_are_refused(player):
    siege = next(int(item['id']) for item in rules.get_game_config()['items'] if item['type'] == 'u' and item['subcat_functional'] == '81')
    prepare(player, 225, units=[siege, 509])
    assert player.do('sacrifice', unit=siege).status_code in REFUSED
    before = len(rows(player, 509))
    assert player.do('sacrifice', unit=509, amount=before + 1).status_code in REFUSED
    assert len(rows(player, 509)) == before  # Todo o nada.


def test_horses_turn_soldiers_into_knights_and_animals_breed(player):
    prepare(player, 227, 226, units=[571, 509, 505, 505, 504])
    where = {row[0]: row for row in player.save()['map']['items'] if row[2] == 56}
    into = lambda unit, home, hx, x=None: player.do('push_unit', id=unit, x=x or where[unit][1], y=56, bid=home, bx=hx, by=50)  # noqa: E731
    assert into(509, 227, 44).status_code in REFUSED
    ok(into(571, 227, 44))
    before = len(rows(player, 512))
    ok(into(509, 227, 44))
    assert len(rows(player, 512)) == before + 1 and rows(player, 227)[0][6] == []
    ok(into(505, 226, 50, 44))
    assert into(504, 226, 50).status_code in REFUSED
    ok(into(505, 226, 50, 45))
    assert player.do('collect', id=226, x=50, y=50).status_code in REFUSED
    player.edit(lambda save, town: [row.__setitem__(4, row[4] - 32400) for row in town['items'] if row[0] == 226])
    sheep = len(rows(player, 505))
    ok(player.do('collect', id=226, x=50, y=50))
    assert len(rows(player, 505)) == sheep + 1


# ------------------------------------------------------------ templo

def test_supreme_dragon_needs_the_twelve_offerings(player):
    prepare(player, 1394, units=[649, 684, 695, 853, 875], mana=50)
    player.edit(lambda save, town: save['privateState'].update(gifts=[0] * 1410 + [1]))
    assert player.do('temple_summon').status_code in REFUSED
    for step in range(12):
        answer = ok(player.do('temple_offer', step=step))
        assert answer['legends']['temple']['done'] == list(range(step + 1))
        if step == 0:
            assert answer['resources']['coins'] == 9 * 10 ** 5
            assert player.do('temple_offer', step=1).status_code in REFUSED  # 48 horas.
            assert ok(player.do('temple_skip'))['resources']['cash'] == 995
            assert player.do('temple_skip').status_code in REFUSED
        elif step < 11:
            rewind(player, 'timeStampTemple', 48 * 3600)
    assert not rows(player, 649) and private(player)['mana'] == 0
    assert player.do('temple_offer', step=3).status_code in REFUSED
    final = ok(player.do('temple_summon'))
    assert len(rows(player, 2003)) == 1 and final['legends']['temple'] == {'done': [], 'until': 0}
    assert '1410' not in final['stored']


def test_temple_refuses_what_the_player_does_not_have(player):
    prepare(player, 1394)
    for step in (4, 6, 7, 8, 9, 10, 11):
        assert player.do('temple_offer', step=step).status_code in REFUSED, step
    for step in (-1, 12, '0', None):
        assert player.do('temple_offer', step=step).status_code in REFUSED
    assert private(player).get('templeStep', []) == []


@pytest.mark.parametrize('home, hero', [(9510, 9500), (9511, 9501), (9512, 9502)])
def test_cuyo_john_and_pedro_are_summoned_like_the_supreme_dragon(player, home, hero):
    unit, steps = legends.TEMPLES[home]
    offered = [what for kind, what in steps if kind == 'u']
    assert unit == hero and len(steps) == 12 and steps[:6] == legends.TEMPLES[1394][1][:6]
    assert all(rules.shop.for_sale(rules.get_item_from_id(what)) for what in offered), 'todo lo que pide se puede conseguir'
    prepare(player, home, 1463, units=offered, mana=50)
    clock = f'timeStampTemple{home}'
    assert player.do('temple_summon', temple=home).status_code in REFUSED
    assert player.do('temple_offer', step=0).status_code in REFUSED  # No tiene el del dragón.
    for step in range(12):
        answer = ok(player.do('temple_offer', temple=home, step=step))['legends']
        assert answer['temples'][str(home)]['done'] == list(range(step + 1)) and answer['temple'] == {'done': [], 'until': 0}
        if step == 0:
            until = answer['temples'][str(home)]['until']
            assert player.do('temple_offer', temple=home, step=1).status_code in REFUSED  # 48 horas.
            ok(player.do('time_buy', packet=1))
            assert ok(player.do('time_use', packet=1))['legends']['temples'][str(home)]['until'] == until - 3600
            ok(player.do('temple_skip', temple=home))
        elif step < 11:
            rewind(player, clock, 48 * 3600)
    assert not any(rows(player, what) for what in offered) and private(player)['mana'] == 0
    final = ok(player.do('temple_summon', temple=home))
    assert len(rows(player, hero)) == 1 and final['legends']['temples'][str(home)] == {'done': [], 'until': 0}
    assert player.do('temple_summon', temple=home).status_code in REFUSED


@pytest.mark.parametrize('home', sorted(legends.TEMPLES))
def test_missing_offerings_can_be_paid_with_cash(player, home):
    prepare(player, home)
    unit, steps = legends.TEMPLES[home]
    prices = [legends.cash_offer(*entry) for entry in steps]
    assert prices[:6] == [200, 200, 200, 200, 10, 50] and all(price > 0 for price in prices)
    cash = lambda: player.save()['playerInfo']['cash']  # noqa: E731
    before = cash()
    for wrong in ('1', 2, -1, None):
        assert player.do('temple_offer', temple=home, step=6, cash=wrong).status_code in REFUSED
    after = ok(player.do('temple_offer', temple=home, step=6, cash=1))
    assert cash() == before - prices[6] and after['legends']['temples'][str(home)]['done'] == [6]
    assert player.do('temple_offer', temple=home, step=7, cash=1).status_code in REFUSED  # Las 48 horas siguen contando.
    player.edit(lambda save, town: save['playerInfo'].update(cash=5))
    total = after['legends']['templeFinish'][str(home)]
    assert total == sum(prices) - prices[6] + 11 * 5
    assert player.do('temple_finish', temple=home, cost=total).status_code in REFUSED  # No le alcanza.
    player.edit(lambda save, town: save['playerInfo'].update(cash=total + 7))
    assert player.do('temple_finish', temple=home, cost=total - 1).status_code in REFUSED
    done = ok(player.do('temple_finish', temple=home, cost=total))['legends']
    assert cash() == 7 and len(done['temples'][str(home)]['done']) == 12 and done['templeFinish'][str(home)] == 0
    assert player.do('temple_finish', temple=home, cost=total).status_code in REFUSED
    final = ok(player.do('temple_summon', temple=home))
    assert len(rows(player, unit)) == 1 and '1410' not in final['stored']


def test_paying_the_whole_temple_never_costs_less_than_the_dragon_gives_back():
    total = sum(legends.cash_offer(*entry) for entry in legends.TEMPLES[1394][1])
    assert total >= rules.shop.cash_value(legends.SUPREME)


def test_there_are_no_other_temples(player):
    prepare(player, 1394)
    for wrong in (9513, 26, 'x', None):
        assert player.do('temple_offer', temple=wrong, step=0).status_code in REFUSED


def test_time_machine_also_moves_the_temple(player):
    prepare(player, 1394, 1463)
    until = ok(player.do('temple_offer', step=0))['legends']['temple']['until']
    ok(player.do('time_buy', packet=1))
    assert ok(player.do('time_use', packet=1))['legends']['temple']['until'] == until - 3600


# ------------------------------------------------------------ nidos y jinetes

def test_dragon_nest_raises_every_dragon_and_falls_asleep(player):
    prepare(player, 1233)
    assert player.do('nest_hatch', nest='dragon').status_code in REFUSED
    ok(player.do('nest_care', nest='dragon'))
    assert player.do('nest_care', nest='dragon').status_code in REFUSED
    assert ok(player.do('nest_skip', nest='dragon'))['resources']['cash'] == 985
    for step in range(1, 10):
        ok(player.do('nest_care', nest='dragon'))
        if step < 9:
            rewind(player, 'timeStampTakeCare', 6 * 3600)
    assert ok(player.do('nest_hatch', nest='dragon'))['legends']['nests']['dragon']['unit'] == 1
    assert len(rows(player, 638)) == 1
    player.edit(lambda save, town: save['privateState'].update(dragonNumber=5, stepNumber=10))
    assert not ok(player.do('nest_hatch', nest='dragon'))['legends']['nests']['dragon']['active']
    assert player.do('nest_care', nest='dragon').status_code in REFUSED
    woken = ok(player.do('nest_wake', nest='dragon', **{'with': 'gold'}))
    assert woken['resources']['coins'] == 9 * 10 ** 5 and woken['legends']['nests']['dragon'] == {'active': True, 'unit': 0, 'step': 0, 'until': 0, 'skip': 3}


def test_monster_nest_starts_asleep(player):
    prepare(player, 1255)
    assert player.do('nest_care', nest='monster').status_code in REFUSED
    assert ok(player.do('nest_wake', nest='monster', **{'with': 'cash'}))['resources']['cash'] == 950
    ok(player.do('nest_care', nest='monster'))
    for bad in ('otro', None, 3):
        assert player.do('nest_care', nest=bad).status_code in REFUSED


def test_riders_are_trained_and_ride_dragons(player):
    prepare(player, 1345, 1346, units=[649], level=36)
    assert player.do('rider_pick', rider=2).status_code in REFUSED
    ok(player.do('rider_pick', rider=1))
    assert player.do('rider_pick', rider=1).status_code in REFUSED
    for step in range(5):
        ok(player.do('rider_train'))
        if step < 4:
            assert player.do('rider_finish').status_code in REFUSED
            ok(player.do('rider_skip'))
    ok(player.do('rider_finish'))
    rider, result = legends.tamed()[649]
    assert rider == 822 and len(rows(player, 822)) == 1
    ok(player.do('tame', dragon=649))
    assert rows(player, result) and not rows(player, 822) and not rows(player, 649)
    assert player.do('tame', dragon=649).status_code in REFUSED


# ------------------------------------------------------------ mezclas

def test_soul_mixer_turns_two_units_into_a_better_one(player):
    prepare(player, 1529, units=[509, 512])
    before = len(rows(player, 509)), len(rows(player, 512))
    cash = ok(player.do('mix_souls', a=509, b=512))['resources']['cash']
    first = player.save()['legends']['mix']
    assert first['pair'] == [509, 512] and first['level'] == 0 and legends.soul(first['unit']) >= 10
    # «Potenciar» cobra 5, 10, 20, 35, 35… y cada vez sale otra unidad más fuerte.
    seen = [509, 512, first['unit']]
    for level, price in enumerate((5, 10, 20, 35, 35), 1):
        cash -= price
        assert ok(player.do('mix_boost'))['resources']['cash'] == cash
        now = player.save()['legends']['mix']
        assert now['level'] == level and now['unit'] not in seen and legends.soul(now['unit']) > legends.soul(seen[-1])
        seen.append(now['unit'])
    assert (len(rows(player, 509)), len(rows(player, 512))) == before
    # Lo que se enseña es lo que sale.
    assert player.do('mix', unit=first['unit']).status_code in REFUSED
    answer = ok(player.do('mix', unit=seen[-1]))
    assert answer['result']['unit'] == seen[-1] and rows(player, seen[-1]) and answer['resources']['cash'] == cash
    assert (len(rows(player, 509)), len(rows(player, 512))) == (before[0] - 1, before[1] - 1)
    assert player.save()['legends']['mix'] is None
    assert player.do('mix').status_code in REFUSED and player.do('mix_boost').status_code in REFUSED


def test_soul_mixer_checks_the_souls_and_the_cash(player):
    prepare(player, 1529, units=[509, 512, 2003])
    assert player.do('mix_souls', a=500, b=509).status_code in REFUSED
    assert player.do('mix_souls', a=2003, b=2003).status_code in REFUSED
    ok(player.do('mix_souls', a=509, b=512))
    ok(player.do('mix_boost'))
    # Cambiar las almas pierde las potenciaciones.
    ok(player.do('mix_souls', a=512, b=2003))
    assert player.save()['legends']['mix']['level'] == 0
    player.edit(lambda save, town: save['playerInfo'].update(cash=4))
    before = player.save()['legends']['mix']
    assert player.do('mix_boost').status_code in REFUSED and player.save()['legends']['mix'] == before
    # Sin nada mejor que ofrecer no se cobra.
    player.edit(lambda save, town: (save['playerInfo'].update(cash=100), save['privateState']['soulMixer'].update(unit=legends.souls()[-1][1])))
    assert player.do('mix_boost').status_code in REFUSED and player.save()['resources']['cash'] == 100
    # Si falta una de las dos, la mezcla deja de valer.
    player.edit(lambda save, town: town.update(items=[row for row in town['items'] if row[0] != 2003]))
    assert player.save()['legends']['mix'] is None and player.do('mix').status_code in REFUSED


def test_every_mix_gives_a_unit_that_can_be_drawn(client):  # noqa: F811
    items = {item['id']: item for item in client.get('/api/html5/catalog').json}
    assert all(items[unit]['sprite'] for _, unit in legends.souls())
    assert all(items[unit]['sprite'] for _, unit in legends.tamed().values())


# ------------------------------------------------------------ colecciones

def test_collections_are_filled_claimed_and_bought(player):
    prepare(player, collections={'1': [0, 1, 1, 1, 1, 2], '2': [0, 1, 1, 0, 0, 0]})
    answer = ok(player.do('collection_claim', collection=1))
    assert answer['stored']['176'] == 1 and answer['legends']['collections'][0] == [1, 0, 0, 0, 0, 1]
    assert player.do('collection_claim', collection=1).status_code in REFUSED
    bought = ok(player.do('collection_claim', collection=2, **{'with': 'cash'}))
    assert bought['resources']['cash'] == 997 and bought['stored']['177'] == 1
    assert player.do('collection_claim', collection=23, **{'with': 'cash'}).status_code in REFUSED
    for bad in (0, 24, '1'):
        assert player.do('collection_claim', collection=bad).status_code in REFUSED


def test_the_heart_is_not_duplicated(player):
    prepare(player, collections={'23': [0, 2, 2, 2, 2, 2]})
    assert ok(player.do('collection_claim', collection=23))['stored']['1410'] == 1
    # El corazón no es un edificio: colocado en el mapa, el templo ya no lo encontraría.
    answer = player.do('place_stored', id=1410, x=46, y=46)
    assert answer.status_code in REFUSED and 'templo' in answer.get_json()['message'] and player.save()['privateState']['gifts'][1410] == 1
    assert player.do('collection_claim', collection=23).status_code in REFUSED


def game_of(**private):
    return rules.Game({'maps': [{'items': []}], 'playerInfo': {}, 'privateState': private})


def test_drops_follow_the_original_odds():
    random.seed(7)
    game = game_of()
    for _ in range(20000):
        legends.search(game, legends.HARVEST)
    assert 0.03 < len(game.events) / 20000 < 0.05
    sources = {legends.COLLECTIONS[event['collection'] - 1][4][event['piece'] - 1][0] for event in game.events}
    assert sources == {legends.HARVEST}


def test_winning_battles_ends_up_completing_the_temple_collections():
    random.seed(3)
    game = game_of()
    battles = 0
    while any(0 in legends.pieces(game, number)[1:] for number in (21, 22, 23)):
        legends.search(game, legends.HARDCORE, sure=True)
        battles += 1
        assert battles < 200
    assert battles >= 15


def test_treasure_mine_gives_a_piece_each_day(player):
    prepare(player, 218)
    ok(player.do('collect', id=218, x=44, y=50))
    assert sum(sum(kept[1:]) for kept in player.save()['legends']['collections']) == 1
    assert player.do('collect', id=218, x=44, y=50).status_code in REFUSED


# ------------------------------------------------------------ maná, hechizos y academias

def test_spells_are_learnt_and_spend_mana_only_in_battle(player):
    prepare(player, 416, units=[509], level=36, mana=0)
    assert player.do('cast', spell=2).status_code in REFUSED
    assert ok(player.do('mana_buy', **{'with': 'cash'}))['legends']['mana'] == 5
    assert ok(player.do('spell_learn', spell=2, **{'with': 'gold'}))['legends']['magics'] == {'2': 0}
    assert player.do('spell_learn', spell=2, **{'with': 'gold'}).status_code in REFUSED
    assert player.do('spell_learn', spell=3, **{'with': 'gold'}).status_code in REFUSED  # Nivel 45.
    ok(player.do('spell_learn', spell=3, **{'with': 'cash'}))
    assert player.do('spell_learn', spell=13, **{'with': 'cash'}).status_code in REFUSED
    assert player.do('cast', spell=2).status_code in REFUSED
    squad = [row[:3] for row in rows(player, 509)[:1]]
    ok(player.post('/api/html5/skirmish/start', {'id': '100000006', 'units': squad}))
    cast = ok(player.do('cast', spell=2))
    assert cast['legends']['mana'] == 0 and cast['legends']['magics']['2'] == 1
    assert player.do('cast', spell=2).status_code in REFUSED


def test_levels_from_36_give_mana():
    game = game_of()
    game.town.update(level=35, xp=0)
    needed = rules.get_game_config()['levels'][35]['exp_required']
    game.gain_xp(int(needed) + 1)
    assert game.town['level'] >= 36 and game.private['mana'] == 2 * (game.town['level'] - 35)


@pytest.mark.parametrize('academy,node', [(223, 19), (222, 69), (222, 73)])
def test_academies_speed_up_gathering(player, academy, node):
    town = {'items': [[500, 1, 1], [academy, 9, 9]], 'coins': 0}
    game = rules.Game({'maps': [town], 'playerInfo': {}, 'privateState': {}})
    assert legends.harvest_factor(game, node in rules.TREES) == 4
    assert legends.harvest_factor(game, node not in rules.TREES) == 1


def test_old_saves_with_odd_values_still_open(player):
    prepare(player, 486, resurrectableUnits=None, deadHeroes=[], collections=[], magics=[], templeStep=None,
            timeStampTemple=-1, timeStampTakeCare=-1, riderTimeStamp=None, graveyardCapacity='10', mana='5')
    state = player.save()['legends']
    assert state['graves'] == [] and state['mana'] == 5 and state['temple']['until'] == 0


def test_mixing_souls_never_gives_an_enemy():
    """Un troll enemigo no obedece a nadie: quien mezclaba perdía sus dos unidades."""
    assert legends.souls() and not [unit for _, unit in legends.souls() if rules.is_enemy(unit)]
