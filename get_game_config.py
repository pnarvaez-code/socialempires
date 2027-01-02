import copy
import json
import os
import jsonpatch
from bundle import MODS_DIR, CONFIG_DIR, CONFIG_PATCH_DIR

__game_config = json.load(open(os.path.join(CONFIG_DIR, "game_config_20120826.json"), 'r', encoding='utf-8'))

def remove_duplicate_items():
    indexes = {}
    items = __game_config["items"]
    num_duplicate = 0

    while True:
        index = 0
        duplicate = False
        for item in items:
            if item["id"] in indexes:
                del items[indexes[item["id"]]]
                indexes.clear()
                duplicate = True
                num_duplicate += 1
                break

            indexes[item["id"]] = index
            index += 1

        if duplicate:
            continue
        
        if num_duplicate:
            print(f" * Removed {num_duplicate} duplicate items from config patches")
        break

def apply_config_patch(filename):
    patch = json.load(open(filename, 'r'))
    jsonpatch.apply_patch(__game_config, patch, in_place=True)

def patch_game_config():

    # Apply patches

    for patch_file in os.listdir(CONFIG_PATCH_DIR):
        if patch_file.endswith(".json"):
            f = os.path.join(CONFIG_PATCH_DIR, patch_file)
            apply_config_patch(f)
            patch = patch_file.replace(".json", "")
            print(" * Patch applied:", patch)

    # Apply mods

    if os.path.exists(MODS_DIR + "/mods.txt"):
        with open(MODS_DIR + "/mods.txt", "r") as f:
            lines = f.readlines()
            f.close()

        for line in lines:
            mod = line.strip()
            if mod.startswith("#"):
                continue
            if mod != "":
                mod.replace(".json", "")
                mod_path = f"{MODS_DIR}/{mod}.json"
                if os.path.exists(mod_path):
                    apply_config_patch(mod_path)
                    print(" * Mod applied:", mod)

    remove_duplicate_items()

    has_py_flag = False
    flag_template = None
    for item in __game_config.get("items", []):
        iid = str(item.get("id"))
        if iid == "116":
            item["name"] = "Copa del Mundo"
            item["subcategory_id"] = "43"
            item["in_store"] = "1"
            item["race"] = "a"
            item["min_level"] = "1"
            item["cost"] = "10"
            item["cost_type"] = "c"
        elif iid == "153":
            flag_template = dict(item)
        elif iid == "50032":
            has_py_flag = True
    if not has_py_flag and flag_template is not None:
        py_flag = copy.deepcopy(flag_template)
        py_flag["id"] = "50032"
        py_flag["name"] = "Bandera de Paraguay"
        py_flag["img_name"] = "flagpy"
        py_flag["in_store"] = "1"
        py_flag["race"] = "a"
        py_flag["min_level"] = "1"
        py_flag["cost"] = "3"
        py_flag["cost_type"] = "c"
        __game_config["items"].append(py_flag)

    statue_template = None
    has_cr7 = False
    has_messi = False
    for item in __game_config.get("items", []):
        iid = str(item.get("id"))
        if iid == "122":
            statue_template = dict(item)
        elif iid == "50033":
            has_cr7 = True
        elif iid == "50034":
            has_messi = True

    if statue_template is None and flag_template is not None:
        statue_template = copy.deepcopy(flag_template)

    if statue_template is not None:
        if not has_cr7:
            cr7_item = dict(statue_template)
            cr7_item["id"] = "50033"
            cr7_item["name"] = "Estatua CR7"
            cr7_item["img_name"] = "estatuaCr7"
            cr7_item["category_id"] = "4"
            cr7_item["subcategory_id"] = "44"
            cr7_item["in_store"] = "1"
            cr7_item["race"] = "a"
            cr7_item["min_level"] = "1"
            cr7_item["cost"] = "3"
            cr7_item["cost_type"] = "c"
            __game_config["items"].append(cr7_item)

        if not has_messi:
            messi_item = dict(statue_template)
            messi_item["id"] = "50034"
            messi_item["name"] = "Estatua Messi"
            messi_item["img_name"] = "estatuaMessi"
            messi_item["category_id"] = "4"
            messi_item["subcategory_id"] = "44"
            messi_item["in_store"] = "1"
            messi_item["race"] = "a"
            messi_item["min_level"] = "1"
            messi_item["cost"] = "3"
            messi_item["cost_type"] = "c"
            __game_config["items"].append(messi_item)

    has_cr7_hero = any(str(it.get("id")) == "50035" for it in __game_config.get("items", []))
    wizard_tpl = next((dict(it) for it in __game_config.get("items", []) if str(it.get("id")) == "550"), None)
    if not has_cr7_hero and wizard_tpl is not None:
        cr7_hero = dict(wizard_tpl)
        cr7_hero["id"] = "50035"
        cr7_hero["name"] = "Cristiano Ronaldo"
        cr7_hero["img_name"] = "50035_cr7_hero"
        cr7_hero["category_id"] = "3"
        cr7_hero["subcategory_id"] = "35"
        cr7_hero["in_store"] = "1"
        cr7_hero["race"] = "a"
        cr7_hero["new_item"] = "1"
        cr7_hero["min_level"] = "1"
        cr7_hero["cost"] = "5"
        cr7_hero["cost_type"] = "c"
        cr7_hero["life"] = "20000"
        cr7_hero["attack"] = "180"
        cr7_hero["attack_range"] = "2"
        cr7_hero["velocity"] = "28"
        cr7_hero["projectile"] = "cr7Ball"
        cr7_hero["attack_interval"] = "30"
        cr7_hero["velocity"] = "22"
        cr7_hero["population"] = "2"
        cr7_hero["size"] = "2"
        cr7_hero["protect"] = "1"
        cr7_hero["potion"] = "5"
        cr7_hero["store_groups"] = "Specials"
        cr7_hero["achievement_desc"] = "CR7 dispara balones de fuego imparables!"
        __game_config["items"].append(cr7_hero)
    has_cuyo = any(str(it.get("id")) == "9500" for it in __game_config.get("items", []))
    cuyo_tpl = next((dict(it) for it in __game_config.get("items", []) if it.get("type") == "u" and "melee" in str(it.get("groups", ""))), None)
    if not has_cuyo and cuyo_tpl is not None:
        cuyo_unit = copy.deepcopy(cuyo_tpl)
        cuyo_unit["id"] = "9500"
        cuyo_unit["name"] = "Cuyo"
        cuyo_unit["img_name"] = "cuyo"
        cuyo_unit["type"] = "u"
        cuyo_unit["category_id"] = "3"
        cuyo_unit["subcategory_id"] = "35"
        cuyo_unit["subcat_functional"] = "79"
        cuyo_unit["groups"] = "melee small fast"
        cuyo_unit["attack_range"] = "1"
        cuyo_unit["attack_interval"] = "28"
        cuyo_unit["velocity"] = "8"
        cuyo_unit["attack"] = "85"
        cuyo_unit["life"] = "1800"
        cuyo_unit["cost"] = "5000"
        cuyo_unit["cost_type"] = "g"
        cuyo_unit["in_store"] = "1"
        cuyo_unit["new_item"] = "1"
        cuyo_unit["min_level"] = "1"
        cuyo_unit["store_level"] = "1"
        cuyo_unit["store_groups"] = "Specials"
        cuyo_unit["achievement_desc"] = "Cuyo ataca mordiendo con toda su energia!"
        __game_config["items"].append(cuyo_unit)
    # John Narváez, el guerrero felino, es el amigo de Cuyo. Su ficha pone fuerza 195, vida 1650 y velocidad 5,8.
    if cuyo_tpl is not None and not any(str(it.get("id")) == "9501" for it in __game_config.get("items", [])):
        john_unit = copy.deepcopy(cuyo_tpl)
        john_unit.update({
            "id": "9501", "name": "John Narváez", "img_name": "john_narvaez", "type": "u", "category_id": "3",
            "subcategory_id": "35", "subcat_functional": "79", "groups": "melee small fast", "attack_range": "1",
            "attack_interval": "28", "velocity": "6", "attack": "195", "life": "1650", "cost": "5000", "cost_type": "g",
            "in_store": "1", "new_item": "1", "min_level": "1", "store_level": "1", "store_groups": "Specials",
            "achievement_desc": "John Narváez, el guerrero felino, salta desde el techo!",
        })
        __game_config["items"].append(john_unit)
    # Pedro Narváez, el Ingeniero Imperial. Su ficha pone ataque 240, vida 2600 y velocidad 5,5.
    if cuyo_tpl is not None and not any(str(it.get("id")) == "9502" for it in __game_config.get("items", [])):
        pedro_unit = copy.deepcopy(cuyo_tpl)
        pedro_unit.update({
            "id": "9502", "name": "Pedro Narváez", "img_name": "pedro_narvaez", "type": "u", "category_id": "3",
            "subcategory_id": "35", "subcat_functional": "79", "groups": "melee small fast", "attack_range": "1",
            "attack_interval": "28", "velocity": "6", "attack": "240", "life": "2600", "cost": "5000", "cost_type": "g",
            "in_store": "1", "new_item": "1", "min_level": "1", "store_level": "1", "store_groups": "Specials",
            "achievement_desc": "Pedro Narváez, el Ingeniero Imperial, protege tu imperio con su Escudo de Código!",
        })
        __game_config["items"].append(pedro_unit)

    # Templos de Cuyo, de John y de Pedro: como el del dragón supremo (1394), con sus propias ofrendas en html5_legends.py.
    temple_tpl = next((it for it in __game_config.get("items", []) if str(it.get("id")) == "1394"), None)
    for number, name, image in (("9510", "Templo de Cuyo", "templo_cuyo"), ("9511", "Templo de John Narváez", "templo_john"), ("9512", "Templo de Pedro Narváez", "templo_pedro")):
        if temple_tpl is not None and not any(str(it.get("id")) == number for it in __game_config.get("items", [])):
            temple = copy.deepcopy(temple_tpl)
            temple.update({"id": number, "name": name, "img_name": image, "new_item": "1", "in_store": "1"})
            __game_config["items"].append(temple)

    for item in __game_config.get("items", []):
        if str(item.get("subcat_functional")) == "125":
            item["category_id"] = "4"
            item["subcategory_id"] = "41"
            item["subcat_functional"] = "411"
            item["race"] = "h"
            item["cost"] = "20"
            item["cost_type"] = "g"
            item["collect"] = "0"

    for item in __game_config.get("items", []):
        if str(item.get("type")) in ("u", "b") and int(item.get("min_level", 0) or 0) > 1:
            item["min_level"] = "1"

    for item in __game_config.get("items", []):
        if str(item.get("id")) == "9500":
            item["life"] = "100000"
            item["attack"] = "2500"
            item["attack_interval"] = "12"
            item["velocity"] = "22"
            item["attack_range"] = "2"
            item["defense"] = "5"
            item["achievement_desc"] = "Cuyo: el guardian mas letal del imperio!"

