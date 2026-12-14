"""Project a private save into the fields needed by the native assault map."""
import re
from uuid import UUID

from constants import Constant
from engine import timestamp_now
from get_game_config import get_item_from_id


PRACTICE_PREFIX = 'practice-'
MAX_BATTLE_ITEMS = 6000


def practice_id(value):
    if not isinstance(value, str) or not value.startswith(PRACTICE_PREFIX):
        return None
    identifier = value[len(PRACTICE_PREFIX):]
    try:
        return identifier if str(UUID(identifier)) == identifier else None
    except ValueError:
        return None


def _number(value, default, minimum, maximum):
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return number if minimum <= number <= maximum else default


def _battle_item(row):
    if not isinstance(row, list) or len(row) < 3:
        return None
    item_id = _number(row[0], -1, 1, 2**31 - 1)
    definition = get_item_from_id(item_id)
    x = _number(row[1], -1, 0, 99)
    y = _number(row[2], -1, 0, 99)
    if definition is None or min(x, y) < 0:
        return None
    orientation = _number(row[3], 0, 0, 3) if len(row) > 3 else 0
    width, height = int(definition['width']), int(definition['height'])
    if orientation % 2:
        width, height = height, width
    if x + 1 < width or y + 1 < height:
        return None
    level = _number(row[5], 0, 0, 100) if len(row) > 5 else 0
    units = []
    if len(row) > 6 and isinstance(row[6], list):
        for value in row[6][:100]:
            unit_id = _number(value, -1, 1, 2**31 - 1)
            unit = get_item_from_id(unit_id)
            if unit and unit.get('type') == 'u':
                units.append(unit_id)
    # The practice map has no original item attributes or collection history.
    return [item_id, x, y, orientation, 0, level, units]


def build_opponent(save, attack_id, defender_username):
    """Build the descriptor and map to be stored with this reservation."""
    if not isinstance(save, dict) or not isinstance(save.get('maps'), list) or not save['maps']:
        raise ValueError('missing opponent map')
    player_info = save.get('playerInfo')
    if not isinstance(player_info, dict):
        raise ValueError('invalid opponent player')
    map_id = _number(player_info.get('default_map'), 0, 0, len(save['maps']) - 1)
    town = save['maps'][map_id]
    if not isinstance(town, dict) or not isinstance(town.get('items'), list):
        raise ValueError('invalid opponent map')
    if len(town['items']) > MAX_BATTLE_ITEMS:
        raise ValueError('opponent map exceeds practice limit')
    expansions = town.get('expansions')
    if not isinstance(expansions, list):
        expansions = []
    raw_tiles = sorted({_number(tile, 0, 1, 81) for tile in expansions[:100]} - {0}) or [13]
    is_9x9 = any(t > 25 for t in raw_tiles)
    raw_items = town['items']
    if is_9x9:
        raw_items = [[r[0], _number(r[1], -1, 0, 179) - 40, _number(r[2], -1, 0, 179) - 40, *r[3:]]
                     for r in raw_items if isinstance(r, list) and len(r) >= 3]
        tiles = sorted({((t - 1) // 9 - 2) * 5 + ((t - 1) % 9 - 2) + 1
                        for t in raw_tiles if 2 <= (t - 1) % 9 <= 6 and 2 <= (t - 1) // 9 <= 6}) or [13]
    else:
        tiles = raw_tiles
    items = [item for row in raw_items if (item := _battle_item(row)) is not None]
    if not items:
        raise ValueError('empty opponent map')
    state = save.get('privateState')
    strategy = _number(state.get('strategy'), 8, 7, 10) if isinstance(state, dict) else 8
    race = town.get('race')
    if race not in (Constant.FACTION_HUMAN, Constant.FACTION_TROLL):
        race = Constant.FACTION_HUMAN
    skin = _number(town.get('skin'), 0, 0, 6)
    name = defender_username if re.fullmatch(r'[a-z0-9_]{3,32}', defender_username) else 'Imperio rival'
    level = _number(town.get('level'), 1, 1, 1000)
    identifier = f'{PRACTICE_PREFIX}{attack_id}'
    opponent = {
        'user_id': identifier, 'name': name, 'map': '0', 'race': race,
        'level': level, 'world_id': 0, 'pic': '/img/profile/1025.png',
    }
    snapshot = {
        'result': 'ok', 'processed_errors': 0, 'timestamp': timestamp_now(),
        'playerInfo': {'pid': identifier, 'name': name, 'map_names': [name], 'pic': opponent['pic']},
        'map': {'id': 0, 'skin': skin, 'level': level, 'race': race,
                'expansions': tiles, 'items': items, 'receivedAssists': {}},
        'privateState': {'strategy': strategy},
    }
    return opponent, snapshot
