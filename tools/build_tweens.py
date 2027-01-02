#!/usr/bin/env python3
"""Dibujos intermedios para los personajes que en 2011 se dibujaron a saltos (unos 7 por segundo).

    python tools/build_tweens.py CARPETA_RIFE [--only a,b] [--part 0/3]

CARPETA_RIFE contiene el módulo `vsrife` 2.0.0 (PyPI, licencia MIT) con su modelo; hace falta PyTorch. La red calcula cuánto
se mueve cada punto entre dos dibujos y con eso se desplazan a la vez el color y la transparencia. Trabaja sobre
assets/html5/hd; `mids` en el JSON cuenta los intermedios ya añadidos, para no repetirlos.
"""
import argparse
import json
import sys
import types
from pathlib import Path

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
HD = Path(__file__).resolve().parent.parent / 'assets' / 'html5' / 'hd'
PAPER = 0.5
LIMIT = 4096
SMEAR, KEPT = 0.13, 0.95
OWN = {'cuyo', 'john_narvaez', 'pedro_narvaez'}  # Poses sueltas, sin dibujos consecutivos que enlazar.


class Tweener:
    def __init__(self, folder):
        module = types.ModuleType('vsrife')  # Su __init__ pide VapourSynth, que aquí no hace falta.
        module.__path__ = [str(Path(folder) / 'vsrife')]
        sys.modules['vsrife'] = module
        from vsrife.IFNet_HDv3 import IFNet
        self.net = IFNet(torch.device('cpu'))
        weights = torch.load(Path(folder) / 'vsrife' / 'flownet.pkl', map_location='cpu', weights_only=True)
        self.net.load_state_dict({key.replace('module.', ''): value for key, value in weights.items()}, strict=False)
        self.net.eval()

    @torch.inference_mode()
    def __call__(self, first, second):
        """Dos dibujos RGBA premultiplicados, del mismo tamaño → el de en medio."""
        height, width = first.shape[:2]
        tall, wide = -height % 128, -width % 128
        def entry(image):
            image = np.pad(image, ((0, tall), (0, wide), (0, 0)))
            seen = image[..., :3] + PAPER * (1 - image[..., 3:])
            return torch.from_numpy(np.concatenate([seen, image], 2).transpose(2, 0, 1)[None].astype(np.float32))
        _, _, merged = self.net(torch.cat((entry(first), entry(second)), 1), 0.5, [8, 4, 2, 1])
        return merged[3][0, 3:, :height, :width].numpy().transpose(1, 2, 0).clip(0, 1)


def tween(name, middle):
    meta = json.loads((HD / f'{name}.json').read_text())
    if meta.get('mids'):
        return None
    scale = meta['scale']
    with Image.open(HD / f'{name}.webp') as picture:
        atlas = picture.convert('RGBA')
    images = [atlas.crop((x, y, x + w, y + h)) for x, y, w, h, _, _ in meta['frames']]
    spots = [(x * scale, y * scale) for *_, x, y in meta['frames']]
    made, known = {}, len(images)

    def between(one, two):
        if one == two or min(one, two) < 0:
            return one
        if (one, two) in made or (two, one) in made:
            return made.get((one, two), made.get((two, one)))
        left = min(spots[one][0], spots[two][0]) - 12
        top = min(spots[one][1], spots[two][1]) - 12
        size = [int(np.ceil(max(spots[i][axis] + images[i].size[axis] for i in (one, two)) + 12 - (left, top)[axis])) for axis in (0, 1)]
        sheets = []
        for index in (one, two):
            page = Image.new('RGBa', size)
            page.paste(images[index].convert('RGBa'), (round(spots[index][0] - left), round(spots[index][1] - top)))
            sheets.append(np.asarray(page).astype(np.float32) / 255)
        drawn = middle(*sheets)
        alpha = drawn[..., 3:]
        solid = [(sheet[..., 3] > 0.9).sum() for sheet in sheets]
        lost = min(sheet[..., 3].sum() for sheet in sheets) * KEPT > alpha.sum()  # Un arma que se esfuma a medio golpe.
        if lost or ((alpha > 0.45) & (alpha < 0.9)).sum() > SMEAR * min(solid):  # Saltó demasiado: mejor el dibujo limpio.
            made[one, two] = one
            return one
        color = np.where(alpha > 0.004, drawn[..., :3] / np.maximum(alpha, 0.004), 0)
        result = Image.fromarray((np.concatenate([color.clip(0, 1), np.where(alpha > 0.02, alpha, 0)], 2) * 255).round().astype(np.uint8), 'RGBA')
        box = result.getchannel('A').getbbox() or (0, 0, 1, 1)
        images.append(result.crop(box))
        spots.append((left + box[0], top + box[1]))
        made[one, two] = len(images) - 1
        return made[one, two]

    for number, state in enumerate(meta['states']):
        frames, step = state['f'], state.get('s', 1)
        if len(frames) < 2 or step < 2:
            continue
        # Los bucles enlazan el final con el principio; la caída (15 a 19) se queda en el último dibujo.
        falls = 15 <= number < 20
        state['f'] = [drawn for index, frame in enumerate(frames) for drawn in (frame, frame if falls and index == len(frames) - 1 else between(frame, frames[(index + 1) % len(frames)]))]
        state['s'] = step // 2 if step % 2 == 0 else step / 2
    if not made:
        return None
    from build_html5_sprites import pack
    places, width, height = pack(images)
    if max(width, height) > LIMIT:
        raise ValueError(f'{name}: atlas de {width}x{height}')
    sheet = Image.new('RGBA', (width, height))
    frames = []
    for index, (image, (x, y)) in enumerate(zip(images, spots)):
        sheet.paste(image, places[index])
        frames.append([*places[index], *image.size, round(x / scale, 1), round(y / scale, 1)])
    meta.update(frames=frames, mids=len(images) - known)
    sheet.save(HD / f'{name}.webp', quality=74, alpha_quality=80, method=4)
    (HD / f'{name}.json').write_text(json.dumps(meta, separators=(',', ':')))
    return len(images) - known, len(made), (width, height), (HD / f'{name}.webp').stat().st_size // 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('rife', type=Path)
    parser.add_argument('--only', default='')
    parser.add_argument('--part', default='0/1')
    options = parser.parse_args()
    torch.set_num_threads(1)
    middle = Tweener(options.rife)
    names = [name for name in options.only.split(',') if name]
    for path in sorted(HD.glob('*.json')) if not names else ():
        meta = json.loads(path.read_text())
        if path.stem not in OWN and not meta.get('mids') and any(len(state['f']) > 1 and meta['fps'] / state.get('s', 1) < 16 for state in meta['states']):
            names.append(path.stem)
    part, parts = map(int, options.part.split('/'))
    for name in names[part::parts]:
        try:
            print(name, tween(name, middle), flush=True)
        except ValueError as error:
            print('FALLO', error, flush=True)


if __name__ == '__main__':
    main()
