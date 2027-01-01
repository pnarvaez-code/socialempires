import builtins
import json
import os
import random
from flask import g

from sessions import session, save_session, enforce_test_cash, public_neighbors
from get_game_config import get_game_config, get_level_from_xp, get_name_from_item_id, get_attribute_from_mission_id, get_xp_from_level, get_attribute_from_item_id, get_item_from_subcat_functional
from constants import Constant
from engine import apply_cost, apply_collect, apply_collect_xp, timestamp_now


def _command_log(*args, **kwargs):
    """Keep per-action stdout logging opt-in to avoid filling small host logs."""
    if os.environ.get('SOCIAL_EMPIRES_COMMAND_LOG', '').lower() in ('1', 'true', 'yes'):
        builtins.print(*args, **kwargs)


# Existing handlers use print for diagnostics; route those traces through the opt-in gate.
print = _command_log

def get_strategy_type(id):
    if id == 8:
        return "Defensive"
    if id == 9:
        return "Mid Defensive"
    if id == 7:
        return "Mid Aggressive"
    if id == 10:
        return "Aggressive"
    return "Unknown Strategy"

def _to_int(val):
    return int(round(float(val)))

TOWN_HALL_IDS = {26, 139, 140, 141, 289, 321, 322, 50001, 50007, 50015, 50018, 50019}


def is_unit_id(item_id):
    return get_attribute_from_item_id(item_id, "type") == "u"


def find_item(items, x, y, item_id=None, max_dist=0):
    """Match a map item; tolerates strings, floats, and small movement drift."""
    try:
        tx, ty = _to_int(x), _to_int(y)
        tid = _to_int(item_id) if item_id is not None else None
    except (TypeError, ValueError):
        return None
    best = None
    best_dist = None
    for item in items:
        try:
            iid = _to_int(item[0])
            ix, iy = _to_int(item[1]), _to_int(item[2])
        except (TypeError, ValueError, IndexError):
            continue
        if tid is not None and iid != tid:
            continue
        dist = abs(ix - tx) + abs(iy - ty)
        if dist == 0:
            return item
        if max_dist > 0 and dist <= max_dist and (best_dist is None or dist < best_dist):
            best = item
            best_dist = dist
    return best

def _sync_map_units_from_client(save, town_id, items_data):
    if not isinstance(items_data, list):
        return
    m = save["maps"][town_id]
    cur_items = m.get("items", [])
    existing_keys = set()
    for it in cur_items:
        if len(it) >= 3:
            try:
                existing_keys.add((_to_int(it[0]), _to_int(it[1]), _to_int(it[2])))
            except Exception:
                pass
    ts_now = timestamp_now()
    for entry in items_data:
        try:
            if isinstance(entry, dict):
                uid = _to_int(entry.get("id", entry.get("item_id")))
                ux = _to_int(entry.get("x", entry.get("pos_x")))
                uy = _to_int(entry.get("y", entry.get("pos_y")))
                utype = str(entry.get("type", "u"))
            elif isinstance(entry, (list, tuple)) and len(entry) >= 3:
                uid = _to_int(entry[0])
                ux = _to_int(entry[1])
                uy = _to_int(entry[2])
                utype = str(entry[3]) if len(entry) > 3 else "u"
            else:
                continue
        except Exception:
            continue
        if utype != "u" and uid < 500:
            continue
        matched = find_item(cur_items, ux, uy, uid, max_dist=35)
        if matched is None:
            cands = [it for it in cur_items if len(it) >= 3 and _to_int(it[0]) == uid]
            if len(cands) == 1:
                matched = cands[0]
        if matched is not None:
            matched[1] = ux
            matched[2] = uy
        elif (uid, ux, uy) not in existing_keys:
            cur_items.append([uid, ux, uy, 0, ts_now, 0])
            existing_keys.add((uid, ux, uy))
        for it in cur_items:
            if len(it) >= 7 and isinstance(it[6], list):
                for idx_u in range(len(it[6]) - 1, -1, -1):
                    try:
                        if _to_int(it[6][idx_u]) == uid:
                            it[6].pop(idx_u)
                            break
                    except Exception:
                        pass

def _ensure_unit_outside_garrison(save, town_id, unit_id, x, y):
    try:
        uid = _to_int(unit_id)
        ux = _to_int(x)
        uy = _to_int(y)
        tid = int(town_id)
    except Exception:
        return
    if uid <= 0 or tid < 0 or tid >= len(save.get("maps", [])):
        return
    m = save["maps"][tid]
    items = m.setdefault("items", [])
    for it in items:
        if len(it) >= 7 and isinstance(it[6], list):
            for idx_u in range(len(it[6]) - 1, -1, -1):
                try:
                    if _to_int(it[6][idx_u]) == uid:
                        it[6].pop(idx_u)
                except Exception:
                    pass
    ts_now = timestamp_now()
    existing = find_item(items, ux, uy, uid, max_dist=60)
    if existing is None:
        cands = [it for it in items if len(it) >= 3 and _to_int(it[0]) == uid]
        if cands:
            # Preferir la instancia mas reciente o cercana a los bordes si hay varias
            existing = cands[-1]
    if existing is not None:
        existing[1] = ux
        existing[2] = uy
        if len(existing) >= 5:
            existing[4] = ts_now
    else:
        items.append([uid, ux, uy, 0, ts_now, 0])

def _force_unit_pos(save, town_id, unit_id, x, y):
    try:
        uid = _to_int(unit_id)
        ux = _to_int(x)
        uy = _to_int(y)
        tid = int(town_id)
    except Exception:
        return
    if uid <= 0 or tid < 0 or tid >= len(save.get("maps", [])):
        return
    m = save["maps"][tid]
    items = m.setdefault("items", [])
    for it in items:
        if len(it) >= 7 and isinstance(it[6], list):
            for idx_u in range(len(it[6]) - 1, -1, -1):
                try:
                    if _to_int(it[6][idx_u]) == uid:
                        it[6].pop(idx_u)
                except Exception:
                    pass
    ts_now = timestamp_now()
    existing = find_item(items, ux, uy, uid, max_dist=80)
    if existing is None:
        cands = [it for it in items if len(it) >= 3 and _to_int(it[0]) == uid]
        if cands:
            existing = cands[-1]
    if existing is not None:
        existing[1] = ux
        existing[2] = uy
        if len(existing) >= 5:
            existing[4] = ts_now
    else:
        items.append([uid, ux, uy, 0, ts_now, 0])

def _sync_weather_state(save, town_id, weather_val):
    try:
        tid = int(town_id)
    except Exception:
        tid = 0
    if 0 <= tid < len(save.get("maps", [])):
        save["maps"][tid]["weather"] = weather_val
    ps = save.setdefault("privateState", {})
    ps["weather"] = weather_val
    ps["currentWeather"] = weather_val

