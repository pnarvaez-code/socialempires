#!/usr/bin/env python3
"""Qué dibuja y cómo suena el ataque de cada personaje: assets/html5/fx/effects.json.

  python tools/build_attack_effects.py

config/original_attacks.json dice qué proyectil o rayo tenía cada uno en el cliente de 2011-2013. Los que no salen allí
(dragones posteriores y quien pelea cuerpo a cuerpo) reciben el suyo por lo que son, con el mismo arte original.

effects.json: {"fx": {nombre: {fps, scale, frames, beam, turn}}, "items": {id: {f: [proyectiles], e: elemento, w: arma,
b: estallido, k: tamaño, t: estela, d: segundos del rayo, s: [[sonido, tono, volumen, retraso], …]}}}
"""
import json
import re
import sys
from collections import defaultdict

from build_html5_sprites import ROOT

sys.path.insert(0, str(ROOT))
FX, SFX = ROOT / 'assets/html5/fx', ROOT / 'assets/html5/sfx'

ALIAS = {
    'FUEGO_GIGANTE': 'hugeFire', 'BALL_BLACKDRAGON_FIRE': 'fireBall_02', 'BEAM_BLACKDRAGON_FIRE': 'beamBlackDragonFire', 'BEAM_WATER_WIZARD': 'beamWater',
    'ELECTRICITY_BEAM_RED': 'electricityRedBeam', 'BULL_DRAGON_ENERGY_BALL': 'energyBallBullDragon', 'PUNK_BEAM_2': 'punkBeam_02', 'MULTICOLOR_BEAM': 'multicoloredBeam',
    'MULTICOLOR_ENERGYBALL': 'multicolredEnergyBall', 'BOLA_MORADA': 'purpleBall', 'BEAM_HELL': 'hellBeam', 'NECRO_FIRE_SMALL': 'necroFire', 'NECROWARRIOR_BEAM': 'necroWarrior',
    'CRYSTAL_DRAGON_BEAM': 'crystalBeam', 'DUAL_BEAM_PURPLE': 'purpleDualBeam', 'HEAVY_ROCK': 'bigRock', 'ENEL_FIREBALL': 'fireEnel', 'LARGE_ARROW': 'largeArrow',
    'FREEZE_BEAM': 'crystalBeam', 'BAHAMUT_FIREBALL': 'fireballBahamut', 'AXE': 'axes', 'DRAGON_BALL': 'dragonBall',
}
plain = lambda name: re.sub(r'[^a-z0-9]', '', name.lower())

