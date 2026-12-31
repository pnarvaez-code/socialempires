#!/usr/bin/env python3
"""Marionetas: assets/html5/puppets. Cada dibujo se guarda en piezas sueltas con sus movimientos.

Un atlas de fotogramas obliga a reducir los dragones a una sexta parte de su tamaño. Aquí solo se
guardan una vez las piezas (cabeza, alas, cola…) al doble de su tamaño original y, por fotograma, la
matriz de cada una. El cliente las compone en directo: nítidas a cualquier distancia y a 30 imágenes
por segundo. El atlas normal sigue sirviendo mientras carga, para los clics y en equipos lentos.

  1. FFDec rasteriza las formas al doble de tamaño:
       java -jar ffdec-cli.jar -onerror ignore -zoom 2 -format shape:png,morphshape:png_start_end \\
            -export shape,morphshape FORMAS assets/buildingsprites
  2. python tools/build_html5_puppets.py FORMAS [--only 2003_bahamut_supreme] [--jobs 4]

NOMBRE.webp son las piezas. NOMBRE.bin, comprimido con zlib, contiene:
  uint32 largo de la cabecera · cabecera JSON, rellena hasta un múltiplo de 4 · datos
  cabecera: fps, parts [x, y, w, h en el atlas, x, y, ancho, alto en píxeles originales],
            states [[fotograma, …], …], lists (número de listas) y poses (número de poses)
  datos: uint32 inicio de cada lista (lists + 1) · int16 por columnas de las poses:
         pieza, opacidad/256, a, b, c, d /4096, x, y /8 · uint16 poses de todas las listas
"""
import argparse
import json
import struct
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from build_html5_sprites import MAX_LOOP, OUTPUT, OWN_ART, ROOT, SOURCE, Movie, pack, tint

PUPPETS = ROOT / 'assets' / 'html5' / 'puppets'
ZOOM = 2                # mayor detalle que se guarda respecto al original
BUDGET = 5_000_000      # píxeles de piezas por dibujo
FIGHT = 15              # reposo, marcha y ataque en cinco direcciones; caer dura un instante y usa el atlas
CALM = 10               # reposo y marcha: bucle completo; el resto, el mismo largo que el atlas normal
LONGEST = 240
MAX_PIECES = 150        # con más piezas por fotograma sale mejor el atlas


def shade(color):
    """Separa la opacidad, que se aplica al dibujar, del tinte, que se aplica a la pieza."""
    if color is None:
        return 256, None
    mult, add = color
    alpha = round(max(0, min(1, mult[3] + add[3] / 255)) * 256)
    tone = tuple(round(value * 16) / 16 for value in mult[:3]) + (1.0,), tuple(round(value / 8) * 8 for value in add[:3]) + (0,)
    return alpha, None if tone == ((1.0,) * 4, (0,) * 4) else tone