TREE_RESOURCE_IDS = {19, 20, 21}

def _collect_nearby_trees(save, town_id, cx, cy, radius=4):
    try:
        tid = int(town_id)
        tx = _to_int(cx)
        ty = _to_int(cy)
        rad = int(radius)
    except Exception:
        return
    if tid < 0 or tid >= len(save.get("maps", [])):
        return
    m = save["maps"][tid]
    items = m.get("items", [])
    removed_any = False
    for it in list(items):
        try:
            if len(it) < 3:
                continue
            iid = _to_int(it[0])
            ix = _to_int(it[1])
            iy = _to_int(it[2])
        except Exception:
            continue
        if iid in TREE_RESOURCE_IDS and max(abs(ix - tx), abs(iy - ty)) <= rad:
            try:
                apply_collect_xp(m, iid)
            except Exception:
                pass
            try:
                items.remove(it)
                removed_any = True
            except ValueError:
                pass
    if removed_any:
        m["wood"] = _to_int(m.get("wood", 0)) + 5

def command(USERID, data):
    timestamp = data["ts"]
    first_number = data["first_number"]
    accessToken = data["accessToken"]
    tries = data["tries"]
    publishActions = data["publishActions"]
    commands = data["commands"]
    
    for i, comm in enumerate(commands):
        cmd = comm["cmd"]
        args = comm["args"]
        enforce_test_cash(session(USERID))
        current = session(USERID)
        cash_before = current['playerInfo']['cash']
        do_command(USERID, cmd, args)
        if current['playerInfo']['cash'] != cash_before:
            g.cash_changed = True
    save_session(USERID) # Save session