# Quien no está en el cliente original: (dibujo, adulto, cría). Gana la primera que encaje.
LATER = [(re.compile(rule), *names) for rule, *names in (
    ('cr7', 'cr7Ball', 'cr7Ball'), ('whirl|twister|tornado', 'iceWhirlwind', 'iceWhirlwind'),
    ('darkhorror', 'darkHorrorBeam', 'darkHorrorBeam'), ('horror', 'horrorBeam', 'horrorBeam'),
    ('easter', 'easterBeam', 'easterEgg'), ('diamond', 'diamondsBeam', 'crystalBall'), ('space|abyss', 'galaxyDragon', 'solar'),
    ('thunderforge', 'thunderForgeLighting', 'dualWhite'), ('nightforge', 'moonLight', 'purpleEnergyBall'), ('forge', 'lavaBeam', 'lavaBall'),
    ('blackdemon', 'violetSoul', 'violetSkull'), ('demon|devil', 'redEnergyLaser', 'fireball_01'), ('spawn', 'wraithBeam', 'necroFire'),
    ('darkshogun', 'purpleRay', 'dualPurple'), ('shaman', 'psiquicEnergy', 'tribalSymbol'), ('saintgeorge', 'yellowEnergyRay', 'goldenBall'),
    ('runeancient', 'runeRock', 'runeRock'), ('corpse', 'wraithBeam', 'ghostlySkull'), ('coreancient', 'fireBeam01', 'lavaBall_01'),
    ('hellborn', 'fire_01', 'flamingRock'), ('entancient', 'woodTongue', 'hojarada'), ('fireborn', 'firebeamBahamut', 'fireballBahamut'),
    ('waterborn', 'waterBeam', 'ballTitanHydros'), ('wraith', 'greenRay', 'ghostSpit'), ('ghost', 'violetSoul', 'ghostlySkull'), ('enel', 'yellowLightning', 'fireEnel'),
    ('ivory', 'whiteBeam', 'lightBall'), ('rock', 'bigRock', 'boulder'), ('venom', 'cerberusPoisonBeam', 'poisonSpit'), ('bonescerberus', 'cerberusSkullBeam', 'ghostlySkull'),
    ('firecerberus', 'cerberusFireBeam', 'necroFireball'), ('cerberus', 'cerberusFireBeam', 'cerberusFireBeam'), ('wolf', 'whiteFire', 'windBall'),
    ('redarmor', 'redArmorBeam', 'redArmor'), ('goldenarmor', 'goldenRay', 'goldenBall'), ('platinumarmor', 'starBeam', 'star'), ('bullarmor', 'bullDragonBeam', 'energyBallBullDragon'),
    ('laser', 'redEnergyLaser', 'redLaser'), ('ancientd', 'leafsRay', 'hojarada'), ('firegoddess', 'giantFireball', 'giantFireball'), ('lightgoddess', 'goldenRay', 'goldenRay'),
    ('icegod|icecolossus', 'crystalBeam', 'snow'), ('shadow', 'purpleRay', 'shadowBall'), ('evil_god', 'purpleBall', 'purpleBall'), ('water_god|torreagua', 'waterBeam', 'chorrazo'),
    ('earth_god', 'bigRock', 'bigRock'), ('lightgod', 'lightBeam', 'lightBeam'), ('forest_god', 'hojarada', 'hojarada'), ('tornado_heaven', 'iceWhirlwind', 'iceWhirlwind'),
    ('heaven_colossus', 'heavenRay', 'heavenRay'), ('vulcano', 'lavaBall', 'lavaBall'), ('fire_draggy', 'fireBall', 'fireBall'), ('jade', 'greenRay_01', 'necroFireball'),
    ('chuck', 'fireBeam', 'fireBall'), ('orc_dragon', 'napalm', 'napalm'), ('balrog|juggernaut|infern', 'hugeFire', 'hugeFire'), ('bat$', 'deathSonicBoom', 'deathSonicBoom'),
    ('chock', 'snow', 'snow'), ('frank', 'electricityBeam', 'electricityBeam'), ('fantasma', 'ghostSpit', 'ghostSpit'), ('godzilla', 'blueBeam', 'blueBeam'), ('monster', 'acidGreen', 'acidGreen'),
    ('stratos', 'windBall', 'windBall'), ('charmer', 'snake', 'snake'), ('curandera|healer|obispo|druida|curacion|chaman', 'lightMiniBeam', 'lightMiniBeam'), ('chamaleon', 'tongue', 'tongue'),
    ('oiltower', 'napalm', 'napalm'), ('archer_orc', 'orcArrowSmall', 'orcArrowSmall'), ('angelarquero', 'goldenArrow', 'goldenArrow'), ('elfo', 'elfArrow', 'elfArrow'), ('chino', 'fireArrow', 'fireArrow'),
    ('draggy|dragon|bahamut', 'fireBeam', 'fireBall'), ('castillo|fortaleza', 'largeArrow', 'largeArrow'), ('', 'arrow', 'arrow'),
)]

