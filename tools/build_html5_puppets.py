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
         · lámina WebP de `strip` bytes con las piezas a partir de la número `own` (las de la caída)
"""
import argparse
import io
import json
import struct
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from build_html5_sprites import MAX_LOOP, OUTPUT, OWN_ART, ROOT, SOURCE, Movie, pack, tint

PUPPETS = ROOT / 'assets' / 'html5' / 'puppets'
ZOOM = 2                # mayor detalle que se guarda respecto al original
BUDGET = 5_000_000      # píxeles de piezas por dibujo
FIGHT = 15              # reposo, marcha y ataque en cinco direcciones; después viene la caída
# Caída: cuánto se juntan los tonos parecidos y píxeles para las piezas que solo salen ahí.
FALLS = ((4, 250_000), (8, 250_000), (8, 500_000), (8, 1_000_000))
FLEETING = 0.25         # pieza fugaz (fuego, brillos): sale en menos de esta parte de cada movimiento
FLOORS = (0.5, 0.35, 0.3)  # detalle de las fugaces: el primero con el que el cuerpo queda como el original
ROOMY = 7_000_000       # último recurso, para los pocos que ni así llegan
CALM = 10               # reposo y marcha: bucle completo; el resto, el mismo largo que el atlas normal
LONGEST = 240
MAX_PIECES = 150        # con más piezas por fotograma sale mejor el atlas


def shade(color, coarse=1):
    """Separa la opacidad, que se aplica al dibujar, del tinte, que se aplica a la pieza."""
    if color is None:
        return 256, None
    mult, add = color
    alpha = round(max(0, min(1, mult[3] + add[3] / 255)) * 256)
    fine, step = 16 / coarse, 8 * coarse
    tone = tuple(round(value * fine) / fine for value in mult[:3]) + (1.0,), tuple(round(value / step) * step for value in add[:3]) + (0,)
    return alpha, None if tone == ((1.0,) * 4, (0,) * 4) else tone


class Cast:
    """Piezas, poses y listas de un dibujo."""

    def __init__(self, movie):
        self.movie = movie
        self.pieces, self.poses, self.lists, self.reach, self.stay = {}, {}, {}, {}, {}
        self.total = self.frames = 0

    def act(self, display, longest, coarse=1, prefer=()):
        """Añade un movimiento. Las piezas con un tono que ya esté en `prefer` se reutilizan."""
        movie, state, seen = self.movie, [], {}
        loop = min(longest, max((movie.length(entry[0]) for entry in display.values()), default=1))
        for tick in range(loop):
            drawn = []
            for char, matrix, color in movie.parts(display, tick):
                alpha, tone = shade(color)
                if (char, tone) not in prefer:
                    tone = shade(color, coarse)[1]
                if alpha < 3 or movie.shape(char) is None:
                    continue
                a, b, c, d, x, y = matrix
                stretch = max(np.hypot(a, b), np.hypot(c, d))
                if stretch < 0.01 or max(abs(a), abs(b), abs(c), abs(d)) > 7.9 or max(abs(x), abs(y)) > 4090:
                    continue
                key = (char, tone)
                piece = self.pieces.setdefault(key, len(self.pieces))
                seen.setdefault(key, set()).add(tick)
                self.reach[key] = max(self.reach.get(key, 0), stretch)
                pose = (piece, alpha, *(round(value * 4096) for value in (a, b, c, d)), round(x * 8), round(y * 8))
                drawn.append(self.poses.setdefault(pose, len(self.poses)))
            self.total += len(drawn)
            self.frames += 1
            state.append(self.lists.setdefault(tuple(drawn), len(self.lists)))
        for key, ticks in seen.items():
            self.stay[key] = max(self.stay.get(key, 0), len(ticks) / loop)
        return state[:1] if len(set(state)) == 1 else state


def fit(cast, keys, detail, budget):
    """Mayor detalle con el que esas piezas caben en `budget` píxeles."""
    movie = cast.movie
    images = {key: movie.shape(key[0]) for key in keys}
    zoom = {key: max(0.05, image.width / max(1, movie.bounds[key[0]][2] - movie.bounds[key[0]][0])) for key, image in images.items()}

    def sizes(body, effects):
        return {key: min(1.0, (effects if cast.stay[key] < FLEETING else body) * cast.reach[key] / zoom[key]) for key in images}

    def fits(body, effects, budget=budget):
        return sum(image.width * image.height * size ** 2 for image, size in zip(images.values(), sizes(body, effects).values())) <= budget

    top = detail
    while not fits(detail, detail):
        detail *= 0.97
    # Si no cabe todo a buen tamaño, antes que el cuerpo ceden las piezas fugaces.
    effects = body = detail
    if detail < 1 and budget == BUDGET:
        for floor, room in [(floor, BUDGET) for floor in FLOORS] + [(FLOORS[-1], ROOMY)]:
            effects = body = min(detail, floor)
            while body < top and fits(body * 1.03, effects, room):
                body = min(top, body * 1.03)
            if body >= 0.9:
                break
        if body < detail * 1.1:
            effects = body = detail
    return body, images, zoom, sizes(body, effects)


def sheet(cast, fitted):
    """Lámina con las piezas al tamaño elegido y su ficha."""
    _, images, zoom, size = fitted
    ready, parts = [], []
    for key, image in images.items():
        x, y = cast.movie.bounds[key[0]][:2]
        small = image if key[1] is None else tint(image, key[1])
        if size[key] < 1:
            wanted = (max(1, round(image.width * size[key])), max(1, round(image.height * size[key])))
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
    return atlas, parts


def before(path):
    if not path.exists():
        return None
    data = zlib.decompress(path.read_bytes())
    return json.loads(data[4:4 + struct.unpack_from('<I', data)[0]])


def convert(name, shapes, target=PUPPETS):
    movie = Movie(SOURCE / f'{name}.swf', shapes)
    roots = movie.sprites[movie.root]
    unit = len(roots) >= 20
    normal = json.loads((OUTPUT / f'{name}.json').read_text())
    cast = Cast(movie)
    states = [cast.act(display, LONGEST if number < CALM or not unit else MAX_LOOP)
              for number, display in enumerate(roots[:min(len(normal['states']), FIGHT if unit else 99)])]
    if not cast.pieces or cast.total / cast.frames > MAX_PIECES:
        return None
    fitted = fit(cast, list(cast.pieces), float(ZOOM), BUDGET)
    if len(cast.poses) > 65535 or len(cast.pieces) > 32000:
        return None
    atlas, parts = sheet(cast, fitted)
    own, spare, strip = len(cast.pieces), [], b''
    if unit and len(normal['states']) >= FIGHT + 5:
        # La caída: casi todo son las mismas piezas; las nuevas van en una lámina pequeña dentro del .bin.
        kept = {key: dict(getattr(cast, key)) for key in ('pieces', 'poses', 'lists', 'reach', 'stay')}
        known = set(cast.pieces)
        for coarse, room in FALLS:
            vars(cast).update({key: dict(value) for key, value in kept.items()})
            fall = [cast.act(display, MAX_LOOP, coarse, known) for display in roots[FIGHT:FIGHT + 5]]
            extra = list(cast.pieces)[own:]
            fitted_fall = fit(cast, extra, min(fitted[0], 1.0), room) if extra else None
            if not extra or fitted_fall[0] >= min(fitted[0], 1.0) * 0.7:
                break
        if len(cast.poses) > 65535:
            vars(cast).update(kept)
        else:
            states += fall
            if extra:
                image, spare = sheet(cast, fitted_fall)
                packed = io.BytesIO()
                image.save(packed, 'WEBP', quality=82, alpha_quality=85, method=5)
                strip = packed.getvalue()
    old = before(target / f'{name}.bin')
    same = bool(old) and old['parts'][:own] == parts and (target / f'{name}.webp').exists()
    header = json.dumps({'fps': movie.fps, 'detail': round(fitted[0], 3), 'own': own, 'strip': len(strip), 'parts': parts + spare, 'states': states, 'lists': len(cast.lists), 'poses': len(cast.poses)}, separators=(',', ':')).encode()
    header += b' ' * (-len(header) % 4)
    starts = np.cumsum([0] + [len(entry) for entry in cast.lists]).astype('<u4')
    table = np.array(list(cast.poses), dtype='<i4').reshape(-1, 8).T.astype('<u2')
    flat = np.array([pose for entry in cast.lists for pose in entry], dtype='<u2')
    target.mkdir(parents=True, exist_ok=True)
    (target / f'{name}.bin').write_bytes(zlib.compress(struct.pack('<I', len(header)) + header + starts.tobytes() + table.tobytes() + flat.tobytes() + strip, 9))
    if not same:  # La lámina solo cambia si cambian sus piezas.
        atlas.save(target / f'{name}.webp', quality=86, alpha_quality=90, method=5)
    return fitted[0], atlas.width * atlas.height / 1e6, cast.total / cast.frames, sum((target / f'{name}.{kind}').stat().st_size for kind in ('bin', 'webp')) // 1024, 'igual' if same else 'LAMINA', len(spare), len(strip) // 1024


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
            print(name, done if isinstance(done, str) else 'se queda con el atlas' if done is None else 'x{:.2f} {:.1f} Mpx {:.0f} piezas {} KB {} caída {} ({} KB)'.format(*done), flush=True)


if __name__ == '__main__':
    main()
