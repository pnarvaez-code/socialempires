#!/usr/bin/env python3
"""Proyectiles, rayos y estallidos originales (assets/fx) en láminas WebP + JSON para HTML5.

  1. java -jar ffdec-cli.jar -onerror ignore -zoom 1 -format shape:png,morphshape:png_start_end \\
          -export shape,morphshape FORMAS assets/fx
  2. python tools/build_html5_fx.py FORMAS

El JSON es {"fps", "scale", "frames": [[x, y, w, h, ox, oy], …]}; ox y oy, respecto al punto de anclaje de Flash.
"""
import argparse
import json
import struct
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from analyze_swf import _decompress_swf
from build_html5_sprites import IDENTITY, Movie, ROOT, pack, read_cxform, read_matrix, read_rect, tags

SOURCE, OUT = ROOT / 'assets/fx', ROOT / 'assets/html5/fx'
LONGEST, BUDGET = 30, 420_000  # Fotogramas y píxeles por lámina.


SIZES = {0: 23, 1: 9, 2: 15, 3: 27, 6: 80}  # Bytes de cada filtro: sombra, desenfoque, resplandor, bisel y matriz de color.


def filters(name):
    """Los filtros de Flash que daban color a los rayos: (resplandores, matrices de color)."""
    _, _, data = _decompress_swf((SOURCE / f'{name}.swf').read_bytes())
    _, start = read_rect(data, 0)
    glows, hues = [], []
    bodies = [(data, start + 4)] + [(body, 4) for kind, body in tags(data, start + 4, len(data)) if kind == 39]
    for source, offset in bodies:
        for kind, body in tags(source, offset, len(source)):
            if kind != 70 or not body[1] & 1:
                continue
            flags, flags2, cursor = body[0], body[1], 4
            if flags2 & 8:
                cursor = body.index(0, cursor) + 1
            cursor += 2 if flags & 2 else 0
            if flags & 4:
                _, cursor = read_matrix(body, cursor)
            if flags & 8:
                _, cursor = read_cxform(body, cursor)
            cursor += 2 if flags & 16 else 0
            if flags & 32:
                cursor = body.index(0, cursor) + 1
            cursor += 2 if flags & 64 else 0
            count, cursor = body[cursor], cursor + 1
            for _ in range(count):
                which, cursor = body[cursor], cursor + 1
                if which not in SIZES:
                    break
                if which == 2:
                    red, green, blue, alpha, wide, high, power, options = struct.unpack_from('<4BiihB', body, cursor)
                    glows.append(((red, green, blue), alpha / 255, max(wide, high) / 65536, power / 256, bool(options & 128)))
                elif which == 6:
                    hues.append(struct.unpack_from('<20f', body, cursor))
                cursor += SIZES[which]
    return list(dict.fromkeys(glows))[:3], list(dict.fromkeys(hues))[:1]


def dress(item, glows, hues):
    """Aplica los filtros a un fotograma ya compuesto."""
    if item is None or not (glows or hues):
        return item
    image, left, top = item
    if hues:
        matrix = np.array(hues[0], np.float32).reshape(4, 5)
        pixels = np.asarray(image, np.float32)
        mixed = pixels @ matrix[:, :4].T + matrix[:, 4]
        mixed[..., 3] = np.where(pixels[..., 3] > 0, mixed[..., 3], 0)
        image = Image.fromarray(mixed.clip(0, 255).astype(np.uint8), 'RGBA')
    pad = int(min(40, max((glow[2] for glow in glows), default=0) * 1.2)) + 2
    canvas = Image.new('RGBA', (image.width + pad * 2, image.height + pad * 2))
    canvas.paste(image, (pad, pad))
    for color, opacity, blur, power, inner in glows:
        alpha = canvas.getchannel('A')
        around = np.asarray((Image.eval(alpha, lambda value: 255 - value) if inner else alpha).filter(ImageFilter.GaussianBlur(min(blur, 34) / 2.4)), np.float32)
        veil = Image.fromarray((around * min(power, 6) * opacity).clip(0, 255).astype(np.uint8), 'L')
        layer = Image.new('RGBA', canvas.size, (*color, 255))
        if inner:
            layer.putalpha(Image.fromarray(np.minimum(np.asarray(veil), np.asarray(alpha))))
            canvas.alpha_composite(layer)
        else:
            layer.putalpha(veil)
            layer.alpha_composite(canvas)
            canvas = layer
    return canvas, left - pad, top - pad


def convert(job):
    name, shapes = job
    movie = Movie(SOURCE / f'{name}.swf', shapes)
    length = min(200, movie.length(movie.root))
    skip = max(1, -(-length // LONGEST))
    ticks = range(0, length, skip)
    drawn = [movie.render(movie.parts({1: (movie.root, IDENTITY, None, 0, 0, 0)}, tick)) for tick in ticks]
    drawn = [dress(item, *filters(name)) for item in drawn]
    kept = [item for item in drawn if item]
    if not kept:
        return f'{name}: vacío'
    if all(item[0].tobytes() == kept[0][0].tobytes() and item[1:] == kept[0][1:] for item in kept):
        drawn = kept = kept[:1]
    area = sum(image.width * image.height for image, _, _ in kept)
    scale = min(1, (BUDGET / area) ** 0.5)
    images = [image.convert('RGBa').resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS).convert('RGBA') for image, _, _ in kept]
    places, width, height = pack(images)
    atlas, frames, at = Image.new('RGBA', (width, height)), [], iter(range(len(kept)))
    for index, image in enumerate(images):
        atlas.paste(image, places[index])
    for item in drawn:
        if item is None:
            frames.append(None)
            continue
        index = next(at)
        frames.append([*places[index], *images[index].size, item[1], item[2]])
    atlas.save(OUT / f'{name}.webp', quality=82, alpha_quality=88, method=6)
    (OUT / f'{name}.json').write_text(json.dumps({'fps': round(movie.fps / skip, 2), 'scale': round(scale, 4), 'frames': frames}, separators=(',', ':')))
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('shapes', type=Path)
    parser.add_argument('--jobs', type=int, default=3)
    options = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    names = sorted(path.stem for path in SOURCE.glob('[bpt].*.swf'))
    with ProcessPoolExecutor(options.jobs) as pool:
        for problem in pool.map(convert, [(name, options.shapes) for name in names]):
            if problem:
                print(problem)
    print(len(list(OUT.glob('*.webp'))), 'láminas')


if __name__ == '__main__':
    main()
