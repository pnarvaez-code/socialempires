"""Prepara la partida de una cuenta de prueba: recursos y las dos máquinas, los edificios legendarios o un ejército. Solo base local."""
import json
import os
import sqlite3
import sys

with sqlite3.connect(os.environ['LOCAL_DATABASE_PATH'], timeout=20) as conn:
    user, payload = conn.execute('SELECT s.user_id, s.payload FROM game_saves s JOIN accounts a ON a.user_id = s.user_id WHERE a.username = ?', (sys.argv[1],)).fetchone()
    save = json.loads(payload)
    town = save['maps'][0]
    save['playerInfo']['cash'] = 1000
    town.update({kind: 10 ** 6 for kind in ('coins', 'wood', 'stone', 'food')})
    if sys.argv[2:] == ['legendarios']:
        town.update(level=60, increasedPopulation=300)
        homes = (486, 1394, 225, 1233, 1345, 1346, 1529, 416, 150, 239, 218)
        troops = (649, 684, 822, 509, 509, 509, 509, 512, 512)
        town['items'] = [row for row in town['items'] if row[0] not in (19, 20, 21)]
        town['items'] += [[item, 46 + 6 * (index % 6), 62 + 7 * (index // 6), 0, 0, 0, [], {}] for index, item in enumerate(homes)]
        town['items'] += [[unit, 44 + index, 76, 0, 0, 0, [], {}] for index, unit in enumerate(troops)]
        town['expansions'] = list(range(1, 26))
        save['privateState'].update(resurrectableUnits=[516, 516], deadHeroes={'534': 1}, potion=1, mana=60,
                                    collections={'1': [0, 1, 1, 1, 1, 1]}, stepNumber=9)
    elif sys.argv[2:] == ['templos']:
        # Los templos de Cuyo y John, con una ofrenda por entregar en cada uno.
        town['items'] = [row for row in town['items'] if row[0] == 26] + [[9510, 58, 46, 0, 0, 0, [], {}], [9511, 66, 46, 0, 0, 0, [], {}], [9512, 58, 54, 0, 0, 0, [], {}]]
        town['items'] += [[2346, 56, 60, 0, 0, 0, [], {}], [660, 60, 60, 0, 0, 0, [], {}], [2036, 64, 60, 0, 0, 0, [], {}]]
        town.update(level=60, expansions=list(range(1, 26)), increasedPopulation=300)
        save['privateState'].update(templeStep9510=list(range(11)), templeStep9511=list(range(11)), templeStep9512=list(range(11)))
    elif sys.argv[2:3] == ['ejercito']:
        town['items'] = [row for row in town['items'] if row[0] == 26]
        town['items'] += [[int(unit), 40 + 4 * (index % 8), 64 + 4 * (index // 8), 0, 0, 0, [], {}] for index, unit in enumerate(sys.argv[3].split(','))]
        town.update(expansions=list(range(1, 26)), increasedPopulation=900)
    elif sys.argv[2:] == ['fortaleza']:
        # Ayuntamiento rodeado de torres altas y, lejos, un dragón propio y un trol.
        keep = next(row for row in town['items'] if row[0] == 26)
        keep[1:3] = [50, 50]
        ring = [(x, y) for x in range(44, 54) for y in range(44, 54) if x in (44, 53) or y in (44, 53)]
        town['items'] = [keep] + [[1361, x, y, 0, 0, 0, [], {}] for x, y in ring]
        town['items'] += [[649, 70, 50, 0, 0, 0, [], {}], [529, 84, 74, 0, 0, 0, [], {}]]
        town.update(expansions=list(range(1, 26)), increasedPopulation=100)
    elif sys.argv[2:] == ['misiones']:
        # Un ejército de dragones, una mina de piedra y nivel para todas las islas.
        town['items'] = [row for row in town['items'] if row[0] == 26] + [[16, 60, 50, 0, 0, 0, [], {}]]
        town['items'] += [[649, 40 + 4 * (index % 12), 64 + 4 * (index // 12), 0, 0, 0, [], {}] for index in range(60)]
        town.update(level=45, expansions=list(range(1, 26)), increasedPopulation=900)
    else:
        town['items'] += [[1463, 58, 58, 0, 0, 0, [], {}], [373, 49, 58, 0, 0, 0, [], {}]]
    conn.execute('UPDATE game_saves SET payload = ? WHERE user_id = ?', (json.dumps(save), user))
