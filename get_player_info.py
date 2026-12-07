import random
from sessions import session, neighbor_session, neighbors
from engine import timestamp_now

ENEMY_PATROL_IDS = {525, 526, 527, 528, 529, 530, 531, 590}
SPAWN_ANCHORS = [(96, 72), (10, 97), (10, 12), (96, 15)]

def _maybe_respawn_enemies(sv, map_number, ts_now):
    if map_number != 0:
        return
    m = sv["maps"][0]
    items = m.get("items", [])
    alive = sum(1 for it in items if len(it) >= 1 and int(it[0]) in ENEMY_PATROL_IDS)
    ps = sv.setdefault("privateState", {})
    last_spawn = int(ps.get("lastEnemySpawn", 0) or 0)
    if alive > 0 or (ts_now - last_spawn) < 3600:
        return
    occupied = {(int(it[1]), int(it[2])) for it in items if len(it) >= 3}
    squads = [
        [525, 525, 530, 590],
        [526, 531, 531, 590],
    ]
    anchors = random.sample(SPAWN_ANCHORS, 2)
    spawned = 0
    for (ax, ay), units in zip(anchors, squads):
        for idx, uid in enumerate(units):
            x = ax + (idx % 2)
            y = ay + (idx // 2)
            if (x, y) not in occupied:
                items.append([uid, x, y, 0, ts_now, 0])
                occupied.add((x, y))
                spawned += 1
    if spawned > 0:
        ps["lastEnemySpawn"] = ts_now

def get_player_info(USERID, map_number=0):
    ts_now = timestamp_now()
    sv = session(USERID)
    sv["playerInfo"]["last_logged_in"] = ts_now
    _maybe_respawn_enemies(sv, map_number, ts_now)
    player_info = {
        "result": "ok",
        "processed_errors": 0,
        "timestamp": ts_now,
        "playerInfo": sv["playerInfo"],
        "map": sv["maps"][map_number],
        "privateState": sv["privateState"],
        "neighbors": neighbors(USERID)
    }
    return player_info

def get_neighbor_info(userid, map_number):
    neighbor_info = {
        "result": "ok",
        "processed_errors": 0,
        "timestamp": timestamp_now(),
        "playerInfo": neighbor_session(userid)["playerInfo"],
        "map": neighbor_session(userid)["maps"][map_number],
        "privateState": neighbor_session(userid)["privateState"],
        "neighbors": neighbors(userid)
    }
    return neighbor_info
