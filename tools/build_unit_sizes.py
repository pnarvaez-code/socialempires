#!/usr/bin/env python3
"""Cuánto se agranda cada personaje para que no quede diminuto junto a los dragones: config/unit_sizes.json.

Los dibujos originales son de épocas distintas: un soldado de 2011 mide 65 píxeles, el Coloso de Rodas 450 y
los últimos dragones 900. Cada clase tiene una altura de referencia; quien ya la alcanza no cambia, y quien
es más bajo se acerca a ella sin adelantar a otro más alto de su clase.

    python tools/build_unit_sizes.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPRITES = ROOT / 'assets' / 'html5' / 'sprites'
# Clase: altura de referencia y cuánto se conserva de la diferencia (1 = todo, 0 = todos iguales).
CLASSES = {
    'colossal': (720, 0.35), 'dragon': (620, 0.5), 'big': (480, 0.45), 'medium': (360, 0.5),
    'baby': (330, 0.5), 'siege': (270, 0.5), 'small': (230, 0.5), 'animal': (170, 0.5),
}
MOST = 2.5
COLOSSAL = re.compile(r'^(titán|coloso|dios|diosa|pequeño dios|zeus|hades|poseidón)\b', re.I)
ANIMALS = {'sheep', 'cow', 'horse', 'boar', 'pet'}
# Atlas sostiene un sol: cuenta su cuerpo, no la bola.
BODY = {2114: 290}


def kind(item, tall):
    groups = set(item['groups'].split())
    if groups & {'god', 'colossus'} or COLOSSAL.match(item['name']):
        return 'colossal'
    if 'dragon' in groups:
        return 'dragon'
    if 'draggy' in groups:
        return 'baby'
    if groups & ANIMALS:
        return 'animal'
    # El original llama «small» también a gólems y ents: manda lo que miden.
    return next((name for name in ('big', 'medium', 'siege') if name in groups), 'medium' if tall > 150 else 'small')


def height(item):
    """Alto del dibujo en reposo; en los alargados (carros, cañones, jabalíes) cuenta también el largo."""
    meta = json.loads((ROOT / f"{item['sprite'].split('?')[0].lstrip('/')}.json").read_text())
    frame = meta['states'][min(2, len(meta['states']) - 1)]['f'][0]
    if frame < 0:
        return None
    _, _, wide, tall = meta['frames'][frame][:4]
    return max(tall, wide * 0.7) / meta.get('scale', 1)


def main():
    from html5_api import catalog_items
    sizes = {}
    for item in catalog_items():
        # Los huevos y los héroes propios, que ya traen su tamaño, se quedan como están.
        if item['type'] != 'u' or not item.get('sprite') or item.get('size') or item['name'].startswith('Huevo'):
            continue
        tall = BODY.get(item['id']) or height(item)
        if not tall:
            continue
        reference, keep = CLASSES[kind(item, tall)]
        grow = min(MOST, (reference / tall) ** (1 - keep))
        if grow > 1.04:
            sizes[item['id']] = round(grow, 2)
    target = ROOT / 'config' / 'unit_sizes.json'
    target.write_text(json.dumps(dict(sorted(sizes.items())), separators=(',', ':')) + '\n')
    print(f'{len(sizes)} personajes más grandes, entre x{min(sizes.values())} y x{max(sizes.values())}')


if __name__ == '__main__':
    main()
