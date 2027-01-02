"""Lo silvestre: bosques, rocas, vetas y animales sueltos alrededor del imperio, como en 2011."""
from collections import Counter

import pytest

import html5_game as rules
import html5_wilds as wilds
from test_html5 import client, player, rich, rows  # noqa: F401

ROCKS = rules.STONES | {rules.REGEN_STONE}
VEINS = rules.GOLDS | {rules.REGEN_GOLD}


def born(save, kinds):
    return [row for row in save['map']['items'] if row[0] in kinds]


def beasts(save, kind=None):
    return [beast for beast in save['wild'] if kind in (None, beast[0])]


def counters(player):
    seen = {}
    player.edit(lambda save, town: seen.update(save['privateState']['html5']['stats']))
    return seen


def outside(save, x, y):
    return rules.land_id(5, x, y) not in save['map']['expansions']


def test_a_new_empire_is_surrounded_by_what_the_missions_ask_for(player):
    save = player.save()
    assert 15 <= len(born(save, ROCKS)) <= 24 and 15 <= len(born(save, VEINS)) <= 24
    assert len(born(save, rules.TREES)) >= 170
    assert Counter(beast[0] for beast in save['wild']) == {wilds.SHEEP: 7, wilds.COW: 7}, 'los caballos llegan en el nivel 11'
    wild = [row for row in save['map']['items'] if row[0] in rules.TREES | ROCKS | VEINS and outside(save, row[1], row[2])]
    spots = [tuple(row[1:3]) for row in save['map']['items']] + [tuple(beast[1:]) for beast in save['wild']]
    assert len(wild) > 200 and len(spots) == len(set(spots)), 'nada se pone encima de otra cosa'
    assert all(outside(save, *beast[1:]) for beast in save['wild'])
    for x, y in [spot for spot in spots if outside(save, *spot)]:
        assert not (7 <= x % 20 < 13 and 7 <= y % 20 < 13), 'el centro de la parcela queda libre para el cartel de «Se vende»'


def test_opening_again_changes_nothing(player):
    before = player.save()
    after = player.save()
    assert before['map']['items'] == after['map']['items'] and before['wild'] == after['wild']


def test_what_is_used_up_grows_back_but_never_in_your_land(player):
    def clear(save, town):
        town['items'] = [row for row in town['items'] if row[0] not in rules.TREES | ROCKS | VEINS]
    player.edit(clear)
    save = player.save()
    grown = born(save, rules.TREES | ROCKS | VEINS)
    assert len(grown) > 200 and all(outside(save, row[1], row[2]) for row in grown)
    player.edit(lambda save, town: town.update(expansions=list(range(1, 26))))
    before = len(born(player.save(), rules.TREES))
    player.edit(clear)
    assert not born(player.save(), rules.TREES | ROCKS | VEINS) and before, 'con todo el mapa comprado ya no crece nada'


def test_twenty_animals_a_day_at_most_and_horses_from_level_11(player, monkeypatch):
    now = [rules.timestamp_now()]
    for module in (rules, *(module for module in map(__import__, ('engine', 'html5_api')) if hasattr(module, 'timestamp_now'))):
        monkeypatch.setattr(module, 'timestamp_now', lambda: now[0])
    caught = 0
    for _ in range(6):
        for beast in beasts(player.save(), wilds.SHEEP):
            assert player.do('capture', id=beast[0], x=beast[1], y=beast[2]).status_code == 200
            caught += 1
    # Las ovejas propias cuentan: con siete o más no nace ninguna hasta que se vayan.
    assert caught == 7 and len(rows(player, wilds.SHEEP)) == 7
    for _ in range(5):
        player.edit(lambda save, town: town.update(items=[row for row in town['items'] if row[0] != wilds.SHEEP]))
        for beast in beasts(player.save(), wilds.SHEEP):
            player.do('capture', id=beast[0], x=beast[1], y=beast[2])
            caught += 1
    assert caught == 20
    now[0] += 86400
    player.edit(lambda save, town: town.update(items=[row for row in town['items'] if row[0] != wilds.SHEEP], level=11, xp=1993))
    save = player.save()
    assert len(beasts(save, wilds.SHEEP)) == 7 and len(beasts(save, wilds.HORSE)) == 6


