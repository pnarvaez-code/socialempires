#!/usr/bin/env python3
"""Animaciones de Pedro Narváez, el Ingeniero Imperial, a partir de sus poses (tools/art/pedro_poses.webp).

    python tools/build_pedro.py

La lámina trae las diez poses a la misma escala, con el cuerpo centrado y los pies en la misma línea.
"""
import json

from PIL import Image, ImageDraw, ImageFilter

from build_html5_hd import HD
from build_html5_sprites import OUTPUT, ROOT, pack

ART = ROOT / 'tools' / 'art'
NAMES = ('guard', 'walk', 'run', 'leap', 'slash', 'spell', 'shield', 'special', 'hurt', 'cheer')
CELL, AXIS, FEET = (1000, 1060), 500, 985
SIZE = 0.238   # De píxeles de la lámina a píxeles del juego: unos 168 de alto, como Cuyo y John.
BODY = [84, 164]  # Para el aro de selección, la barra de vida y los clics.
GROUND = 9

# nombre: (pose, giro, estirón vertical, avance, altura). Todas miran a la derecha.
FRAMES = {
    **{name + breath: (name, 0, stretch, 0, 0) for name in ('guard', 'spell', 'shield') for breath, stretch in (('', 1), ('+', 1.012))},
    'cheer': ('cheer', 0, 1, 0, 0), 'cheer+': ('cheer', 0, 1, 0, 7),
    'run1': ('walk', 2, 0.985, 0, 0), 'run2': ('walk', -4, 1, 1, 5), 'run3': ('run', -2, 1.01, 3, 11), 'run4': ('run', 0, 1, 3, 6), 'run5': ('run', 3, 0.98, 2, 0), 'run6': ('walk', -2, 1, 1, 3),
    'hit1': ('shield', 3, 0.97, -6, 0), 'hit2': ('leap', 3, 1, 4, 20), 'hit3': ('leap', -5, 1, 14, 28), 'hit4': ('slash', 4, 1.01, 20, 6), 'hit5': ('slash', 0, 1, 24, 0), 'hit6': ('slash', -2, 0.98, 20, 0), 'hit7': ('walk', 0, 1, 8, 0),
    'slam1': ('special', 0, 1, 10, 0), 'slam2': ('special', 0, 0.975, 10, 0), 'slam3': ('special', 0, 1.01, 10, 0),
    'fall1': ('hurt', 4, 1, -3, 4), 'fall2': ('hurt', 24, 1, -8, 6), 'fall3': ('hurt', 52, 1, 14, 2), 'fall4': ('hurt', 80, 1, 34, 2), 'fall5': ('hurt', 84, 0.98, 36, 0),
}


def rest(*steps):
    """Respira despacio en cada postura: (nombre, respiraciones)."""
    return [frame for name, times in steps for frame in ([name] * 6 + [name + '+'] * 6) * times]


CHEER = (['cheer'] * 2 + ['cheer+'] * 2) * 4
SIDE = rest(('guard', 6), ('spell', 3), ('guard', 4), ('shield', 3))
FRONT = rest(('guard', 5), ('spell', 3), ('shield', 2)) + CHEER
RUN = ['run1', 'run2', 'run3', 'run4', 'run5', 'run6']
SLASH = ['hit1', 'hit2', 'hit3', 'hit4', 'hit5', 'hit6', 'hit7']
SLAM = ['hit1', 'hit2', 'hit3', 'slam1', 'slam2', 'slam3', 'hit7']  # De frente clava la espada: la «habilidad especial» de su ficha.
FALL = ['fall1', 'fall1', 'fall2', 'fall3', 'fall4', 'fall5']
STATES = [*[(SIDE, 4)] * 4, (FRONT, 4), *[(RUN, 3)] * 5, *[(SLASH, 3)] * 4, (SLAM, 3), *[(FALL, 5)] * 5]


def draw(sheet, scale, settings):
    """Un fotograma recortado y su posición respecto al centro de la casilla, en píxeles del juego."""
    pose, angle, stretch, ahead, height = settings
    row, column = divmod(NAMES.index(pose), 5)
    cell = sheet.crop((column * CELL[0], row * CELL[1], (column + 1) * CELL[0], (row + 1) * CELL[1])).convert('RGBa')
    # Se dibuja grande y se reduce al final: los giros no pierden detalle.
    side = 1800
    middle, ground = side // 2, 1400
    layer = Image.new('RGBa', (side, side))
    cell = cell.resize((round(CELL[0] * (2 - stretch)), round(CELL[1] * stretch)), Image.LANCZOS)
    layer.paste(cell, (round(middle - AXIS * (2 - stretch)), round(ground - FEET * stretch)))
    if angle:
        layer = layer.rotate(angle, Image.BICUBIC, center=(middle, ground - (60 if pose == 'hurt' else 0)))
    layer = layer.transform(layer.size, Image.AFFINE, (1, 0, -ahead / SIZE, 0, 1, height / SIZE), Image.BICUBIC)
    lift = 1 - max(0, height) / 90
    shadow = Image.new('L', (side, side))
    wide, deep = (230 if pose == 'hurt' and angle > 40 else 135) * lift, 38 * lift
    x, y = middle + ahead / SIZE - (150 if angle > 40 else 0), ground - 14
    ImageDraw.Draw(shadow).ellipse((x - wide, y - deep, x + wide, y + deep), fill=round(105 * lift))
    canvas = Image.new('RGBA', (side, side))
    canvas.paste((22, 26, 34), (0, 0, side, side), shadow.filter(ImageFilter.GaussianBlur(13)))
    canvas.alpha_composite(layer.convert('RGBA'))
    small = round(side * SIZE * scale)
    canvas = canvas.convert('RGBa').resize((small, small), Image.LANCZOS).convert('RGBA')
    box = canvas.getchannel('A').point(lambda value: 255 if value > 2 else 0).getbbox()
    unit = small / side / SIZE
    return canvas.crop(box), round(box[0] / unit - middle * SIZE, 1), round(box[1] / unit - ground * SIZE + GROUND, 1)


def save(folder, sheet, scale, states, quality):
    names = list(dict.fromkeys(name for frames, _ in states for name in frames))
    drawn = [draw(sheet, scale, FRAMES[name]) for name in names]
    places, width, height = pack([image for image, _, _ in drawn])
    atlas, frames = Image.new('RGBA', (width, height)), []
    for index, (image, x, y) in enumerate(drawn):
        atlas.paste(image, places[index])
        frames.append([*places[index], *image.size, x, y])
    atlas.save(folder / 'pedro_narvaez.webp', quality=quality, alpha_quality=90, method=6)
    (folder / 'pedro_narvaez.json').write_text(json.dumps({'fps': 30, 'body': BODY, 'scale': scale, 'frames': frames,
        'states': [{'f': [names.index(name) for name in sequence], 'b': [170, 180], 's': step} for sequence, step in states]}, separators=(',', ':')))
    print(folder.name, atlas.size, len(names), 'dibujos', (folder / 'pedro_narvaez.webp').stat().st_size // 1000, 'kB')


if __name__ == '__main__':
    poses = Image.open(ART / 'pedro_poses.webp').convert('RGBA')
    save(OUTPUT, poses, 1.12, STATES, 86)
    save(HD, poses, 3.85, STATES, 80)  # En el juego se ve 3,5 veces más grande (COLOSSAL en html5_api.py).
    Image.open(ART / 'pedro_retrato.webp').convert('RGB').resize((240, 240), Image.LANCZOS).save(ROOT / 'assets/html5/thumbs/pedro_narvaez.jpg', quality=88)