def convert(name, shapes, target=PUPPETS):
    movie = Movie(SOURCE / f'{name}.swf', shapes)
    roots = movie.sprites[movie.root]
    unit = len(roots) >= 20
    normal = json.loads((OUTPUT / f'{name}.json').read_text())
    pieces, poses, lists, states, reach = {}, {}, {}, [], {}
    total = frames = 0
    for number, display in enumerate(roots[:min(len(normal['states']), FIGHT if unit else 99)]):
        loop = max((movie.length(entry[0]) for entry in display.values()), default=1)
        loop = min(LONGEST if number < CALM or not unit else MAX_LOOP, loop)
        state = []
        for tick in range(loop):
            drawn = []
            for char, matrix, color in movie.parts(display, tick):
                alpha, tone = shade(color)
                if alpha < 3 or movie.shape(char) is None:
                    continue
                a, b, c, d, x, y = matrix
                stretch = max(np.hypot(a, b), np.hypot(c, d))
                if stretch < 0.01 or max(abs(a), abs(b), abs(c), abs(d)) > 7.9 or max(abs(x), abs(y)) > 4090:
                    continue
                key = (char, tone)
                piece = pieces.setdefault(key, len(pieces))
                reach[key] = max(reach.get(key, 0), stretch)
                pose = (piece, alpha, *(round(value * 4096) for value in (a, b, c, d)), round(x * 8), round(y * 8))
                drawn.append(poses.setdefault(pose, len(poses)))
            total += len(drawn)
            frames += 1
            state.append(lists.setdefault(tuple(drawn), len(lists)))
        states.append(state[:1] if len(set(state)) == 1 else state)
    if not pieces or len(poses) > 65535 or len(pieces) > 32000:
        return None
    if total / frames > MAX_PIECES:
        return None
    images = {key: movie.shape(key[0]) for key in pieces}
    detail = float(ZOOM)
    zoom = {key: max(0.05, image.width / max(1, movie.bounds[key[0]][2] - movie.bounds[key[0]][0])) for key, image in images.items()}
    size = lambda key: min(1.0, detail * reach[key] / zoom[key])  # noqa: E731
    area = lambda: sum(image.width * image.height * size(key) ** 2 for key, image in images.items())  # noqa: E731
    while area() > BUDGET:
        detail *= 0.97
    ready, parts = [], []
    for key, image in images.items():
        x, y = movie.bounds[key[0]][:2]
        small = image if key[1] is None else tint(image, key[1])
        if size(key) < 1:
            wanted = (max(1, round(image.width * size(key))), max(1, round(image.height * size(key))))
            small = small.convert('RGBa').resize(wanted, Image.LANCZOS).convert('RGBA')
        framed = Image.new('RGBA', (small.width + 2, small.height + 2))  # Borde libre: al girar no asoma la vecina.
        framed.paste(small, (1, 1))
        ready.append(framed)
        parts.append([small.width, small.height, round(x, 2), round(y, 2), round(image.width / zoom[key], 2), round(image.height / zoom[key], 2)])
    places, width, height = pack(ready)
    atlas = Image.new('RGBA', (width, height))
    for index, image in enumerate(ready):
        atlas.paste(image, places[index])
        parts[index] = [places[index][0] + 1, places[index][1] + 1, *parts[index]]
    header = json.dumps({'fps': movie.fps, 'detail': round(detail, 3), 'parts': parts, 'states': states, 'lists': len(lists), 'poses': len(poses)}, separators=(',', ':')).encode()
    header += b' ' * (-len(header) % 4)
    starts = np.cumsum([0] + [len(entry) for entry in lists]).astype('<u4')
    table = np.array(list(poses), dtype='<i4').reshape(-1, 8).T.astype('<u2')
    flat = np.array([pose for entry in lists for pose in entry], dtype='<u2')
    target.mkdir(parents=True, exist_ok=True)
    (target / f'{name}.bin').write_bytes(zlib.compress(struct.pack('<I', len(header)) + header + starts.tobytes() + table.tobytes() + flat.tobytes(), 9))
    atlas.save(target / f'{name}.webp', quality=86, alpha_quality=90, method=5)
    return detail, width * height / 1e6, total / frames, sum((target / f'{name}.{kind}').stat().st_size for kind in ('bin', 'webp')) // 1024


def attempt(job):
    try:
        return job[0], convert(*job)
    except Exception as error:  # Un SWF dañado no detiene el lote: se queda con el atlas normal.
        return job[0], f'FALLO {type(error).__name__}: {error}'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('shapes', type=Path)
    parser.add_argument('--only', default='')
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--missing', action='store_true')
    options = parser.parse_args()
    names = [name for name in options.only.split(',') if name] or sorted(path.name[:-4] for path in options.shapes.iterdir() if path.is_dir())
    names = [name for name in names if name not in OWN_ART and (OUTPUT / f'{name}.json').exists() and not (options.missing and (PUPPETS / f'{name}.bin').exists())]
    with ProcessPoolExecutor(options.jobs) as pool:
        for name, done in pool.map(attempt, [(name, options.shapes) for name in names]):
            print(name, done if isinstance(done, str) else 'se queda con el atlas' if done is None else 'x{:.2f} {:.1f} Mpx {:.0f} piezas {} KB'.format(*done), flush=True)


if __name__ == '__main__':
    main()