# Elemento de cada proyectil: color del impacto, estallido y familia de sonido.
ELEMENTS = [(re.compile(rule), element) for rule, element in (
    ('arrow$|arrowgold|^spike|^spear|lance|trident|fork|horusspear|turkspear|gladiatorspear|necrohorseman|orcwarrior', 'dart'),
    ('axe|destral|shuriken|knife|sword|mace|net$', 'blade'),
    ('^cannon', 'cannon'), ('rock$|boulder|barril|egg|pumpkin|banana|zombie|medusa|tribal|iron|brown|snowball', 'earth'),
    ('cr7|minifireball2|dragonball', 'ball'),
    ('lava|flamingrock|solar', 'lava'), ('fire|hell|napalm|phoenix|egyptianbeam|redarmor|yellowred', 'fire'),
    ('snow|icew|freeze|crystal|diamond', 'ice'), ('chorr|water|hydros|ink|bluebeam', 'water'),
    ('light(ning|ing)|electric|punk|zeus|enel|cloud|tutankamon|heavenray|bicolored|bulldragon|priestglad|purpleray|thunder|moonlight', 'electric'),
    ('poison|acid|spit|necro|green(beam|energy|ray)|wraith|snake|healing', 'poison'), ('plants|hojarada|leaf|wood|tongue', 'plant'),
    ('violet|purple|dark|horror|ghost|shadow|antimatter|death|black|skull', 'dark'), ('galaxy|star$|starbeam|dual|multicol|rainbow|easter|energy|psiquic|laser', 'energy'),
    ('light|gold|white|yellow|egyptianball|elfknight', 'light'), ('wind|whirl|tornado|steam', 'wind'), ('web', 'web'),
)]
BLAST = {
    'cannon': 'b.earth', 'earth': 'b.earth', 'lava': 'b.earthFire', 'fire': 'b.fireBeam01', 'ice': 'b.diamondGrowFromGround', 'water': 'b.blueEnergy', 'electric': 'b.thunderForgeLighting',
    'poison': 'b.cerberusFireBlast', 'plant': 'b.leafsRay', 'dark': 'b.purpleBlast', 'energy': 'b.whiteBeam', 'light': 'b.energy', 'ball': 'b.fireballSplash',
}
TRAIL = {'cannon': 't.smokeBig', 'earth': 't.smokeBig', 'lava': 't.smokeBig', 'ball': 't.smokeBig', 'electric': 't.blueEnergy', 'water': 't.blueEnergy', 'light': 't.yellowEnergy'}
# Sonidos de proyectil (bola) y de rayo por elemento.
SHOT = {
    'dart': ['bow', 'arrow', 'bow-high', 'bow-deep'], 'blade': ['throw', 'swing2', 'double'], 'cannon': ['cannon', 'mortar'], 'earth': ['boulder', 'catapult', 'plof'], 'ball': ['kick'],
    'lava': ['lava', 'fireball'], 'fire': ['fireball', 'fire-burst', 'fire-cast'], 'ice': ['ice-shatter', 'crystal'], 'water': ['splash', 'spit'], 'electric': ['bolt', 'zap'],
    'poison': ['spit', 'acid', 'poison'], 'plant': ['leaves', 'roots'], 'dark': ['dark', 'ghost'], 'energy': ['energy-balls', 'pulse', 'plasma'], 'light': ['holy', 'cast', 'flash'],
    'wind': ['gust', 'whirlwind'], 'web': ['web'],
}
RAY = {
    'fire': ['fire-breath', 'fireball'], 'lava': ['lava', 'fire-breath'], 'ice': ['frost-breath', 'ice-shatter'], 'water': ['water-jet'], 'electric': ['arc', 'thunder'], 'poison': ['acid', 'poison'],
    'plant': ['roots', 'leaves'], 'dark': ['dark', 'ghost'], 'energy': ['beam', 'plasma', 'laser'], 'light': ['beam', 'holy'], 'earth': ['quake'], 'wind': ['steam', 'gust'],
}

EXPLODES = {'575', '686', '743'}  # Los kamikazes mueren al atacar.

