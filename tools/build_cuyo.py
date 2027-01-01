#!/usr/bin/env python3
"""Animaciones de Cuyo, el perro héroe, a partir de sus 20 poses dibujadas (tools/art/cuyo_poses.webp).

    python tools/build_cuyo.py [MODELO.param]

Con el modelo realesr-animevideov3-x4 (ver build_html5_hd.py) la versión de cerca queda más nítida.
Sustituye a lo que sacaría build_html5_sprites.py del SWF, que traía el suelo pegado a los pies.
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from build_html5_hd import HD, Upscaler, resize
from build_html5_sprites import OUTPUT, ROOT, pack

ART = ROOT / 'tools' / 'art'
COLUMNS, ROWS = (0, 205, 412, 618, 823, 1024), (0, 266, 519, 764, 1024)
SIZE = 0.89   # De píxeles del dibujo a píxeles del juego: unos 175 de alto.
BODY = [120, 168]  # Para el aro de selección, la barra de vida y los clics.
GROUND = 13   # Las patas delanteras pisan algo por debajo del centro de la casilla.
MIRRORED = {'bark': 3, 'leap': 9, 'look': 10, 'crouch': 19}
POSES = {'stand': 0, 'sit': 1, 'trot': 2, 'tilt': 4, 'walk': 6, 'lie': 7, 'paw': 8, 'land': 11, 'sleep': 13, 'low': 15, 'smile': 16, 'back': 17, **MIRRORED}

# nombre: (pose, giro, estirón vertical, avance, altura). Todas miran a la derecha.
FRAMES = {
    'stand': ('stand', 0, 1, 0, 0), 'stand+': ('stand', 0, 1.012, 0, 0), 'smile': ('smile', 0, 1, 0, 0), 'smile+': ('smile', 0, 1.014, 0, 0), 'look': ('look', 0, 1, 0, 0),
    'sit': ('sit', 0, 1, 0, 0), 'sit+': ('sit', 0, 1.012, 0, 0), 'tilt': ('tilt', 0, 1, 0, 0), 'paw': ('paw', 0, 1, 0, 0), 'paw+': ('paw', 2.5, 1.01, 0, 0), 'lie': ('lie', 0, 1, 0, 0),
    'back': ('back', 0, 1, 0, 0), 'back+': ('back', 0, 1.012, 0, 0),
    'run1': ('walk', 0, 0.98, 0, 0), 'run2': ('trot', 4, 1, 2, 5), 'run3': ('leap', 7, 1, 5, 13), 'run4': ('leap', 0, 1, 7, 18), 'run5': ('leap', -8, 1, 6, 10), 'run6': ('land', -2, 1, 3, 2),
    'hit1': ('crouch', 0, 0.97, -6, 0), 'hit2': ('land', 0, 0.96, -10, 0), 'hit3': ('leap', 6, 1, 16, 18), 'hit4': ('bark', -9, 1, 28, 6), 'hit5': ('bark', -4, 1, 24, 0), 'hit6': ('crouch', 0, 1, 8, 0),
    'fall1': ('low', 0, 0.98, 0, 0), 'fall2': ('lie', 0, 0.96, 0, 0), 'fall3': ('sleep', 0, 0.97, 0, 0), 'fall4': ('sleep', 0, 1, 0, 0),
}


def rest(*steps):
    """Respira despacio en cada postura: (nombre, respiraciones)."""
    return [frame for name, times in steps for frame in ([name] * 6 + [name + '+'] * 6 if name + '+' in FRAMES else [name] * 10) * times]


SIDE = rest(('stand', 5), ('smile', 4), ('stand', 3), ('look', 1))
AWAY = rest(('back', 6), ('look', 1), ('stand', 3))
WAVE = (['paw'] * 2 + ['paw+'] * 2) * 5
RUN = ['run1', 'run2', 'run3', 'run4', 'run5', 'run6']
BITE = ['hit1', 'hit2', 'hit3', 'hit4', 'hit5', 'hit5', 'hit6']
FALL = ['fall1', 'fall1', 'fall2', 'fall2', 'fall3', 'fall4']
# Direcciones 1 (de espaldas) a 5 (de frente) y fotogramas del juego (30 por segundo) que dura cada dibujo.
STATES = [(AWAY, 4), (AWAY, 4), (SIDE, 4), (SIDE, 4), (rest(('sit', 4), ('tilt', 2), ('sit', 2)) + WAVE + rest(('sit', 3), ('lie', 5)), 4),
          *[(RUN, 3)] * 5, *[(BITE, 3)] * 5, *[(FALL, 5)] * 5]


def poses(grow, upscale=None):
    sheet = Image.open(ART / 'cuyo_poses.webp').convert('RGBA')
    result = {}
    for name, index in POSES.items():
        row, column = divmod(index, 5)
        cell = sheet.crop((COLUMNS[column], ROWS[row], COLUMNS[column + 1], ROWS[row + 1]))
        cell = cell.crop(cell.getchannel('A').point(lambda value: 255 if value > 24 else 0).getbbox())
        if name in MIRRORED:
            cell = cell.transpose(Image.FLIP_LEFT_RIGHT)
        result[name] = cell if grow == 1 else upscale(cell, grow) if upscale else resize(cell, grow)
    return result


def draw(art, scale, settings):
    """Un fotograma recortado y su posición respecto al centro de la casilla, en píxeles del juego."""
    pose, angle, stretch, ahead, height = settings
    image = art[pose]
    image = image.convert('RGBa')
    if stretch != 1:
        image = image.resize((round(image.width * (2 - stretch)), round(image.height * stretch)), Image.LANCZOS)
    if angle:
        image = image.rotate(angle, Image.BICUBIC, expand=True)
        image = image.crop(image.getbbox())
    side = round(330 * scale)
    canvas, middle, ground = Image.new('RGBA', (side, side)), side // 2, round(side * 0.82)
    width, depth = image.width * 0.4 * (1 - height / 90), 15 * scale * (1 - height / 90)
    shadow = Image.new('L', canvas.size)
    x, y = middle + ahead * scale, ground - (GROUND - 2) * scale
    ImageDraw.Draw(shadow).ellipse((x - width, y - depth, x + width, y + depth), fill=round(105 * (1 - height / 60)))
    canvas.paste((22, 26, 34), (0, 0, side, side), shadow.filter(ImageFilter.GaussianBlur(4 * scale)))
    layer = Image.new('RGBa', canvas.size)
    layer.paste(image, (round(x - image.width / 2), round(ground - height * scale - image.height)))
    canvas.alpha_composite(layer.convert('RGBA'))
    box = canvas.getchannel('A').point(lambda value: 255 if value > 2 else 0).getbbox()
    return canvas.crop(box), round((box[0] - middle) / scale, 1), round((box[1] - ground) / scale + GROUND, 1)


def save(folder, art, scale, states, quality):
    names = list(dict.fromkeys(name for frames, _ in states for name in frames))
    drawn = [draw(art, scale, FRAMES[name]) for name in names]
    places, width, height = pack([image for image, _, _ in drawn])
    atlas, frames = Image.new('RGBA', (width, height)), []
    for index, (image, x, y) in enumerate(drawn):
        atlas.paste(image, places[index])
        frames.append([*places[index], *image.size, x, y])
    box = [170, 180]
    atlas.save(folder / 'cuyo.webp', quality=quality, alpha_quality=90, method=6)
    (folder / 'cuyo.json').write_text(json.dumps({'fps': 30, 'body': BODY, 'scale': round(scale, 5), 'frames': frames,
        'states': [{'f': [names.index(name) for name in sequence], 'b': box, 's': step} for sequence, step in states]}, separators=(',', ':')))
    print(folder.name, atlas.size, len(names), 'dibujos', (folder / 'cuyo.webp').stat().st_size // 1000, 'kB')


def portrait():
    folder = ROOT / 'assets' / 'html5' / 'thumbs'
    folder.mkdir(exist_ok=True)
    Image.open(ART / 'cuyo_retrato.webp').convert('RGB').resize((240, 240), Image.LANCZOS).save(folder / 'cuyo.jpg', quality=88)


if __name__ == '__main__':
    save(OUTPUT, poses(1), 1 / SIZE, STATES, 84)
    # En el juego se ve 3,5 veces más grande (COLOSSAL en html5_api.py).
    save(HD, poses(3.85 * SIZE, Upscaler(Path(sys.argv[1]), 4) if len(sys.argv) > 1 else None), 3.85, STATES, 80)
    portrait()
