#!/usr/bin/env python3
"""Miniaturas de la tienda a 240x240: assets/html5/thumbs.

Las originales miden 90x90 y en pantallas modernas se ven borrosas. Los edificios se vuelven a
componer desde su marioneta (assets/html5/puppets) y los retratos se amplían con Real-ESRGAN,
con el mismo modelo que usa build_html5_hd.py.

    python tools/build_html5_thumbs.py MODELO.param [--only a,b] [--missing]
"""
import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_html5_hd import Upscaler  # noqa: E402
from build_html5_sprites import OUTPUT, OWN_ART, ROOT  # noqa: E402
from get_game_config import get_game_config  # noqa: E402

THUMBS = ROOT / 'assets' / 'html5' / 'thumbs'
PUPPETS = ROOT / 'assets' / 'html5' / 'puppets'
ORIGINALS = ROOT / 'assets' / 'buildingthumbs'
SIDE = 240
PORTRAIT = {'1403_deco'}  # Su gema usa un brillo de Flash que la marioneta no reproduce.
FRONT = 3  # Estado en el que las unidades miran hacia el jugador.


def compose(name, state):
    """Primer fotograma de la marioneta, recortado a lo dibujado."""
    data = zlib.decompress((PUPPETS / f'{name}.bin').read_bytes())
    size = struct.unpack_from('<I', data)[0]
    head = json.loads(data[4:4 + size])
    at = 4 + size
    starts = np.frombuffer(data, '<u4', head['lists'] + 1, at)
    at += starts.nbytes
    table = np.frombuffer(data, '<i2', head['poses'] * 8, at).reshape(8, -1)
    order = np.frombuffer(data, '<u2', -1, at + table.nbytes)
    atlas = Image.open(PUPPETS / f'{name}.webp').convert('RGBA')
    if not head['states'][min(state, len(head['states']) - 1)]:
        return None
    first = head['states'][min(state, len(head['states']) - 1)][0]
    drawn, corners = [], []
    for pose in order[starts[first]:starts[first + 1]]:
        piece, alpha, *rest = (int(value) for value in table[:, pose])
        a, b, c, d = (value / 4096 for value in rest[:4])
        x, y = rest[4] / 8, rest[5] / 8
        u, v, w, h, px, py, pw, ph = head['parts'][piece]
        drawn.append((atlas.crop((u, v, u + w, v + h)), alpha, np.array([[a, c, x], [b, d, y], [0, 0, 1]]) @ np.array([[pw / w, 0, px], [0, ph / h, py], [0, 0, 1]])))
        corners += [drawn[-1][2] @ (i, j, 1) for i in (0, w) for j in (0, h)]
    if not drawn:
        return None
    box = np.array(corners)[:, :2]
    (left, top), (right, bottom) = box.min(0), box.max(0)
    zoom = min(4 * SIDE / max(right - left, bottom - top), 4)
    canvas = Image.new('RGBA', (max(1, round((right - left) * zoom)), max(1, round((bottom - top) * zoom))))
    view = np.array([[zoom, 0, -left * zoom], [0, zoom, -top * zoom], [0, 0, 1]])
    for image, alpha, matrix in drawn:
        full = view @ matrix
        if abs(np.linalg.det(full)) < 1e-6:
            continue
        inverse = np.linalg.inv(full)
        layer = image.convert('RGBa').transform(canvas.size, Image.AFFINE, tuple(inverse[:2].ravel()), Image.BICUBIC)
        if alpha < 256:
            layer = Image.eval(layer, lambda value, share=alpha / 256: int(value * share))
        canvas.alpha_composite(layer.convert('RGBA'))
    filled = canvas.getchannel('A').point(lambda value: 255 if value > 20 else 0).getbbox()
    return canvas.crop(filled) if filled else None


def still(name):
    """Primer fotograma del atlas, para los dibujos sin marioneta."""
    x, y, width, height = json.loads((OUTPUT / f'{name}.json').read_text())['frames'][0][:4]
    return Image.open(OUTPUT / f'{name}.webp').convert('RGBA').crop((x, y, x + width, y + height))


def fit(image):
    image = image.convert('RGBa')
    image.thumbnail((SIDE - 8, SIDE - 8), Image.LANCZOS)
    pixels = np.asarray(image.convert('RGBA')).astype(float)
    light = (pixels[..., :3].mean(2) * pixels[..., 3]).sum() / max(1, pixels[..., 3].sum())
    page = Image.new('RGBA', (SIDE, SIDE), '#7fa3cc' if light > 225 else 'white')  # Lo blanco no se vería sobre blanco.
    page.alpha_composite(image.convert('RGBA'), ((SIDE - image.width) // 2, (SIDE - image.height) // 2))
    return page.convert('RGB')


def original(name):
    try:
        return Image.open(ORIGINALS / f'{name}.jpg').convert('RGB')
    except OSError:  # Falta o está dañada.
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('model', type=Path)
    parser.add_argument('--only', default='')
    parser.add_argument('--missing', action='store_true')
    parser.add_argument('--part', default='0/1')
    options = parser.parse_args()
    items = get_game_config()['items']
    kinds = {}
    for item in items:
        kinds.setdefault(item['img_name'], item['type'])
    names = options.only.split(',') if options.only else sorted(kinds)
    part, parts = map(int, options.part.split('/'))
    upscale = Upscaler(options.model, 1)
    THUMBS.mkdir(parents=True, exist_ok=True)
    for name in names[part::parts]:
        target = THUMBS / f'{name}.jpg'
        if name not in kinds or name in OWN_ART or not (OUTPUT / f'{name}.json').exists() or (options.missing and target.exists()):
            continue
        old = original(name)
        image = None
        if (kinds[name] == 'b' and name not in PORTRAIT or old is None) and (PUPPETS / f'{name}.bin').exists():
            image = compose(name, 0 if kinds[name] == 'b' else FRONT)
        elif old is None:
            image = still(name)
        if image is not None:
            ready = fit(image)
        elif old is not None and max(old.size) < SIDE:
            big = Image.fromarray(upscale.run(np.asarray(old)).round().astype(np.uint8))
            big.thumbnail((SIDE, SIDE), Image.LANCZOS)
            ready = big
        else:
            continue
        ready.save(target, quality=90, optimize=True, progressive=True)


if __name__ == '__main__':
    main()