# Cuerpo a cuerpo: (dibujo, arma, elemento, sonidos).
MELEE = [(re.compile(rule), *rest) for rule, *rest in (
    ('cuyo|narvaez|pedro|john', 'slash', 'blade', ['greatsword']), ('cr7|messi', 'blunt', 'ball', ['kick']),
    ('aldeano|aldeana|mecanico', 'blunt', 'blade', ['staff', 'punch']), ('kamikaze', 'blunt', 'fire', ['mortar']),
    ('thor|neptun', 'blunt', 'electric', ['mace', 'zap']), ('hefesto|hammer|martillo|mace|crusher|brute|bongo|demolisher|battering|^ariete', 'blunt', 'earth', ['mace']),
    ('wolf|lobo|tigre|tiger|lion|animal|bear', 'claw', 'claw', ['claw', 'bite']), ('eagle|aguila|grifo|gryphon|phoenix|crow', 'claw', 'claw', ['claw']),
    ('trex|godzilla|reptile|shark|topo|lure|slasher_bug', 'claw', 'claw', ['bite']), ('kraken|swamp|slime|gollum', 'blunt', 'poison', ['splash']),
    ('serp|cobra|snake|gusano|gusanito|worm|scorpion', 'claw', 'poison', ['bite', 'acid']), ('spider|cangrejo|escarabajo|scarab|bug|minion[1-4]|horror', 'claw', 'poison', ['bite']),
    ('tornado|whirl|twister', 'blunt', 'wind', ['whirlwind', 'gust']), ('rhino|rino|elefant|mamut|camel|boar|bull|minotaur', 'blunt', 'earth', ['stomp']),
    ('ice|yeti|frost', 'blunt', 'ice', ['ice-shatter']), ('golem|stone|colossus|lythos|earth|juggernaut|bigboss|esfinge', 'blunt', 'earth', ['stomp']), ('ent$|forest', 'blunt', 'plant', ['roots']),
    ('tiny_water|water', 'blunt', 'water', ['splash']), ('vulcan|fire|infern|demon|devil|hades|balrog', 'slash', 'fire', ['axe', 'greatsword']), ('sky|heaven|angel|valk|pegasus', 'slash', 'light', ['clang', 'greatsword']),
    ('lanz|spear|espart|spartan|leonidas|lancer|guerreroegipcio|anubis|hunter|axeman|fork', 'thrust', 'blade', ['spear']), ('axe|hacha|vikingo|dwarf|harvester|muerte|death|executioner', 'slash', 'blade', ['axe']),
    ('necro|esqueleto|skeleton|abomination|dark|shadow|invisible', 'slash', 'dark', ['bones', 'clang']), ('priest', 'blunt', 'light', ['staff']), ('samurai|dual|multi|4weap|double|xena|messiah|slayer', 'slash', 'blade', ['double2', 'clang']),
    ('boomerang', 'slash', 'blade', ['throw']), ('trol|orc|monster', 'blunt', 'earth', ['mace', 'punch']), ('caball|rider|paladin|chariot|montado|king|cesar|arthur|glad', 'slash', 'blade', ['greatsword', 'sword2']),
    ('werewolf|hercules|wallace|conan', 'slash', 'blade', ['greatsword']), ('', 'slash', 'blade', ['sword', 'sword2', 'clang', 'swing-light']),
)]
VOICES = [(re.compile(rule), voices) for rule, voices in (
    ('hunter', ['shout', 'grunt']), ('draggy|draggis', ['roar-small', 'groar', 'squeak']), ('bahamut|ancientdragon|colossus|titan|godzilla|balrog|juggernaut|kraken', ['roar-deep', 'groar-big']), ('dragon', ['groar-big', 'roar', 'groar', 'roar-deep']),
    ('trex|reptile|chimera|manticora|behemoth|shark|monster', ['roar', 'groar-big']), ('wolf|lobo', ['howl', 'growl']), ('tigre|tiger|lion|animal|bear', ['roar', 'growl']),
    ('eagle|aguila|phoenix|grifo|gryphon|crow', ['eagle', 'screech']), ('bat', ['screech']), ('elefant|mamut', ['trumpet']), ('rhino|rino|bull|minotaur|boar|camel|yeti|kong|big_?boss', ['bellow', 'growl']),
    ('serp|cobra|snake|medusa|chamale|lizard|gusan|worm', ['hiss']), ('spider|escarab|scarab|scorpion|cangrejo|bug|horror|minion', ['buzz', 'hiss']), ('pinguino|topo|pulpo', ['squeak']),
    ('necro|esquel|skeleton|zombie|fantasma|ghost|muerte|death|soul|spectrum|momia|frank|evil', ['ghost', 'growl', 'rattle']), ('golem|stone|ent$|forest|lythos|iron', ['bellow', 'roar-deep']),
    ('trol|orc|brute|dwarf|demon|vulcano', ['growl', 'bellow', 'grunt']), ('angel|heaven|celest|god', ['holy', 'stun']),
    ('aldeanamujer|xena|valk|amazon|bruja|curandera|goddess|mother|wonder|healer|medusa', ['shout-high']), ('ariete|cannon|canon|ship|zeppelin|torre|castillo|tower|catapult|ballista|siege|ayuntamiento|townhall|fortaleza|barca', []),
    ('', ['grunt', 'shout']),
)]


