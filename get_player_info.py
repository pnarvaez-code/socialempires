import copy
import random
from sessions import session, neighbor_session, neighbors
from engine import timestamp_now

# El curandero vudú (590) no está: lo entrena el jugador en el Salón vudú, y sería enemigo en su propia aldea.
ENEMY_PATROL_IDS = {525, 526, 527, 528, 529, 530, 531}
SPAWN_ANCHORS = [(96, 72), (10, 97), (10, 12), (96, 15)]


def _shift_map_to_pvp_arena(m):
    """Centra un mapa 9x9 (centro ~90,90) en la arena PVP 5x5 (0..99, centro 50,50)."""
    exps = m.get("expansions") or []
    is_9x9 = any(int(e) > 25 for e in exps if isinstance(e, int) or str(e).isdigit())
    items = m.get("items") or []
    built = [
        it for it in items
        if isinstance(it, list) and len(it) >= 3
        and (int(it[0]) >= 500 or int(it[0]) in (19, 26, 27, 28, 29, 196))
    ]
    if not is_9x9 and built:
        cx = sum(int(it[1]) for it in built) / len(built)
        cy = sum(int(it[2]) for it in built) / len(built)
        if cx <= 68 and cy <= 68:
            return m
    elif not is_9x9:
        return m

    dx, dy = -40, -40
    if built:
        bxs = [int(it[1]) + dx for it in built]
        bys = [int(it[2]) + dy for it in built]
        if max(bxs) > 99 and min(bxs) - (max(bxs) - 99) >= 0:
            dx -= (max(bxs) - 99)
        elif min(bxs) < 0 and max(bxs) + (-min(bxs)) <= 99:
            dx += (-min(bxs))
        if max(bys) > 99 and min(bys) - (max(bys) - 99) >= 0:
            dy -= (max(bys) - 99)
        elif min(bys) < 0 and max(bys) + (-min(bys)) <= 99:
            dy += (-min(bys))

    new_items = []
    for it in items:
        if not isinstance(it, list) or len(it) < 3:
            continue
        nx = int(it[1]) + dx
        ny = int(it[2]) + dy
        if 0 <= nx <= 99 and 0 <= ny <= 99:
            row = list(it)
            row[1] = nx
            row[2] = ny
            new_items.append(row)
    m["items"] = new_items

    new_exp = []
    for e in exps:
        try:
            t = int(e)
        except (TypeError, ValueError):
            continue
        if 1 <= t <= 81:
            c = (t - 1) % 9 - 2
            r = (t - 1) // 9 - 2
            if 0 <= c < 5 and 0 <= r < 5:
                val = r * 5 + c + 1
                if val not in new_exp:
                    new_exp.append(val)
    m["expansions"] = new_exp or [13]
    return m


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
        [525, 525, 530, 525],
        [526, 531, 531, 526],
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


def get_neighbor_info(userid, map_number, pvp_center=False):
    nv = neighbor_session(userid)
    town = copy.deepcopy(nv["maps"][map_number])
    if pvp_center:
        _shift_map_to_pvp_arena(town)
    neighbor_info = {
        "result": "ok",
        "processed_errors": 0,
        "timestamp": timestamp_now(),
        "playerInfo": nv["playerInfo"],
        "map": town,
        "privateState": nv["privateState"],
        "neighbors": neighbors(userid)
    }
    return neighbor_info