def do_command(USERID, cmd, args):
    save = session(USERID)
    cmd_str = str(cmd).lower()
    if "weather" in cmd_str:
        w_val = args[0] if len(args) > 0 else "autumn"
        t_id = args[1] if len(args) > 1 and str(args[1]).isdigit() else 0
        _sync_weather_state(save, t_id, w_val)
    if any(k in cmd_str for k in ("pop_unit", "place_stored", "place_warehouse", "place_gift")) and len(args) >= 6:
        try:
            uid_c = _to_int(args[3])
            ux_c = _to_int(args[4])
            uy_c = _to_int(args[5])
            tid_c = int(args[2]) if str(args[2]).isdigit() else 0
            _force_unit_pos(save, tid_c, uid_c, ux_c, uy_c)
        except Exception:
            pass
    elif cmd_str == "move" and len(args) >= 5:
        try:
            uid_c = _to_int(args[2])
            ux_c = _to_int(args[3])
            uy_c = _to_int(args[4])
            tid_c = int(args[6]) if len(args) > 6 and str(args[6]).isdigit() else 0
            _force_unit_pos(save, tid_c, uid_c, ux_c, uy_c)
        except Exception:
            pass
    print (" [+] COMMAND: ", cmd, "(", args, ") -> ", sep='', end='')

    if cmd == Constant.CMD_GAME_STATUS:
        print(*args)
        for arg in args:
            if isinstance(arg, dict):
                for k in ("items", "units", "map_items"):
                    if isinstance(arg.get(k), list):
                        _sync_map_units_from_client(save, 0, arg[k])

    elif cmd == Constant.CMD_BUY:
        id = args[0]
        x = args[1]
        y = args[2]
        frame = args[3] # TODO ??
        town_id = args[4]
        bool_dont_modify_resources = bool(args[5]) # 1 if the game "buys" for you, so does not substract whatever the item cost is.
        price_multiplier = args[6]
        type = args[7]
        print("Add", str(get_name_from_item_id(id)), "at", f"({x},{y})")
        collected_at_timestamp = timestamp_now()
        level = 0 # TODO 
        orientation = 0
        map = save["maps"][town_id]
        if not bool_dont_modify_resources:
            apply_cost(save["playerInfo"], map, id, price_multiplier)
            xp = int(get_attribute_from_item_id(id, "xp"))
            map["xp"] = map["xp"] + xp
        map["items"] += [[id, x, y, orientation, collected_at_timestamp, level]]
    
    elif cmd == Constant.CMD_BUY_UNIT_WITH_CASH:
        unit_id, x, y, frame, town_id = [int(value) for value in args[:5]]
        if get_attribute_from_item_id(unit_id, 'type') != 'u':
            raise ValueError('cash training requires a unit')
        cost = int(get_attribute_from_item_id(unit_id, 'cost_unit_cash') or 0)
        town = save['maps'][town_id]
        save['playerInfo']['cash'] = max(0, save['playerInfo']['cash'] - cost)
        town['xp'] += int(get_attribute_from_item_id(unit_id, 'xp') or 0)
        town['items'].append([unit_id, x, y, 0, timestamp_now(), 0, [], {}])

    elif cmd == Constant.CMD_BUY_STORED_ITEM_CASH:
        town_id, unit_id, price = [int(value) for value in args[:3]]
        if get_attribute_from_item_id(unit_id, 'type') != 'u' or price < 0:
            raise ValueError('invalid stored unit purchase')
        gifts = save['privateState']['gifts']
        if len(gifts) <= unit_id:
            gifts.extend([0] * (unit_id - len(gifts) + 1))
        gifts[unit_id] += 1
        save['playerInfo']['cash'] = max(0, save['playerInfo']['cash'] - price)
        bu = save['privateState'].setdefault('boughtUnits', [])
        if isinstance(bu, list) and unit_id not in bu:
            bu.append(unit_id)

    elif cmd == Constant.CMD_UNIT_COLLECTION_COMPLETED:
        cat_id = int(args[0])
        cc = save['privateState'].setdefault('unitCollectionsCompleted', [])
        if not isinstance(cc, list):
            cc = []
            save['privateState']['unitCollectionsCompleted'] = cc
        if cat_id not in cc:
            cc.append(cat_id)
            save['playerInfo']['cash'] = int(save['playerInfo'].get('cash', 0)) + 1

    elif cmd == Constant.CMD_UNIT_COLLECTION_REMOVE:
        cat_id = int(args[0])
        cc = save['privateState'].get('unitCollectionsCompleted', [])
        if isinstance(cc, list) and cat_id in cc:
            cc.remove(cat_id)

    elif cmd == Constant.CMD_BUY_OFFER_PACK:
        # Flash places the awarded building in the store immediately, then
        # sends this command. Persist that inventory change so a reload cannot
        # discard the purchased pack.
        item_id = int(args[2]) if len(args) > 2 else None
        if item_id is not None and item_id >= 0:
            gifts = save['privateState']['gifts']
            if len(gifts) <= item_id:
                gifts.extend([0] * (item_id - len(gifts) + 1))
            gifts[item_id] += 1

    elif cmd == Constant.CMD_BUY_SUPER_OFFER_PACK:
        # Super packs send the concrete item ids selected by Flash. Store each
        # award as inventory; the client will place it later with CMD_BUY.
        if len(args) < 4:
            raise ValueError('invalid super offer pack')
        item_ids = [int(value) for value in str(args[2]).split(',') if str(value).strip()]
        if not item_ids or len(item_ids) > 100:
            raise ValueError('invalid super offer items')
        gifts = save['privateState']['gifts']
        for item_id in item_ids:
            if item_id < 0:
                raise ValueError('invalid super offer item')
            if len(gifts) <= item_id:
                gifts.extend([0] * (item_id - len(gifts) + 1))
            gifts[item_id] += 1
        cash_used = max(0, int(args[3]))
        save['playerInfo']['cash'] = max(0, save['playerInfo']['cash'] - cash_used)

    elif cmd == Constant.CMD_COMPLETE_TUTORIAL:
        tutorial_step = int(args[0])
        if not 0 <= tutorial_step <= 45:
            raise ValueError('invalid tutorial step')
        save['playerInfo']['tutorial_step'] = max(save['playerInfo'].get('tutorial_step', 0), tutorial_step)
        print("Tutorial step", tutorial_step, "reached.")
        if tutorial_step >= 31: # 31 is Dragon choosing. After that, you have some freedom. There's at least until step 45.
            print("Tutorial COMPLETED!")
            save["playerInfo"]["completed_tutorial"] = 1
            save["privateState"]["dragonNestActive"] = 1 
    
    elif cmd == Constant.CMD_MOVE:
        ix, iy, id = (_to_int(args[0]), _to_int(args[1]), _to_int(args[2]))
        newx, newy = (_to_int(args[3]), _to_int(args[4]))
        frame = args[5]
        town_id = int(args[6])
        reason = args[7]
        print("Move", str(get_name_from_item_id(id)), "from", f"({ix},{iy})", "to", f"({newx},{newy})")
        _ensure_unit_outside_garrison(save, town_id, id, newx, newy)
    elif cmd == Constant.CMD_COLLECT:
        x = args[0]
        y = args[1]
        town_id = args[2]
        id = args[3]
        num_units_contained_when_harvested = args[4]#TODO does this affect multiplier?
        resource_multiplier = args[5]
        cash_to_substract = args[6]
        print("Collect", str(get_name_from_item_id(id)))
        map = save["maps"][town_id]
        apply_collect(save["playerInfo"], map, id, resource_multiplier)
        if _to_int(id) in {19, 20, 21}:
            _collect_nearby_trees(save, town_id, x, y, radius=4)
        save["playerInfo"]["cash"] = max(save["playerInfo"]["cash"] - cash_to_substract, 0)
    
    elif cmd == Constant.CMD_SELL:
        x = args[0]
        y = args[1]
        id = args[2]
        town_id = args[3]
        bool_dont_modify_resources = args[4]
        reason = args[5]
        print("Remove", str(get_name_from_item_id(id)), "from", f"({x},{y}). Reason: {reason}")
        # El ayuntamiento solo se quita al mejorarlo: el cliente manda enseguida el nuevo.
        if int(id) in TOWN_HALL_IDS and str(reason) != "UPGR":
            print("Protected Town Hall:", id)
            return
        map = save["maps"][town_id]
        item = find_item(map["items"], x, y, id, max_dist=40 if str(reason) == "KILL" and is_unit_id(id) else 2)
        if item is not None:
            map["items"].remove(item)
        if not bool_dont_modify_resources:
            price_multiplier = -0.05
            if get_attribute_from_item_id(id, "cost_type") != "c":
                apply_cost(save["playerInfo"], save["maps"][town_id], id, price_multiplier)
        if reason == 'KILL':
            pass # TODO : add to graveyard
    
    elif cmd == Constant.CMD_KILL:
        x = args[0]
        y = args[1]
        id = args[2]
        town_id = args[3]
        type = args[4]
        print("Kill", str(get_name_from_item_id(id)), "from", f"({x},{y}).")
        # Al atacar otro pueblo llegan las bajas del rival: sin esto borraban el ayuntamiento y los edificios propios.
        if int(id) in TOWN_HALL_IDS:
            print("Protected Town Hall:", id)
            return
        map = save["maps"][town_id]
        item = find_item(map["items"], x, y, id, max_dist=40 if is_unit_id(id) else 0)
        if item is not None:
            apply_collect_xp(map, id)
            map["items"].remove(item)
    
    elif cmd == Constant.CMD_COMPLETE_MISSION:
        mission_id = args[0]
        skipped_with_cash = bool(args[1])
        print("Complete mission", mission_id, ":", str(get_attribute_from_mission_id(mission_id, "title")))
        if skipped_with_cash:
            cash_to_substract = 0 # TODO 
            save["playerInfo"]["cash"] = max(save["playerInfo"]["cash"] - cash_to_substract, 0)
        save["privateState"]["completedMissions"] += [mission_id]
    
    elif cmd == Constant.CMD_REWARD_MISSION:
        town_id = args[0]
        mission_id = args[1]
        print("Reward mission", mission_id, ":", str(get_attribute_from_mission_id(mission_id, "title")))
        reward = int(get_attribute_from_mission_id(mission_id, "reward")) # gold
        save["maps"][town_id]["coins"] += reward   
        save["privateState"]["rewardedMissions"] += [mission_id]
    
    elif cmd == Constant.CMD_PUSH_UNIT:
        unit_x = args[0]
        unit_y = args[1]
        unit_id = args[2]
        b_x = args[3]
        b_y = args[4]
        town_id = args[5]
        print("Push", str(get_name_from_item_id(unit_id)), "to", f"({b_x},{b_y}).")
        map = save["maps"][town_id]
        # Unit into building
        building = find_item(map["items"], b_x, b_y)
        if building is not None:
            if len(building) < 7:
                building += [[]]
            building[6] += [int(unit_id)]
        # Remove unit (fallback a la unidad mas cercana con mismo unit_id si camino)
        unit = find_item(map["items"], unit_x, unit_y, unit_id)
        if unit is None:
            uid_int, ux, uy = int(unit_id), int(unit_x), int(unit_y)
            cands = [it for it in map["items"] if len(it) >= 3 and int(it[0]) == uid_int]
            if cands:
                unit = min(cands, key=lambda it: abs(int(it[1]) - ux) + abs(int(it[2]) - uy))
        if unit is not None:
            map["items"].remove(unit)
    
    elif cmd == Constant.CMD_POP_UNIT:
        b_x = _to_int(args[0])
        b_y = _to_int(args[1])
        town_id = int(args[2])
        unit_id = _to_int(args[3])
        place_popped_unit = len(args) > 5
        if place_popped_unit:
            unit_x = _to_int(args[4])
            unit_y = _to_int(args[5])
            unit_frame = args[6] if len(args) > 6 else 0
        print("Pop", str(get_name_from_item_id(unit_id)), "from", f"({b_x},{b_y}).")
        map = save["maps"][town_id]
        building = find_item(map["items"], b_x, b_y, max_dist=15)
        if building is None:
            for it in map["items"]:
                if len(it) >= 7 and isinstance(it[6], list) and any(_to_int(u) == unit_id for u in it[6]):
                    building = it
                    break
        if building is not None and len(building) >= 7 and isinstance(building[6], list):
            for idx_u, u in enumerate(building[6]):
                if _to_int(u) == unit_id:
                    building[6].pop(idx_u)
                    break
        if place_popped_unit:
            collected_at_timestamp = timestamp_now()
            map["items"].append([unit_id, unit_x, unit_y, 0, collected_at_timestamp, 0])
    
    elif cmd == Constant.CMD_RT_LEVEL_UP:
        new_level = args[0]
        print("Level Up!:", new_level)
        map = save["maps"][0] # TODO : xp must be general, since theres no given town_id
        map["level"] = args[0]
        current_xp = map["xp"]
        min_expected_xp = get_xp_from_level(max(0, new_level - 1))
        map["xp"] = max(min_expected_xp, current_xp) # try to fix problems with not counting XP... by keeping up with client-side level counting

    elif cmd == Constant.CMD_RT_PUBLISH_SCORE:
        new_xp = args[0]
        print("xp set to", new_xp)
        map = save["maps"][0] # TODO : xp must be general, since theres no given town_id
        map["xp"] = new_xp
        map["level"] = get_level_from_xp(new_xp)

    elif cmd == Constant.CMD_EXPAND:
        land_id = args[0]
        resource = args[1]
        town_id = int(args[2])
        print("Expansion", land_id, "purchased")
        map = save["maps"][town_id]
        if land_id in map["expansions"]:
            return
        # Substract resources
        expansion_prices = get_game_config()["expansion_prices"]
        exp = expansion_prices[min(max(len(map["expansions"]) - 1, 0), len(expansion_prices) - 1)]
        if resource == "gold":
            to_substract = exp["coins"]
            save["maps"][town_id]["coins"] = max(save["maps"][town_id]["coins"] - to_substract, 0)
        elif resource == "cash":
            to_substract = exp["cash"]
            save["playerInfo"]["cash"] = max(save["playerInfo"]["cash"] - to_substract, 0)
        # Add expansion
        map["expansions"].append(land_id)

    elif cmd == Constant.CMD_NAME_MAP:
        town_id =int(args[0])
        new_name = args[1]
        print(f"Map name changed to '{new_name}'.")
        save["playerInfo"]["map_names"][town_id] = new_name

    elif cmd == Constant.CMD_EXCHANGE_CASH:
        town_id = args[0]
        print("Exchange cash -> coins.")
        save["playerInfo"]["cash"] = max(save["playerInfo"]["cash"] - 5, 0)#maybe make function for editing resources
        save["maps"][town_id]["coins"] += 2500

    elif cmd == Constant.CMD_STORE_ITEM:
        x = args[0]
        y = args[1]
        town_id = int(args[2])
        item_id = int(args[3])
        if item_id in TOWN_HALL_IDS:
            print("Protected Town Hall:", item_id)
            return
        print("Store", str(get_name_from_item_id(item_id)), "from", f"({x},{y})")
        map = save["maps"][town_id]
        item = find_item(map["items"], x, y, item_id)
        if item is None:
            ix, iy = int(x), int(y)
            cands = [it for it in map["items"] if len(it) >= 3 and int(it[0]) == item_id]
            if cands:
                item = min(cands, key=lambda it: abs(int(it[1]) - ix) + abs(int(it[2]) - iy))
        if item is not None:
            map["items"].remove(item)
        length = len(save["privateState"]["gifts"])
        if length <= item_id:
            for i in range(item_id - length + 1):
                save["privateState"]["gifts"].append(0)
        save["privateState"]["gifts"][item_id] += 1

    elif cmd == Constant.CMD_PLACE_GIFT:
        item_id = int(args[0])
        x = int(args[1])
        y = int(args[2])
        town_id = int(args[3]) if len(args) > 3 else 0
        print("Add", str(get_name_from_item_id(item_id)), "at", f"({x},{y})", flush=True)
        items = save["maps"][town_id]["items"]
        items.append([item_id, x, y, 0, timestamp_now(), 0])
        gifts = save["privateState"].setdefault("gifts", [])
        if item_id < len(gifts) and gifts[item_id] > 0:
            gifts[item_id] -= 1
            while gifts and gifts[-1] == 0:
                gifts.pop()

    elif cmd == Constant.CMD_SELL_GIFT:
        item_id = args[0]
        town_id = args[1]
        print("Gift", str(get_name_from_item_id(item_id)), "sold on town:",town_id)
        gifts = save["privateState"]["gifts"]
        gifts[item_id] -= 1
        if gifts[item_id] == 0: #removes excess zeros at end if necessary
            while(len(gifts) != 0 and gifts[-1] == 0):
                gifts.pop()
        price_multiplier = -0.05
        if get_attribute_from_item_id(item_id, "cost_type") != "c":
            apply_cost(save["playerInfo"], save["maps"][town_id], item_id, price_multiplier)
    
    elif cmd == Constant.CMD_ACTIVATE_DRAGON:
        currency = args[0]
        print("Dragon nest activated.")
        if currency == 'c':
            save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"] - 50), 0)
        elif currency == 'g':
            map = save["maps"]
            map[0]["coins"] = max(int(map[0]["coins"] - 100000), 0)
        save["privateState"]["dragonNestActive"] = 1
        save["privateState"]["timeStampTakeCare"] = -1 # remove timer if any
    
    elif cmd == Constant.CMD_DESACTIVATE_DRAGON:
        print("Dragon nest deactivated.")
        pState = save["privateState"]
        pState["dragonNestActive"] = 0
        # reset step and dragon numbers
        pState["stepNumber"] = 0
        pState["dragonNumber"] = 0
        pState["timeStampTakeCare"] = -1 # remove timer if any

    elif cmd == Constant.CMD_NEXT_DRAGON_STEP:
        unknown = args[0]
        print("Dragon step increased.")
        pState = save["privateState"]
        pState["stepNumber"] += 1
        pState["timeStampTakeCare"] = timestamp_now()

    elif cmd == Constant.CMD_NEXT_DRAGON:
        print("Dragon step reset and dragonNumber increased.")
        pState = save["privateState"]
        pState["stepNumber"] = 0
        pState["dragonNumber"] += 1
        pState["timeStampTakeCare"] = -1 # remove timer

    elif cmd == Constant.CMD_DRAGON_BUY_STEP_CASH:
        price = args[0]
        print("Buy dragon step with cash.")
        save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"] - price), 0)
        save["privateState"]["timeStampTakeCare"] = -1 # remove timer

    elif cmd == Constant.CMD_RIDER_BUY_STEP_CASH:
        price = args[0]
        print("Buy rider step with cash.")
        save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"] - price), 0)
        save["privateState"]["riderTimeStamp"] = -1 # remove timer

    elif cmd == Constant.CMD_NEXT_RIDER_STEP:
        print("Rider step increased.")
        pState = save["privateState"]
        pState["riderStepNumber"] += 1
        pState["riderTimeStamp"] = timestamp_now()
    
    elif cmd == Constant.CMD_SELECT_RIDER:
        number = int(args[0])
        pState = save["privateState"]
        if number == 1 or number == 2 or number == 3:
            pState["riderNumber"] = number
            print("Rider", number, "Selected.")
        else:
            pState["riderNumber"] = 0
            pState["riderStepNumber"] = 0
            pState["riderTimeStamp"] = -1 # remove timer
            print("Rider reset.")
    
    elif cmd == Constant.CMD_ORIENT:
        x = args[0]
        y = args[1]
        new_orientation = args[2]
        town_id = args[3]
        print("Item at", f"({x},{y})", "changed to orientation", new_orientation)
        map = save["maps"][town_id]
        item = find_item(map["items"], x, y)
        if item is not None:
            item[3] = new_orientation
    
    elif cmd == Constant.CMD_MONSTER_BUY_STEP_CASH:
        price = args[0]
        print("Buy monster step with cash.")
        save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"] - price), 0)
        save["privateState"]["timeStampTakeCareMonster"] = -1 # remove timer
    
    elif cmd == Constant.CMD_ACTIVATE_MONSTER:
        currency = args[0]
        print("Monster nest activated.")
        if currency == 'c':
            save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"] - 50), 0)
        elif currency == 'g':
            map = save["maps"]
            map[0]["coins"] = max(int(map[0]["coins"] - 100000), 0)
        save["privateState"]["monsterNestActive"] = 1
        save["privateState"]["timeStampTakeCareMonster"] = -1 # remove timer if any
    
    elif cmd == Constant.CMD_DESACTIVATE_MONSTER: # cmd called too late
        print("Monster nest deactivated.")
        pState = save["privateState"]
        pState["monsterNestActive"] = 0
        pState["stepMonsterNumber"] = 0
        pState["monsterNumber"] = 0
        pState["timeStampTakeCareMonster"] = -1 # remove timer if any


    elif cmd == Constant.CMD_NEXT_MONSTER_STEP:
        print("Monster Step increased.")
        pState = save["privateState"]
        pState["stepMonsterNumber"] += 1
        pState["timeStampTakeCareMonster"] = timestamp_now()

    elif cmd == Constant.CMD_NEXT_MONSTER:
        print("Monster Step reset and Monster Number increased.")
        pState = save["privateState"]
        pState["stepMonsterNumber"] = 0
        pState["monsterNumber"] += 1
        pState["timeStampTakeCareMonster"] = -1 # remove timer

    elif cmd == Constant.CMD_WIN_BONUS:
        coins = args[0]
        town_id = args[1]
        hero = args[2]
        claimId = args[3]
        cash = args[4]

        print("Claiming Win Bonus")
        map = save["maps"][town_id]

        if cash != 0:
            save["playerInfo"]["cash"] = save["playerInfo"]["cash"] + cash
            print("Added " + str(cash) + " Cash to players balance")

        if coins != 0:
            map["coins"] = map["coins"] + coins
            print("Added " + str(coins) + " Gold to players balance")

        if hero != 0:
            length = len(save["privateState"]["gifts"])
            if length <= hero:
                for i in range(hero - length + 1):
                    save["privateState"]["gifts"].append(0)
            save["privateState"]["gifts"][hero] += 1
            print("Added Hero ID=" + str(hero))

        pState = save["privateState"]
        pState["bonusNextId"] = claimId + 1
        pState["timestampLastBonus"] = timestamp_now()

    elif cmd == Constant.CMD_ADMIN_ADD_ANIMAL:
        subcatFunc = str(args[0])
        toBeAdded = int(args[1])
        print("Added", toBeAdded, get_item_from_subcat_functional(subcatFunc)["name"])

        # TODO
        oAnimals: dict = save["privateState"]["arrayAnimals"]
        oAnimals[subcatFunc] = toBeAdded + (oAnimals[subcatFunc] if subcatFunc in oAnimals else 0)
    
    elif cmd == Constant.CMD_PUT_GRAVEYARD:
        unit_id = int(args[0])
        print("Put in graveyard:", str(get_name_from_item_id(unit_id)))
        res_list = save["privateState"].setdefault("resurrectableUnits", [])
        cap = int(save["privateState"].get("graveyardCapacity", 10))
        if len(res_list) < cap:
            res_list.append(unit_id)

    elif cmd == Constant.CMD_BUY_GRAVEYARD_CAPACITY:
        print("Buy graveyard capacity")
        gc_cfg = get_game_config()["globals"]["GRAVEYARD_CAPACITY"]
        max_cap = int(get_game_config()["globals"].get("GRAVEYARD_MAX_CAPACITY", 100))
        amount = int(gc_cfg["amount"])
        price_cash = int(gc_cfg["price"]["c"])
        cur_cap = int(save["privateState"].get("graveyardCapacity", 10))
        if cur_cap < max_cap:
            save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"] - price_cash), 0)
            save["privateState"]["graveyardCapacity"] = min(cur_cap + amount, max_cap)

    elif cmd == Constant.CMD_RESET_POTIONS_RECEIVED:
        save["privateState"]["potionsReceived"] = 0

    elif cmd == Constant.CMD_GRAVEYARD_BUY_POTIONS:
        # no args
        print("Graveyard buy potion")
        # info from config
        graveyard_potions = get_game_config()["globals"]["GRAVEYARD_POTIONS"]
        amount = graveyard_potions["amount"]
        price_cash = graveyard_potions["price"]["c"]
        # pay
        save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"] - price_cash), 0)
        # add potion
        save["privateState"]["potion"] += amount

    elif cmd == Constant.CMD_RESURRECT_HERO:
        unit_id = args[0]
        x = args[1]
        y = args[2]
        town_id = int(args[3])
        bool_used_potion = len(args) > 4 and str(args[4]) == '1'
        print("Resurrect", str(get_name_from_item_id(unit_id)), "from graveyard")
        # pay
        if bool_used_potion:
            quantity = 1
            save["privateState"]["potion"] = max(int(save["privateState"]["potion"] - quantity), 0)
        else:
            pass # TODO 
        # Remove from graveyard list
        res_list = save["privateState"].setdefault("resurrectableUnits", [])
        uid_int = int(unit_id)
        if uid_int in res_list:
            res_list.remove(uid_int)
        elif str(uid_int) in res_list:
            res_list.remove(str(uid_int))
        # Place unit
        collected_at_timestamp = timestamp_now()
        level = 0 # TODO 
        orientation = 0
        save["maps"][town_id]["items"].append([int(unit_id), x, y, orientation, collected_at_timestamp, level])

    elif cmd == Constant.CMD_SET_STRATEGY:
        strategy_type = int(args[0])
        if strategy_type not in (7, 8, 9, 10):
            raise ValueError('invalid defensive strategy')
        type_name = get_strategy_type(strategy_type)
        save["privateState"]["strategy"] = strategy_type
        print(f"Set defense strategy type to {type_name}")

    elif cmd == Constant.CMD_SET_HELP_MAP:
        help_id = str(args[0])
        if not 1 <= len(help_id) <= 64:
            raise ValueError('invalid help identifier')
        seen = save['privateState'].setdefault('helpMap', [])
        if help_id not in seen:
            seen.append(help_id)
        del seen[:-100]

    elif cmd == Constant.CMD_RESET_ISLAND_CHANGE:
        save['privateState']['worldChange'] = 0

    elif cmd == Constant.CMD_RESET_POSITION_UNIVERSE:
        save['maps'][int(save['playerInfo']['default_map'])]['universAttackWin'] = []

    elif cmd == Constant.CMD_SET_ATTACK_TEAM:
        from collections import Counter
        team_name = str(args[0])
        team = json.loads(args[1])
        if team_name not in ('quest', 'tournament') or not isinstance(team, list) or len(team) > 100:
            raise ValueError('invalid team')
        available = Counter()
        for town in save['maps']:
            for item in town['items']:
                if get_attribute_from_item_id(item[0], 'type') == 'u':
                    available[int(item[0])] += 1
                if len(item) > 6 and isinstance(item[6], list):
                    available.update(int(unit) for unit in item[6])
        available.update({index:int(count) for index,count in enumerate(save['privateState']['gifts']) if count})
        selected = Counter(int(unit) for unit in team if int(unit) != 0)
        if any(unit < 0 or count > available[unit] for unit,count in selected.items()):
            raise ValueError('team contains unavailable units')
        save['privateState'].setdefault('teams', {})[team_name] = [int(unit) for unit in team]

    elif cmd == Constant.CMD_ATTACK_PLAYER:
        victim_id = str(args[0])
        if victim_id not in {str(npc['playerInfo']['pid']) for npc in public_neighbors()}:
            raise ValueError('only bundled opponents are supported')
        save['privateState']['activeAttack'] = {'victim_id': victim_id, 'map': int(save['playerInfo']['default_map']), 'time': timestamp_now(), 'status': 'running'}

    elif cmd == Constant.CMD_END_ATTACK:
        result = json.loads(args[0]) if isinstance(args[0], str) else args[0]
        victim_id = str((result.get('victim') or {}).get('user_id', ''))
        active = save['privateState'].get('activeAttack')
        if not active or (victim_id and active.get('victim_id') and victim_id != str(active.get('victim_id'))):
            active = {'victim_id': victim_id, 'map': 0}
        town = save['maps'][int(active.get('map', 0) or 0)]
        res = result.get('resources') or {}
        gold = max(0, min(int(res.get('g', 0) or 0), 2147483647))
        wood = max(0, min(int(res.get('w', 0) or 0), 2147483647))
        food = max(0, min(int(res.get('f', 0) or 0), 2147483647))
        stone = max(0, min(int(res.get('s', 0) or 0), 2147483647))
        xp = max(0, min(int(res.get('x', 0) or 0), 2147483647))
        town['coins'] += gold
        town['wood'] += wood
        town['food'] += food
        town['stone'] += stone
        town['xp'] += xp
        # The native client returns counted rows: [id, initial, killed, recovered].
        for row in result.get('attacker_units', []):
            if not isinstance(row, list) or len(row) < 4:
                continue
            unit_id, initial, killed, recovered = [int(value) for value in row[:4]]
            losses = max(0, killed - recovered)
            for item in list(town['items']):
                if losses and int(item[0]) == unit_id and get_attribute_from_item_id(unit_id,'type') == 'u':
                    town['items'].remove(item)
                    losses -= 1
        history = save['privateState'].setdefault('attacksSent', [])
        record = dict(result)
        record.update(victim_id=active.get('victim_id', victim_id), time=timestamp_now())
        history.append(record)
        del history[:-30]
        if result.get('win'):
            position = next((index+1 for index,npc in enumerate(public_neighbors()) if str(npc['playerInfo']['pid']) == active['victim_id']), None)
            if position is not None:
                conquered = town.setdefault('universAttackWin', [])
                if position not in conquered:
                    conquered.append(position)
        save['privateState']['activeAttack'] = None

    elif cmd == Constant.CMD_START_QUEST:
        quest_id = args[0]
        town_id = args[1]
        print(f"Start quest {quest_id}")

    elif cmd == Constant.CMD_END_QUEST:
        data = json.loads(args[0])
        town_id = data["map"]
        gold_gained = data["resources"]["g"]
        xp_gained = data["resources"]["x"]
        units = data["units"]
        win = data["win"] == 1
        duration_sec = data["duration"]
        voluntary_end = data["voluntary_end"] == 1
        quest_id = int(data["quest_id"])
        item_rewards = data["item_rewards"] if "item_rewards" in data else None
        activators_left = data["activators_left"] if "activators_left" in data else None
        difficulty = data["difficulty"]

        # Resources
        save["maps"][town_id]["coins"] += int(gold_gained)
        save["maps"][town_id]["xp"] += int(xp_gained)

        # Update quests data
        save["privateState"]["unlockedQuestIndex"] = max(quest_id + 1, save["privateState"]["unlockedQuestIndex"], 0)
        # save["privateState"]["questsRank"] = TODO 
        # save["maps"]["questTimes"] [quest_id] = TODO min (... , duration_sec)
        # save["maps"]["lastQuestTimes"] [quest_id] = TODO min (... , duration_sec)

        print(f"Ended quest {quest_id}.")

    elif cmd == Constant.CMD_ADD_COLLECTABLE:
        collection_id = str(int(args[0]))
        collectible_id = int(args[1])
        cols = save["privateState"].setdefault("collections", {})
        if not isinstance(cols, dict):
            cols = {}
            save["privateState"]["collections"] = cols
        arr = cols.setdefault(collection_id, [0, 0, 0, 0, 0])
        if 0 <= collectible_id < len(arr):
            arr[collectible_id] = int(arr[collectible_id]) + 1

    elif cmd == Constant.CMD_BUY_MANA:
        town_id = int(args[0])
        use_cash = int(args[1]) if len(args) > 1 else 0
        gl = get_game_config().get("globals", {})
        mana_amt = int(gl.get("MANA_PER_PURCHASE", 5))
        if use_cash == 1:
            cost = int(gl.get("COST_MANA_CASH", 1))
            if save["playerInfo"].get("cash", 0) >= cost:
                save["playerInfo"]["cash"] -= cost
                save["privateState"]["mana"] = int(save["privateState"].get("mana", 0)) + mana_amt
        else:
            cost = int(gl.get("COST_MANA_GOLD", 20000))
            if save["maps"][town_id].get("coins", 0) >= cost:
                save["maps"][town_id]["coins"] -= cost
                save["privateState"]["mana"] = int(save["privateState"].get("mana", 0)) + mana_amt

    elif cmd == Constant.CMD_BUY_MAGIC:
        spell_id = int(args[0])
        town_id = int(args[1])
        use_cash = int(args[2]) if len(args) > 2 else 0
        magics_cfg = get_game_config().get("magics", [])
        spell = next((m for m in magics_cfg if int(m.get("id", -1)) == spell_id), None)
        if spell is not None:
            paid = False
            if use_cash == 1:
                cost = int(spell.get("cash", 0))
                if save["playerInfo"].get("cash", 0) >= cost:
                    save["playerInfo"]["cash"] -= cost
                    paid = True
            else:
                cost = int(spell.get("gold", 0))
                if save["maps"][town_id].get("coins", 0) >= cost:
                    save["maps"][town_id]["coins"] -= cost
                    paid = True
            if paid:
                magics = save["privateState"].setdefault("magics", {})
                if not isinstance(magics, dict):
                    magics = {}
                    save["privateState"]["magics"] = magics
                sk = str(spell_id)
                magics[sk] = int(magics.get(sk, 0)) + 1

    elif cmd == Constant.CMD_USE_MAGIC:
        spell_id = int(args[0])
        magics_cfg = get_game_config().get("magics", [])
        spell = next((m for m in magics_cfg if int(m.get("id", -1)) == spell_id), None)
        mana_cost = int(spell.get("mana", 0)) if spell is not None else 0
        cur_mana = int(save["privateState"].get("mana", 0))
        save["privateState"]["mana"] = max(0, cur_mana - mana_cost)

    elif cmd == Constant.CMD_FINISH_COLLECTION:
        col_id = int(args[0])
        is_buy = int(args[1]) if len(args) > 1 else 0
        if is_buy == 1:
            cost_cash = int(args[2]) if len(args) > 2 else 5
            if save["playerInfo"].get("cash", 0) >= cost_cash:
                save["playerInfo"]["cash"] -= cost_cash
        else:
            cols = save["privateState"].setdefault("collections", {})
            if isinstance(cols, dict) and str(col_id) in cols:
                cols[str(col_id)] = [max(0, int(x) - 1) for x in cols[str(col_id)]]
        cc = save["privateState"].setdefault("collectionsCompleted", [])
        if not isinstance(cc, list):
            cc = []
            save["privateState"]["collectionsCompleted"] = cc
        pass  # colecciones repetibles sin bloqueo
        rewards = get_game_config().get("globals", {}).get("COLLECTION_REWARDS", [])
        if 0 <= col_id < len(rewards):
            reward_id = int(rewards[col_id])
            if reward_id > 0:
                gifts = save["privateState"].setdefault("gifts", [])
                if len(gifts) <= reward_id:
                    gifts.extend([0] * (reward_id - len(gifts) + 1))
                gifts[reward_id] += 1

    elif cmd == Constant.CMD_STORE_ITEM_FROMBUG:
        x = args[0]
        y = args[1]
        town_id = int(args[2])
        item_id = int(args[3])
        if item_id in TOWN_HALL_IDS:
            print("Protected Town Hall:", item_id)
            return
        print("Store (frombug)", str(get_name_from_item_id(item_id)), "from", f"({x},{y})", flush=True)
        map = save["maps"][town_id]
        item = find_item(map["items"], x, y, item_id)
        if item is None:
            ix, iy = int(x), int(y)
            cands = [it for it in map["items"] if len(it) >= 3 and int(it[0]) == item_id]
            if cands:
                item = min(cands, key=lambda it: abs(int(it[1]) - ix) + abs(int(it[2]) - iy))
        if item is not None:
            map["items"].remove(item)
        length = len(save["privateState"]["gifts"])
        if length <= item_id:
            save["privateState"]["gifts"].extend([0] * (item_id - length + 1))
        save["privateState"]["gifts"][item_id] += 1

    elif cmd == Constant.CMD_ADD_UNIT_WAREHOUSE:
        ux = int(args[0])
        uy = int(args[1])
        town_id = int(args[2])
        unit_id = int(args[3])
        map = save["maps"][town_id]
        unit = find_item(map["items"], ux, uy, unit_id)
        if unit is None:
            cands = [it for it in map["items"] if len(it) >= 3 and int(it[0]) == unit_id]
            if cands:
                unit = min(cands, key=lambda it: abs(int(it[1]) - ux) + abs(int(it[2]) - uy))
        if unit is not None:
            map["items"].remove(unit)
        map.setdefault("warehouseAditionalCapacity", 0)
        map.setdefault("warehouseAditionalCapacitySingle", 0)
        wh = map.get("warehousedUnits")
        if not isinstance(wh, dict):
            new_wh = {}
            if isinstance(wh, list):
                for uid_val in wh:
                    k = str(int(uid_val))
                    new_wh[k] = new_wh.get(k, 0) + 1
            wh = new_wh
            map["warehousedUnits"] = wh
        k = str(unit_id)
        wh[k] = int(wh.get(k, 0)) + 1

    elif cmd == Constant.CMD_PLACE_WAREHOUSED_ITEM:
        unit_id = int(args[0])
        ux = int(args[1])
        uy = int(args[2])
        orientation = int(args[3]) if len(args) > 3 else 0
        town_id = int(args[4]) if len(args) > 4 else 0
        map = save["maps"][town_id]
        wh = map.get("warehousedUnits")
        if not isinstance(wh, dict):
            new_wh = {}
            if isinstance(wh, list):
                for uid_val in wh:
                    k = str(int(uid_val))
                    new_wh[k] = new_wh.get(k, 0) + 1
            wh = new_wh
            map["warehousedUnits"] = wh
        k = str(unit_id)
        if k in wh:
            rem = int(wh[k]) - 1
            if rem > 0:
                wh[k] = rem
            else:
                del wh[k]
        map["items"].append([unit_id, ux, uy, orientation, timestamp_now(), 0])

    elif cmd == Constant.CMD_BUY_WAREHOUSE_CAPACITY:
        town_id = int(args[0]) if args else 0
        map = save["maps"][town_id]
        map["warehouseAditionalCapacity"] = int(map.get("warehouseAditionalCapacity", 0)) + 50
        save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"]) - 50, 0)

    elif cmd == Constant.CMD_BUY_WAREHOUSE_CAPACITY_NEW:
        town_id = int(args[0]) if args else 0
        qty = int(args[1]) if len(args) > 1 else 1
        map = save["maps"][town_id]
        map["warehouseAditionalCapacitySingle"] = int(map.get("warehouseAditionalCapacitySingle", 0)) + qty
        save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"]) - (2 * qty), 0)

    elif cmd == Constant.CMD_RESET_WAREHOUSE:
        town_id = int(args[0]) if args else 0
        save["maps"][town_id]["warehousedUnits"] = {}

    elif cmd == Constant.CMD_UNLOCK_SKIN:
        skin_id = int(args[0])
        us = save["privateState"].setdefault("unlockedSkins", {})
        if isinstance(us, list):
            while len(us) <= skin_id:
                us.append(False)
            us[skin_id] = True
        else:
            us[str(skin_id)] = True
        save["playerInfo"]["cash"] = max(int(save["playerInfo"]["cash"]) - 20, 0)

    elif cmd == Constant.CMD_SET_SKIN:
        if len(args) >= 2:
            town_id, skin_id = int(args[0]), int(args[1])
        else:
            town_id, skin_id = 0, int(args[0])
        save["maps"][town_id]["skin"] = skin_id

    elif cmd == "buy_powerups":
        print("Soul Mixer powerup", args, flush=True)
        lvl = int(args[0]) if args else 0
        costs = [5, 10, 20, 35]
        if 1 <= lvl <= len(costs):
            save["playerInfo"]["cash"] = max(0, int(save["playerInfo"].get("cash", 0)) - costs[lvl - 1])
    elif cmd == "push_queue_unit":
        unit_id = int(args[3])
        bq_id = str(args[4]) if len(args) > 4 else f"{args[0]}_{args[1]}_{args[2]}"
        queues = save.setdefault("privateState", {}).setdefault("buildingQueues", {})
        queues.setdefault(bq_id, []).append(unit_id)
        print("Queue push:", bq_id, unit_id, "args=", args, flush=True)
    elif cmd == "pop_queue_unit":
        bq_id = str(args[0])
        x = int(args[1])
        y = int(args[2])
        town_id = int(args[3]) if len(args) > 3 and str(args[3]).lstrip("-").isdigit() and 0 <= int(args[3]) < len(save["maps"]) else 0
        queues = save.setdefault("privateState", {}).setdefault("buildingQueues", {})
        q = queues.get(bq_id) or []
        if q:
            unit_id = int(q.pop(0))
            save["maps"][town_id]["items"].append([unit_id, x, y, 0, timestamp_now(), 0])
            print("Queue pop -> saved unit:", unit_id, f"at ({x},{y}) town={town_id}", flush=True)
        else:
            print("Queue pop sin cola previa:", bq_id, args, flush=True)
    elif cmd == "unqueue_unit":
        bq_id = str(args[0]) if args else ""
        queues = save.setdefault("privateState", {}).setdefault("buildingQueues", {})
        q = queues.get(bq_id) or []
        if q:
            q.pop()
        print("Queue unqueue:", bq_id, args, flush=True)
    elif cmd == "speed_up_queue":
        print("Queue speed_up:", args, flush=True)
    elif cmd in ('begin_attack_new', 'buy_shield', 'get_enemy_new', 'reset_shield'):
        if cmd == 'begin_attack_new':
            save['privateState']['activeAttack'] = {'victim_id': str(args[0]) if args else '', 'map': 0, 'time': timestamp_now()}
        print('PvP cmd:', cmd, args, flush=True)
    elif cmd in (Constant.CMD_DARTS_RESET, Constant.CMD_DARTS_NEW_FREE, Constant.CMD_DARTS_SHOOT_BALLOON):
        priv = save.setdefault("privateState", {})
        darts_state = priv.setdefault("dartsState", {"shots": 0, "resets": 0, "board_seed": priv.get("dartsRandomSeed", 1)})
        darts_state["shots"] = int(darts_state.get("shots", 0))
        darts_state["resets"] = int(darts_state.get("resets", 0))
        new_seed = random.randint(1, 2**16 - 1)
        priv["dartsRandomSeed"] = new_seed
        darts_state["board_seed"] = new_seed
        darts_state["updated_at"] = timestamp_now()

        if cmd == Constant.CMD_DARTS_RESET:
            is_free = any(str(a).lower() in ("0", "free", "true") for a in (args or []))
            cost_cash = 0 if is_free else int(getattr(Constant, "DART_COST_CASH", 20))
            if cost_cash > 0 and isinstance(save.get("playerInfo"), dict):
                cur_cash = int(save["playerInfo"].get("cash", 0))
                if cur_cash >= cost_cash:
                    save["playerInfo"]["cash"] = cur_cash - cost_cash
            darts_state["shots"] = 0
            darts_state["resets"] += 1
        elif cmd == Constant.CMD_DARTS_NEW_FREE:
            darts_state["shots"] = 0
        elif cmd == Constant.CMD_DARTS_SHOOT_BALLOON:
            darts_state["shots"] += 1
            reward_pool = [555, 554, 534, 533, 550, 557, 535, 556]
            unit_id = reward_pool[(darts_state["shots"] + new_seed) % len(reward_pool)]
            town_id = 0
            if save.get("maps"):
                m = save["maps"][town_id]
                wh = m.get("warehousedUnits")
                if not isinstance(wh, dict):
                    new_wh = {}
                    if isinstance(wh, list):
                        for uid_val in wh:
                            k = str(int(uid_val))
                            new_wh[k] = new_wh.get(k, 0) + 1
                    wh = new_wh
                    m["warehousedUnits"] = wh
                k = str(unit_id)
                wh[k] = int(wh.get(k, 0)) + 1
            darts_state["last_reward_unit"] = unit_id

        print("Darts cmd:", cmd, "args=", args, "seed=", new_seed, "state=", darts_state, flush=True)
    else:
        g.setdefault('unsupported_commands', set()).add(str(cmd)[:64])
        print(f"Unhandled command '{cmd}' args={args}", flush=True)
        return
    