def test_whoever_gets_close_keeps_the_animal(player):
    beast = beasts(player.save(), wilds.SHEEP)[0]
    where = {'id': beast[0], 'x': beast[1], 'y': beast[2]}
    answer = player.do('capture', **where)
    assert answer.status_code == 200, answer.data
    assert rows(player, wilds.SHEEP)[0][1:3] == beast[1:] and beast not in player.save()['wild']
    again = player.do('capture', **where)
    assert again.status_code == 409 and again.json['error'] == 'not_found', 'el mismo animal no se captura dos veces'
    assert player.do('capture', id=wilds.SHEEP, x=1, y=1).status_code == 409 and len(rows(player, wilds.SHEEP)) == 1
    other = beasts(player.save(), wilds.COW)[0]
    player.edit(lambda save, town: town.update(items=[row for row in town['items'] if not rules.is_unit(row[0])]))
    assert player.do('capture', id=other[0], x=other[1], y=other[2]).json['error'] == 'not_allowed'


def test_buying_land_keeps_the_animals_in_it(player):
    beast = beasts(player.save())[0]
    land = rules.land_id(5, *beast[1:])
    inside = [other for other in player.save()['wild'] if rules.land_id(5, *other[1:]) == land]
    player.edit(lambda save, town: town['expansions'].append(land))
    save = player.save()
    assert all(other not in save['wild'] for other in inside)
    assert sum(row[0] in (wilds.SHEEP, wilds.COW) for row in save['map']['items']) == len(inside)


@pytest.mark.parametrize('animal, ranch, other', [(wilds.SHEEP, 11, 12), (wilds.COW, 12, 11), (wilds.BOAR, 340, 11)])
def test_each_animal_lives_and_works_in_its_ranch(player, animal, ranch, other):
    def farm(save, town):
        rich(save, town)
        town['items'] = [row for row in town['items'] if row[0] == 26] + [[animal, 42, 42, 0, 0, 0, [], {}]]
    player.edit(farm)
    for building, x in ((ranch, 45), (other, 50)):
        answer = player.do('buy', id=building, x=x, y=48)
        assert answer.status_code == 200, answer.data
    enter = {'id': animal, 'x': 42, 'y': 42}
    refused = player.do('push_unit', **enter, bid=other, bx=50, by=48)
    assert refused.status_code == 409, 'cada uno en el suyo'
    answer = player.do('push_unit', **enter, bid=ranch, bx=45, by=48)
    assert answer.status_code == 200, answer.data
    home = rows(player, ranch)[0]
    assert home[6] == [animal] and home[4] > 0, 'y el rancho empieza a producir'
    assert counters(player)['push:123'] == 1
    assert player.do('pop_unit', id=ranch, x=45, y=48).status_code == 200
    assert len(rows(player, animal)) == 1


def test_rocks_can_be_cleared_only_inside_your_land(player):
    def rock(save, town):
        town['items'] += [[stone, 41, 41, 0, 0, 0, [], {}], [rules.REGEN_GOLD, 42, 41, 0, rules.timestamp_now(), 0, [], {}]]
    stone = min(rules.STONES)
    player.edit(rock)
    save = player.save()
    before = save['map']
    far = next(row for row in before['items'] if row[0] in rules.STONES | rules.GOLDS and outside(save, row[1], row[2]))
    refused = player.do('sell', id=far[0], x=far[1], y=far[2])
    assert refused.status_code == 409 and refused.json['error'] == 'not_allowed', refused.data
    for item_id, x in ((stone, 41), (rules.REGEN_GOLD, 42)):
        answer = player.do('sell', id=item_id, x=x, y=41)
        assert answer.status_code == 200, answer.data
    after = player.save()['map']
    assert (after['coins'], after['stone']) == (before['coins'], before['stone']), 'quitarlas no da nada'
    assert not [row for row in after['items'] if row[1:3] in ([41, 41], [42, 41])]