def first(rules, text):
    return next(rule[1:] for rule in rules if rule[0].search(text))


def horizontal(meta):
    """Los rayos y cráneos se dibujaron mirando a la derecha; lo demás, mirando hacia arriba."""
    shown = [frame for frame in meta['frames'] if frame]
    width, height, left = (max(frame[2] for frame in shown) / meta['scale'], max(frame[3] for frame in shown) / meta['scale'], min(frame[4] for frame in shown))
    return width, height, left


def sheets():
    found = {}
    for path in sorted(FX.glob('[bpt].*.json')):
        meta = json.loads(path.read_text())
        width, height, left = horizontal(meta)
        name = path.stem
        if name.startswith('p.'):
            short = name[2:]
            if width >= 260 and width > height * 1.35 and left > -70 and short not in ('deathSonicBoom', 'violetSkull', 'goldenBall'):
                meta['beam'] = round(width)
                # Sin los primeros fotogramas, en los que el rayo aún está naciendo: el cliente ya lo estira hasta el enemigo.
                meta['frames'] = [frame for frame in meta['frames'] if frame and frame[2] / meta['scale'] > width * 0.8]
                middle = sorted(frame[3] for frame in meta['frames'])[len(meta['frames']) // 2]
                meta['frames'] = [frame for frame in meta['frames'] if frame[3] <= middle * 1.25]  # El primero sale hinchado.
            elif short in ('violetSkull', 'deathSonicBoom', 'laser', 'thunderLightningBolt', 'dragonSkull'):
                meta['turn'] = 0
            elif short in ('cr7Ball', 'miniFireball2'):
                meta['turn'] = 35
            elif short not in ('necroTornado', 'iceWhirlwind', 'zombieHead', 'pumpkin', 'hojarada', 'steamRay', 'spiderWeb', 'tribalSymbol', 'runeRock', 'dragonBall'):
                meta['turn'] = 90
        found[name] = meta
    return found


def main():
    from get_game_config import get_game_config
    config = get_game_config()['items']
    original = json.loads((ROOT / 'config/original_attacks.json').read_text())
    fx = sheets()
    names = {plain(name[2:]): name for name in fx if name.startswith('p.')}
    sounds = {path.stem for path in SFX.glob('*.mp3')}

    def resolve(code):
        return names[plain(ALIAS.get(code, code.removeprefix('p.')))]

    items, groups = {}, defaultdict(list)
    for item in {item['id']: item for item in config}.values():
        power = float(item.get('attack') or 0)
        reach = float(item.get('attack_range') or 0)
        if power <= 0 or reach <= 0:
            continue
        number, image = str(item['id']), str(item['img_name']).lower()
        words = re.sub(r'^\d+_', '', image)
        flat = words.replace('_', '') + ' ' + words
        known = original.get(number)
        giant = bool(re.search('dragon|god|colossus|titan|bahamut|boss', words)) and 'draggy' not in words
        entry = {}
        if known or reach > 2 or 'cr7' in words:
            if known:
                shots = list(dict.fromkeys(resolve(code) for code in [known['p'], *known.get('more', [])]))
                # Todos iguales en fotogramas: se alternan solo los que de verdad llevaba en el original.
                if known.get('d'):
                    entry['d'] = min(1, known['d'])
            else:
                _, adult, young = next(rule for rule in LATER if rule[0].search(flat))
                shots = ['p.' + (young if 'draggy' in words or 'bahamuty' in words else adult)]
            entry['f'] = shots
            element = next((kind for rule, kind in ELEMENTS if rule.search(plain(shots[0][2:]))), 'energy')
            beam = bool(fx[shots[0]].get('beam'))
            entry['e'] = element
            if element in BLAST:
                entry['b'] = BLAST[element]
                wide = 230 if giant else 150 if item['type'] == 'b' or element in ('cannon', 'earth') else 95
                entry['k'] = round(wide / horizontal(fx[entry['b']])[0], 2)
            if element in TRAIL and not beam:
                entry['t'] = TRAIL[element]
            bank = (RAY if beam else SHOT).get(element) or SHOT[element]
        else:
            weapon, element, bank = first(MELEE, flat)
            entry |= {'w': weapon, 'e': element}
            if number in EXPLODES:
                entry |= {'b': 'b.explosion', 'k': round(400 / horizontal(fx['b.explosion'])[0], 2)}
        voices = first(VOICES, flat)[0]
        items[number] = entry
        groups[tuple(bank), tuple(voices)].append((number, giant))

    # Cada uno con su mezcla: se reparten sonido base, voz y tono entre los de la misma familia para que no se repita ninguna.
    pairs = defaultdict(list)
    for (bank, voices), members in groups.items():
        for index, member in enumerate(members):
            base = bank[index % len(bank)]
            own = [voice for voice in voices if voice != base]
            voice = own[index // len(bank) % len(own)] if own else None
            pairs[base, voice].append(member)
    for (base, voice), members in pairs.items():
        middle = (len(members) - 1) / 2
        for index, (number, giant) in enumerate(members):
            # Media octava a cada lado como mucho: más lejos dejaría de parecer el mismo material.
            rate = 2 ** ((index - middle) * min(0.14, 1 / len(members)))
            layers = [[base, round(rate * (0.9 if giant else 1), 4), 1, 0]]
            if voice:
                layers.append([voice, round(2 ** ((middle - index) * min(0.06, 0.5 / len(members))) * (0.88 if giant else 1.05), 4), 0.5 if giant else 0.32, 0])
            items[number]['s'] = layers
    missing = {layer[0] for entry in items.values() for layer in entry['s']} - sounds
    assert not missing, missing
    mixes = {json.dumps(entry['s']) for entry in items.values()}
    assert len(mixes) == len(items), f'{len(items) - len(mixes)} sonidos repetidos'
    used = {name for entry in items.values() for name in [*entry.get('f', []), entry.get('b'), entry.get('t')] if name} | {'b.explosion', 'b.earthFireLarge', 'b.cristalStab', 'b.fireExplosion'}
    (FX / 'effects.json').write_text(json.dumps({'fx': {name: fx[name] for name in sorted(used)}, 'items': items}, separators=(',', ':')))
    print(len(items), 'personajes;', len(used), 'dibujos;', len(mixes), 'sonidos distintos;', (FX / 'effects.json').stat().st_size // 1024, 'kB; sin usar:', len(set(fx) - used))


if __name__ == '__main__':
    main()