print (" [+] Applying config patches and mods...")
patch_game_config()

def get_game_config() -> dict:
    return __game_config

def game_config() -> dict:
    return get_game_config()

##########
# PLAYER #
##########

def get_xp_from_level(level: int) -> int:
    return __game_config["levels"][int(level)]["exp_required"]

def get_level_from_xp(xp: int) -> int:
    i = 0
    for lvl in __game_config["levels"]:
        if lvl["exp_required"] > int(xp):
            return i
        i += 1
    return i

#########
# ITEMS #
#########

# ID

items_dict_id_to_items_index = {int(item["id"]): i for i, item in enumerate(__game_config["items"])}

def get_item_from_id(id: int) -> dict:
    items_index = items_dict_id_to_items_index[int(id)] if int(id) in items_dict_id_to_items_index else None
    return __game_config["items"][items_index] if items_index is not None else None

def get_attribute_from_item_id(id: int, attribute_name: str) -> str:
    item = get_item_from_id(id)
    return item[attribute_name] if item and attribute_name in item else None

def get_name_from_item_id(id: int) -> str:
    return get_attribute_from_item_id(id, "name")

# subcat_functional

items_dict_subcat_functional_to_items_index = {int(item["subcat_functional"]): i for i, item in enumerate(__game_config["items"])}

def get_item_from_subcat_functional(subcat_functional: int) -> dict:
    items_index = items_dict_subcat_functional_to_items_index[int(subcat_functional)] if int(subcat_functional) in items_dict_subcat_functional_to_items_index else None
    return __game_config["items"][items_index] if items_index is not None else None

############
# MISSIONS #
############

missions_dict_id_to_missions_index = {int(item["id"]): i for i, item in enumerate(__game_config["missions"])}

def get_mission_from_id(id: int) -> dict:
    items_index = missions_dict_id_to_missions_index[int(id)] if int(id) in missions_dict_id_to_missions_index else None
    return __game_config["missions"][items_index] if items_index is not None else None

def get_attribute_from_mission_id(id: int, attribute_name: str) -> str:
    mission = get_mission_from_id(id)
    return mission[attribute_name] if mission and attribute_name in mission else None