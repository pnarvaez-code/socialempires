#!/usr/bin/env python3
"""Templos animados de Cuyo, de John y de Pedro Narváez, a partir de sus láminas (tools/art/templo_*.webp).

    python tools/build_hero_temples.py /ruta/realesrgan-x4plus-anime.param

El edificio es una pieza fija; encima se mueven por separado la figura de la cima, con las poses del personaje,
las llamas de los pebeteros, las gemas y los destellos. Sale una marioneta (assets/html5/puppets, el formato está en
build_html5_puppets.py) y un atlas pequeño para cuando se ve de lejos. Hace falta opencv-python-headless.
"""
import json
import struct
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import build_cuyo
import build_john
import build_pedro
from build_html5_hd import Upscaler
from build_html5_puppets import PUPPETS
from build_html5_sprites import OUTPUT, ROOT, pack
from build_html5_thumbs import THUMBS, fit

ART = ROOT / 'tools' / 'art'
WIDE = 432        # Cuatro casillas.
DETAIL = 2.5      # Píxeles guardados por píxel del juego.
FPS = 24
FAR = 0.66        # Escala del atlas de lejos.
FAR_STEP = 20     # Un dibujo del atlas por cada tantos fotogramas.

CUYO = {
    'name': 'templo_cuyo', 'left': 172, 'right': 862, 'top': 46, 'bottom': 994,
    'figure': [(438, 165), (452, 146), (476, 150), (504, 145), (522, 158), (524, 174), (564, 170), (592, 184), (620, 210), (592, 214), (606, 220), (609, 238), (588, 255), (580, 264),
               (583, 304), (562, 306), (556, 286), (541, 274), (541, 296), (516, 300), (516, 322), (490, 322), (488, 290), (478, 312), (454, 312), (453, 230), (448, 204), (444, 190)],
    'shade': [(476, 258), (562, 258), (562, 302), (500, 332), (476, 322)],
    'feet': (503, 314), 'size': 0.78, 'mirror': -1,
    # Llamas: centro, pie y ancho en la lámina. Las marcadas pasan por delante de la figura.
    'fires': [(430, 288, 30), (697, 297, 42), (263, 518, 34), (467, 597, 34), (526, 620, 34), (212, 837, 42), (401, 926, 42)],
    'front': [(526, 334, 30)], 'bowl': (506, 318, 546, 352),
    'gems': [], 'stars': [], 'holes': [],
    # Por debajo de la figura y de las llamas: cielo, suelo, alfombra y la columna del fondo, copiada de la de delante.
    'under': [('sky', [(400, 100), (625, 100), (625, 262), (597, 249), (553, 232), (400, 300)]), ('sky', [(412, 232), (452, 232), (452, 276), (412, 276)]),
              ('sky', [(678, 230), (724, 230), (724, 283), (678, 283)]), ('sky', [(242, 460), (286, 460), (286, 503), (242, 503)]),
              ('fill', (222, 190, 126), [(445, 281), (553, 232), (630, 264), (640, 285), (560, 325), (505, 330), (440, 300)]), ('fill', (160, 142, 128), [(553, 232), (640, 267), (640, 273), (553, 240)]),
              ('line', (58, 36, 26), 2, [(445, 281), (553, 232), (640, 267)]),
              ('copy', (-112, -35), [(631, 187), (655, 194), (674, 187), (674, 261), (680, 272), (655, 282), (625, 272), (631, 261)]),
              ('fill', (158, 50, 45), [(440, 313), (583, 247), (627, 269), (500, 328)]), ('line', (58, 26, 22), 1.5, [(440, 313), (583, 247), (627, 269), (500, 328)]),
              ('line', (226, 128, 74), 1.5, [(448, 314), (583, 252), (617, 270), (495, 325)])],
}
JOHN = {
    'name': 'templo_john', 'left': 175, 'right': 850, 'top': 26, 'bottom': 988,
    'figure': [(556, 146), (545, 176), (524, 198), (542, 202), (548, 216), (547, 246), (560, 247), (571, 258), (569, 274), (550, 294), (548, 312), (556, 348), (530, 352), (505, 328),
               (492, 350), (468, 352), (474, 324), (462, 332), (452, 328), (462, 308), (440, 314), (430, 300), (438, 286), (418, 284), (424, 262), (450, 250), (488, 252), (476, 224),
               (460, 234), (458, 220), (474, 208), (476, 188), (500, 180)],
    'shade': [(486, 314), (540, 314), (540, 352), (486, 352)],
    'feet': (511, 344), 'size': 0.72, 'mirror': 1,
    'fires': [(250, 722, 24), (268, 737, 26), (377, 772, 28), (421, 783, 28), (615, 781, 28)],
    'front': [], 'bowl': None,
    'gems': [(310, 260, 368, 330), (206, 406, 266, 474), (278, 408, 308, 454), (181, 562, 210, 610), (704, 328, 760, 394), (776, 396, 828, 464), (816, 544, 844, 592)],
    'stars': [(464, 177, 15), (490, 140, 9), (514, 98, 8), (676, 124, 15), (690, 162, 7)],
    'holes': [(612, 136), (620, 148), (629, 165), (634, 178), (639, 205), (553, 146), (640, 190), (636, 250)],
    'under': [('sky', [(410, 120), (505, 120), (500, 290), (440, 302), (410, 316)]), ('fill', (224, 219, 211), [(440, 304), (490, 292), (610, 300), (610, 330), (440, 330)]), ('line', (104, 74, 40), 6, [(428, 308), (500, 288)]), ('line', (222, 178, 98), 4.5, [(428, 308), (500, 288)]),
              ('copy', (-140, -35), [(638, 204), (665, 214), (687, 203), (687, 212), (680, 226), (681, 232), (679, 330), (680, 348), (665, 355), (638, 345), (638, 336), (643, 330), (643, 238), (640, 228)]),
              ('fill', (178, 130, 66), [(528, 146), (541, 148), (541, 173), (528, 173)]),
              ('sky', [(541, 150), (560, 146), (552, 158), (547, 175), (546, 202), (543, 202), (544, 172), (536, 162)]),
              ('copy', (0, 38), [(546, 206), (561, 206), (561, 245), (546, 245)]), ('copy', (0, 53), [(546, 230), (561, 230), (561, 253), (546, 253)]),
              ('copy', (0, -20), [(561, 284), (580, 284), (580, 304), (561, 304)]), ('copy', (0, -40), [(561, 284), (580, 284), (580, 304), (561, 304)]),
              ('oval', (233, 229, 222), (438, 313, 584, 366)), ('oval', (193, 66, 54), (448, 317, 571, 362)), ('ring', (222, 140, 70), (452, 320, 567, 359))],
}


PEDRO = {
    'name': 'templo_pedro', 'left': 257, 'right': 1745, 'top': 70, 'bottom': 1911, 'sheet': 2000,  # Medidas tomadas sobre 2000 píxeles.
    'figure': [(833, 178), (862, 203), (882, 260), (897, 310), (902, 335), (920, 337), (920, 356), (905, 362), (925, 378), (960, 385), (965, 370), (985, 364), (1000, 362), (992, 340), (994, 315), (1010, 302),
               (1040, 302), (1047, 330), (1044, 350), (1040, 365), (1060, 361), (1080, 374), (1101, 405), (1099, 435), (1113, 450), (1106, 475), (1121, 510), (1146, 540), (1167, 570), (1161, 600), (1139, 623),
               (1130, 590), (1086, 592), (1086, 640), (1093, 660), (1085, 680), (1063, 672), (1060, 635), (1045, 602), (1010, 604), (1006, 625), (1003, 657), (950, 665), (943, 650), (970, 632), (975, 598),
               (950, 592), (935, 582), (938, 619), (916, 590), (914, 565), (935, 535), (955, 490), (970, 450), (970, 422), (940, 427), (910, 410), (915, 422), (900, 415), (898, 395), (883, 385), (883, 365),
               (860, 372), (860, 355), (875, 348), (866, 330), (860, 290), (833, 215)],
    'shine': [(800, 160), (874, 186), (896, 250), (908, 318), (880, 332), (845, 326), (806, 240)],
    'shade': [(960, 560), (1060, 560), (1165, 622), (1085, 690), (1020, 680), (945, 672)],
    'feet': (1014, 668), 'size': 0.68, 'mirror': 1,
    'fires': [(787, 541, 24), (858, 532, 46), (1251, 597, 46), (806, 671, 28), (1189, 670, 24), (1297, 628, 26), (522, 1299, 46), (818, 1381, 44), (467, 1741, 50), (755, 1817, 50)],
    'front': [(988, 705, 30)], 'bowl': None,
    'gems': [], 'holes': [], 'fresh': [(1080, 214, 46), (1088, 92, 20), (948, 160, 16), (1258, 196, 16), (1338, 378, 14)], 'stars': [],
    'halos': [(685, 860, 46), (489, 1163, 30), (709, 977, 20), (930, 1022, 20), (1047, 932, 20), (1118, 972, 20), (1318, 949, 20), (1431, 891, 20)],
    'under': [('sky', [(790, 150), (905, 150), (927, 265), (906, 310), (900, 350), (862, 425), (790, 425)]), ('sky', [(974, 318), (1190, 318), (1190, 514), (1100, 494), (974, 494)]),
              ('fill', (212, 168, 88), [(826, 299), (912, 293), (906, 318)]), ('line', (74, 50, 28), 2.5, [(912, 293), (826, 299), (906, 318)]),
              ('copy', (-302, -50), [(1186, 392), (1248, 410), (1282, 390), (1272, 425), (1270, 516), (1246, 536), (1186, 540)]),
              ('fill', (172, 164, 166), [(946, 470), (972, 462), (972, 566), (946, 580)]),
              ('fill', (232, 226, 218), [(974, 540), (1192, 552), (1240, 650), (1140, 712), (860, 690), (880, 590), (974, 580)]),
              *[('line', (222, 196, 150), 9, [(x, 500), (x, 546)]) for x in range(988, 1120, 22)],
              ('line', (104, 74, 40), 13, [(972, 499), (1040, 492), (1118, 498)]), ('line', (214, 180, 116), 10, [(972, 499), (1040, 492), (1118, 498)]),
              ('line', (104, 74, 40), 11, [(972, 548), (1040, 543), (1118, 548)]), ('line', (204, 170, 108), 8, [(972, 548), (1040, 543), (1118, 548)]),
              ('oval', (216, 174, 94), (867, 598, 1181, 716)), ('oval', (232, 226, 218), (886, 608, 1162, 706)),
              ('fill', (70, 119, 176), [(882, 680), (1122, 546), (1192, 556), (1196, 602), (1028, 708)]), ('line', (30, 44, 74), 3, [(882, 680), (1122, 546)]),
              ('line', (212, 196, 132), 4.5, [(897, 686), (1134, 552)]), ('line', (212, 196, 132), 4.5, [(1012, 702), (1192, 596)])],
}


def measured(hero):
    """Pasa las medidas a los píxeles de la lámina guardada."""
    ratio = Image.open(ART / f"{hero['name']}.webp").width / hero.get('sheet', 1024)
    if ratio == 1:
        return hero
    grow = lambda value: [grow(item) for item in value] if isinstance(value, (list, tuple)) else round(value * ratio) if isinstance(value, (int, float)) else value  # noqa: E731
    result = {key: value if key in ('name', 'size', 'mirror', 'sheet') else grow(value) for key, value in hero.items()}
    result['under'] = [(kind, values[0], *grow(values[1:])) if kind in ('fill', 'line', 'oval', 'ring') else (kind, *grow(values)) for kind, *values in hero['under']]
    return result


def still(pose, frames):
    return [(pose, 0, 0, 0)] * frames


def waves(pose, times, length, angle=0, hop=0):
    """Repite un vaivén: gira y salta siguiendo media onda."""
    return [(pose, angle * np.sin(np.pi * step / length), hop * np.sin(np.pi * step / length), 0) for _ in range(times) for step in range(length)]


ACTS = {
    'templo_cuyo': still('stand', 54) + still('look', 34) + still('stand', 20) + waves('bark', 3, 9, 5, 4) + still('stand', 14) + waves('bark', 2, 9, 5, 4)
    + still('smile', 44) + still('sit', 18) + waves('paw', 4, 10, 3) + still('sit', 21),
    'templo_john': still('cheer', 40) + waves('cheer', 3, 12, 0, 16) + still('cheer', 18) + still('sword', 26) + still('high', 5) + still('leap', 4) + still('low', 12)
    + still('sword', 16) + still('shoulder', 48) + still('block', 24) + still('guard', 11),
    'templo_pedro': still('cheer', 44) + waves('cheer', 3, 12, 0, 13) + still('cheer', 16) + still('guard', 44) + still('spell', 48) + still('guard', 16) + still('special', 30)
    + still('shield', 36) + still('guard', 14),
}


def underneath(picture, steps, blank):
    """Repinta lo que tapaban la figura y las llamas, con las medidas tomadas sobre la lámina."""
    size = 4
    height, width = picture.shape[:2]
    layer = Image.new('RGBA', (width * size, height * size))
    brush = ImageDraw.Draw(layer)
    for kind, *values in steps:
        points = [(x * size, y * size) for x, y in values[-1]] if kind not in ('oval', 'ring') else [value * size for value in values[-1]]
        if kind == 'sky':
            brush.polygon(points, fill=(*map(int, blank), 255))
        elif kind == 'fill':
            brush.polygon(points, fill=(*values[0], 255))
        elif kind == 'line':
            brush.line(points, fill=(*values[0], 255), width=round(values[1] * size), joint='curve')
        elif kind == 'oval':
            brush.ellipse(points, fill=(*values[0], 255), outline=(92, 70, 52, 255), width=5)
        elif kind == 'ring':
            brush.ellipse(points, outline=(*values[0], 255), width=6)
        elif kind == 'copy':
            box = (min(x for x, _ in values[1]), min(y for _, y in values[1]), max(x for x, _ in values[1]), max(y for _, y in values[1]))
            piece = Image.fromarray(picture[box[1]:box[3], box[0]:box[2]]).resize(((box[2] - box[0]) * size, (box[3] - box[1]) * size), Image.BICUBIC)
            mask = Image.new('L', piece.size)
            ImageDraw.Draw(mask).polygon([((x - box[0]) * size, (y - box[1]) * size) for x, y in values[1]], fill=255)
            layer.paste(piece, ((box[0] + values[0][0]) * size, (box[1] + values[0][1]) * size), mask)
    return np.asarray(layer.convert('RGBa').resize((width, height), Image.BOX).convert('RGBA')).astype(np.float32)


def matte(crop, alpha):
    """Pieza con transparencia: el color se aviva bajo el borde para que no arrastre el fondo claro."""
    alpha = np.clip(alpha, 0, 1)
    solid = (alpha > 0.85).astype(np.uint8)
    spread = cv2.inpaint(crop, ((solid == 0) & (alpha > 0)).astype(np.uint8) * 255, 3, cv2.INPAINT_TELEA)
    return Image.fromarray(np.dstack([spread, (alpha * 255).astype(np.uint8)]), 'RGBA')


def ground(picture, holes, sky):
    """Quita el fondo de papel: todo lo liso que toca el borde o queda encerrado en arcos y huecos. La sombra pasa a ser transparente."""
    height, width = picture.shape[:2]
    soft = cv2.bilateralFilter(picture, 7, 14, 5)
    light = soft.astype(int).min(2)
    flat = soft.astype(int).max(2) - light
    edges = cv2.morphologyEx(soft, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)).max(2)
    paper = ((light > 222) & (flat < 22) & (edges < 12)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(paper, connectivity=4)
    rim = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))) - {0}
    outside = np.isin(labels, list(rim)).astype(np.uint8)
    # La sombra difuminada continúa el papel con cambios muy suaves.
    flood = np.zeros((height + 2, width + 2), np.uint8)
    flood[1:-1, 1:-1] = ((edges > 9) | (flat > 30)).astype(np.uint8) * (1 - outside)
    canvas = soft.copy()
    for x, y in ((2, 2), (width - 3, 2), (2, height - 3), (width - 3, height - 3)):
        cv2.floodFill(canvas, flood, (x, y), (0, 0, 0), (3, 3, 3), (3, 3, 3), 4 | cv2.FLOODFILL_MASK_ONLY | (2 << 8))
    outside |= (flood[1:-1, 1:-1] == 2).astype(np.uint8)
    for index in range(1, count):  # Huecos de arcos y barandillas: papel puro rodeado de dibujo.
        where = labels == index
        if index not in rim and stats[index, cv2.CC_STAT_AREA] >= 60 and np.median(picture[where], axis=0).min() > 232:
            outside[where] = 1
    for x, y in holes:
        mask = np.zeros((height + 2, width + 2), np.uint8)
        cv2.floodFill(soft.copy(), mask, (x, y), (0, 0, 0), (9, 9, 9), (9, 9, 9), 4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (1 << 8))
        outside |= mask[1:-1, 1:-1]
    outside |= sky.astype(np.uint8)
    # El borde claro que queda pegado al contorno también es papel; al pie, hasta que topa con la línea del dibujo.
    pale = ((light > 196) & (flat < 30)).astype(np.uint8)
    lower = pale * ((light > 176) & (np.arange(height)[:, None] > height * 0.72))
    cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    for step in range(45):
        outside |= cv2.dilate(outside, cross) & (pale if step < 4 else lower)
    outside = cv2.dilate(cv2.morphologyEx(outside, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)), np.ones((3, 3), np.uint8))
    clear = float(np.median(light[4:40, 4:200])) - 7  # El papel no es blanco puro.
    dark = np.clip((clear - cv2.GaussianBlur(light.astype(np.float32), (0, 0), 3)) / clear * 1.5, 0, 0.5)
    low = np.clip((np.arange(height) - height * 0.55) / (height * 0.12), 0, 1)[:, None]  # Arriba no hay suelo donde hacer sombra.
    inside = cv2.GaussianBlur((1 - outside).astype(np.float32), (0, 0), 0.7)
    return picture, inside, dark * low * outside


def enlarge(upscaler, image, scale):
    """A trozos: entera no cabe en memoria."""
    if scale <= 1.02:
        return image.convert('RGBa').resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS).convert('RGBA')
    side, edge = 256, 16
    big = Image.new('RGBA', (image.width * 4, image.height * 4))
    for top in range(0, image.height, side):
        for left in range(0, image.width, side):
            box = (max(0, left - edge), max(0, top - edge), min(image.width, left + side + edge), min(image.height, top + side + edge))
            tile = upscaler(image.crop(box), 4)
            inner = ((left - box[0]) * 4, (top - box[1]) * 4, (min(image.width, left + side) - box[0]) * 4, (min(image.height, top + side) - box[1]) * 4)
            big.paste(tile.crop(inner), (left * 4, top * 4))
    return big.convert('RGBa').resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS).convert('RGBA')


def flames(picture):
    """Las dos llamas que en la lámina de Cuyo arden sobre papel, sueltas y con su pie difuminado."""
    found = []
    for left, top, right, bottom in ((676, 236, 719, 300), (246, 470, 281, 521)):
        crop = picture[top:bottom, left:right]
        blue = crop[..., 2].astype(np.float32)
        height, width = blue.shape
        foot = np.clip((height - np.arange(height)) / 9, 0, 1)[:, None]
        side = np.clip(1.25 - ((np.arange(width) - width / 2) / (width * 0.43)) ** 2 * np.clip((np.arange(height)[:, None] - height * 0.55) / (height * 0.3), 0, 1), 0, 1)
        found.append(matte(crop, np.clip((212 - blue) / 70, 0, 1) * foot * side))
    return found


def gem(crop):
    values = crop.astype(int)
    red = ((values[..., 0] - np.minimum(values[..., 1], values[..., 2])) > 92).astype(np.uint8)
    red = cv2.morphologyEx(red, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    lines, _ = cv2.findContours(red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    filled = np.zeros_like(red)
    cv2.drawContours(filled, [line for line in lines if cv2.contourArea(line) > 8], -1, 1, -1)
    return matte(crop, cv2.GaussianBlur(filled.astype(np.float32), (0, 0), 0.6))


def glow(color, side=64):
    spot = np.hypot(*np.mgrid[-1:1:side * 1j, -1:1:side * 1j])
    alpha = np.clip(1 - spot, 0, 1) ** 2 * 200
    return Image.fromarray(np.dstack([np.full((side, side, 3), color, np.uint8), alpha.astype(np.uint8)]), 'RGBA')


def star(side=96):
    x, y = np.abs(np.mgrid[-1:1:side * 1j, -1:1:side * 1j])
    light = np.clip(1 - (x ** 0.55 + y ** 0.55), 0, 1)
    alpha = np.clip(light * 3.2, 0, 1) * 255
    tone = np.stack([np.full_like(x, 255), 214 + 41 * np.clip(light * 2, 0, 1), 90 + 165 * np.clip(light * 2, 0, 1)], 2)
    return Image.fromarray(np.dstack([tone, alpha]).astype(np.uint8), 'RGBA')


class Scene:
    """Piezas y, por fotograma, dónde va cada una: (pieza, opacidad, matriz)."""
    def __init__(self):
        self.parts, self.frames = [], []

    def add(self, image, x, y, scale):
        """`x` e `y`: esquina de la pieza respecto a su propio punto de apoyo, en píxeles del juego."""
        self.parts.append((image, x, y, image.width / scale, image.height / scale))
        return len(self.parts) - 1


def place(part, x, y, wide=1, tall=1, lean=0, turn=0, alpha=1):
    """Apoya una pieza en (x, y), con su ancho, alto, inclinación y giro."""
    cos, sin = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    return part, alpha, np.array([[cos, -sin], [sin, cos]]) @ np.array([[wide, lean], [0, tall]]), (x, y)


def perform(hero, upscaler, fire):
    picture = np.asarray(Image.open(ART / f"{hero['name']}.webp").convert('RGB')).copy()
    unit = WIDE / (hero['right'] - hero['left'])      # De la lámina a píxeles del juego.
    tall = (hero['bottom'] - hero['top']) * unit
    at = lambda x, y: ((x - hero['left']) * unit, (y - hero['top']) * unit)  # noqa: E731
    gems = [(gem(picture[top:bottom, left:right]), (left + right) / 2, (top + bottom) / 2, left, top) for left, top, right, bottom in hero['gems']]
    gone = np.zeros(picture.shape[:2], np.uint8)
    for left, top, right, bottom in hero['gems']:
        cv2.rectangle(gone, (left - 6, top - 8), (right + 6, bottom + 2), 1, -1)
    for x, y, size in hero['stars']:
        cv2.circle(gone, (x, y), size + 9, 1, -1)
    blank = np.median(picture[4:40, 4:200].reshape(-1, 3), axis=0)
    picture[gone > 0] = blank  # Alrededor solo había papel.
    gone = np.zeros(picture.shape[:2], np.uint8)
    for x, foot, width in hero['fires'] + hero['front']:
        tall_flame = width * 1.75
        rows = np.linspace(0, 1, 24)
        half = width * 0.5 * np.minimum(1, np.sin(np.pi * np.clip(rows * 0.72 + 0.28, 0, 1)) + 0.12)
        cv2.fillPoly(gone, [np.array([(x - side, foot + 1 - row * tall_flame) for side, row in zip(half, rows)] + [(x + side, foot + 1 - row * tall_flame) for side, row in zip(half[::-1], rows[::-1])], np.int32)], 1)
    gone = cv2.dilate(gone, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    figure = np.zeros_like(gone)
    for shape in (hero['figure'], hero['shade'], hero.get('shine', hero['shade'])):
        cv2.fillPoly(figure, [np.array(shape)], 1)
    gone |= cv2.dilate(figure, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    for left, top, right, bottom in [hero['bowl']] if hero['bowl'] else []:  # Borde del pebetero de delante: se conserva.
        cv2.ellipse(gone, ((left + right) // 2, top + 4), (17, 7), 0, 0, 180, 1, -1)
    under = underneath(picture, hero['under'], blank)
    filled = cv2.inpaint(picture, gone, 4, cv2.INPAINT_TELEA).astype(np.float32)
    share = under[..., 3:] / 255 * gone[..., None]
    picture = (filled * (1 - share) + under[..., :3] * share).astype(np.uint8)
    solid, inside, dark = ground(picture, hero['holes'], (gone > 0) & (under[..., 3] > 250) & (np.abs(under[..., :3] - blank.astype(int)).max(2) < 1))
    alpha = inside + dark * (1 - inside)
    color = solid * (inside / np.maximum(alpha, 1e-3))[..., None]
    base = Image.fromarray(np.dstack([color, alpha * 255]).clip(0, 255).astype(np.uint8), 'RGBA')
    base = base.crop((hero['left'] - 40, hero['top'], hero['right'] + 60, hero['bottom'] + 20))

    scene = Scene()
    scale = unit * DETAIL
    big = enlarge(upscaler, base, scale)
    building = scene.add(big, -40 * unit, 0, DETAIL)
    if hero['bowl']:
        left, top, right, bottom = hero['bowl']
        mask = Image.new('L', big.size)
        corner = [(value - origin) * scale for value, origin in zip(hero['bowl'], (hero['left'] - 40, hero['top']) * 2)]
        ImageDraw.Draw(mask).ellipse(corner, fill=255)
        piece = big.copy()
        piece.putalpha(Image.fromarray((np.asarray(mask.filter(ImageFilter.GaussianBlur(2))) / 255 * np.asarray(big.getchannel('A'))).astype(np.uint8)))
        corner = [round(value) for value in corner]
        bowl = scene.add(piece.crop(corner), corner[0] / DETAIL - 40 * unit, corner[1] / DETAIL, DETAIL)

    zoom = DETAIL * hero['size']
    if hero['name'] == 'templo_cuyo':
        art = build_cuyo.poses(zoom * build_cuyo.SIZE, upscaler)
        shoot = lambda name: build_cuyo.draw(art, zoom, (name, 0, 1, 0, 0))  # noqa: E731
    elif hero['name'] == 'templo_john':
        art = Image.open(ART / 'john_poses.webp').convert('RGBA')
        shoot = lambda name: build_john.draw(art, zoom, (name, 0, 1, 0, 0))  # noqa: E731
    else:
        art = Image.open(ART / 'pedro_poses.webp').convert('RGBA')
        shoot = lambda name: build_pedro.draw(art, {}, zoom, (name, 0, 1, 0, 0))  # noqa: E731
    poses = {}
    for name in dict.fromkeys(step[0] for step in ACTS[hero['name']]):
        image, x, y = shoot(name)
        poses[name] = scene.add(image, x * hero['size'], y * hero['size'], DETAIL)
    tongues = []
    for image in fire:
        for shown in (image, image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)):
            large = upscaler(shown, 4).convert('RGBa').resize((round(shown.width * 1.6), round(shown.height * 1.6)), Image.LANCZOS).convert('RGBA')
            tongues.append(scene.add(large, -shown.width / 2, -shown.height, large.width / shown.width))
    cold = scene.add(glow((70, 170, 255)), -8, -8, 4) if hero.get('halos') else None
    warm, rosy, spark = scene.add(glow((255, 150, 40)), -8, -8, 4), scene.add(glow((255, 40, 70)), -8, -8, 4), scene.add(star(), -8, -8, 6)
    jewels = []
    for image, x, y, left, top in gems:
        large = upscaler(image, 4).convert('RGBa').resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS).convert('RGBA')
        jewels.append((scene.add(large, (left - x) * unit, (top - y) * unit, DETAIL), x, y, image.width * unit))

    acts = ACTS[hero['name']]
    total = len(acts)
    rng = np.random.default_rng(7)
    order = [[int(value) for value in rng.integers(0, 4, total // 3 + 1)] for _ in hero['fires'] + hero['front']]
    def burn(number, x, foot, width, frame):
        phase = 2 * np.pi * frame / total
        sway = np.sin(phase * 13 + number * 2.1) * 0.5 + np.sin(phase * 29 + number) * 0.5
        size = width * unit / 42
        where = at(x, foot)
        return [place(warm, where[0], where[1] - width * unit * 0.5, width * unit / 8 * (1.15 + sway * 0.1), width * unit / 8 * (1.15 + sway * 0.1), alpha=0.45),
                place(tongues[order[number][frame // 3]], *where, size * (1 - sway * 0.05), size * (1.05 + sway * 0.13), lean=-sway * 0.12 * size)]
    for frame, (pose, angle, hop, _) in enumerate(acts):
        phase = 2 * np.pi * frame / total
        drawn = [place(building, 0, 0)]
        for index, (x, foot, width) in enumerate(hero['fires']):
            drawn += burn(index, x, foot, width, frame)
        for index, (part, x, y, width) in enumerate(jewels):
            lift = np.sin(phase * 4 + index * 1.3) * 4
            where = at(x, y)
            drawn += [place(rosy, where[0], where[1] + lift, width * 0.75 / 8, width * 0.1, alpha=0.5 + 0.3 * np.sin(phase * 6 + index * 2)), place(part, where[0], where[1] + lift)]
        for index, (x, y, size) in enumerate(hero.get('halos', [])):
            drawn.append(place(cold, *at(x, y), size * unit / 8, size * unit * 0.15, alpha=0.45 + 0.4 * np.sin(phase * 5 + index * 1.4)))
        breath = np.sin(phase * 10) * 0.012
        feet = at(*hero['feet'])
        drawn.append(place(poses[pose], feet[0], feet[1] - hop * 0.6, hero['mirror'] * (1 - breath), 1 + breath, turn=-angle * hero['mirror'] * 1.0))
        for index, (x, y, size) in enumerate(hero['stars'] + hero.get('fresh', [])):
            shine = max(0, np.sin(phase * 5 + index * 1.9)) ** 2
            if shine > 0.02:
                drawn.append(place(spark, *at(x, y), size * unit * 0.1875 * (0.5 + shine / 2), size * unit * 0.1875 * (0.5 + shine / 2), turn=shine * 20, alpha=shine))
        if hero['bowl']:
            drawn.append(place(bowl, 0, 0))
        for index, (x, foot, width) in enumerate(hero['front'], len(hero['fires'])):
            drawn += burn(index, x, foot, width, frame)
        scene.frames.append(drawn)
    return scene, tall


def compose(scene, frame, tall, scale):
    """Monta un fotograma: para el atlas de lejos, la miniatura y para revisarlo."""
    side = 30
    page = Image.new('RGBA', (round((WIDE + 2 * side) * scale), round((tall + side) * scale)))
    for part, alpha, matrix, (x, y) in scene.frames[frame]:
        image, px, py, pw, ph = scene.parts[part]
        full = np.eye(3)
        full[:2, :2], full[:2, 2] = matrix, (x + side, y)
        full = np.diag((scale, scale, 1)) @ full @ np.array([[pw / image.width, 0, px], [0, ph / image.height, py], [0, 0, 1]])
        small = max(1, int(1 / max(abs(np.linalg.det(full[:2, :2])) ** 0.5, 1e-3)))
        if small > 1:  # Se reduce antes: si no, al encogerlo salen dientes.
            image = image.convert('RGBa').resize((max(1, image.width // small), max(1, image.height // small)), Image.BOX).convert('RGBA')
            full = full @ np.diag((scene.parts[part][0].width / image.width, scene.parts[part][0].height / image.height, 1))
        layer = image.convert('RGBa').transform(page.size, Image.AFFINE, tuple(np.linalg.inv(full)[:2].ravel()), Image.BICUBIC)
        if alpha < 1:
            layer = Image.eval(layer, lambda value, share=alpha: int(value * share))
        page.alpha_composite(layer.convert('RGBA'))
    return page, side


def puppet(name, scene):
    images = [part[0] for part in scene.parts]
    spots, width, height = pack(images)
    atlas = Image.new('RGBA', (width, height))
    parts, rows, order, starts, states, known = [], [], [], [0], [], {}
    for index, (image, px, py, pw, ph) in enumerate(scene.parts):
        atlas.paste(image, spots[index])
        parts.append([*spots[index], *image.size, round(px, 3), round(py, 3), round(pw, 3), round(ph, 3)])
    for mirror in (1, -1):  # «Girar» lo refleja.
        states.append(list(range(len(starts) - 1, len(starts) - 1 + len(scene.frames))))
        for drawn in scene.frames:
            for part, alpha, matrix, (x, y) in drawn:
                (a, c), (b, d) = matrix
                row = (part, round(min(1, max(0, alpha)) * 256), round(a * mirror * 4096), round(b * 4096), round(c * mirror * 4096), round(d * 4096), round((x if mirror > 0 else WIDE - x) * 8), round(y * 8))
                if max(map(abs, row)) > 32767:
                    raise ValueError(f'{name}: {row} no cabe')
                order.append(known.setdefault(row, len(known)))
            starts.append(len(order))
    rows = list(known)
    header = json.dumps({'fps': FPS, 'detail': DETAIL, 'own': len(parts), 'strip': 0, 'parts': parts, 'states': states, 'lists': len(starts) - 1, 'poses': len(rows)}, separators=(',', ':')).encode()
    header += b' ' * (-len(header) % 4)
    table = np.array(rows, '<i4').T.astype('<i2')
    (PUPPETS / f'{name}.bin').write_bytes(zlib.compress(struct.pack('<I', len(header)) + header + np.array(starts, '<u4').tobytes() + table.tobytes() + np.array(order, '<u2').tobytes(), 9))
    atlas.save(PUPPETS / f'{name}.webp', quality=88, alpha_quality=92, method=6)
    print(name, atlas.size, len(parts), 'piezas', len(rows), 'poses', [(PUPPETS / f'{name}.{kind}').stat().st_size // 1024 for kind in ('webp', 'bin')], 'kB')


def far(name, scene, tall):
    shots = [compose(scene, frame, tall, FAR) for frame in range(0, len(scene.frames), FAR_STEP)]
    side, images = shots[0][1], [shot[0] for shot in shots]
    half = len(images)
    cuts = [image.getchannel('A').point(lambda value: 255 if value > 2 else 0).getbbox() for image in images]
    pieces = [image.crop(cut) for image, cut in zip(images, cuts)]
    places = [(cut[0] / FAR - side, cut[1] / FAR) for cut in cuts]
    places += [(WIDE - x - piece.width / FAR, y) for piece, (x, y) in zip(pieces, places)]
    pieces += [piece.transpose(Image.Transpose.FLIP_LEFT_RIGHT) for piece in pieces]
    spots, width, height = pack(pieces)
    atlas = Image.new('RGBA', (width, height))
    for index, piece in enumerate(pieces):
        atlas.paste(piece, spots[index])
    atlas.save(OUTPUT / f'{name}.webp', quality=86, alpha_quality=90, method=6)
    (OUTPUT / f'{name}.json').write_text(json.dumps({'fps': FPS, 'scale': FAR, 'frames': [[*spots[index], *piece.size, round(x, 1), round(y, 1)] for index, (piece, (x, y)) in enumerate(zip(pieces, places))],
        'states': [{'f': list(range(first, first + half)), 'b': [WIDE, round(tall, 1)], 's': FAR_STEP} for first in (0, half)]}, separators=(',', ':')))
    whole, _ = compose(scene, 0, tall, 2)
    fit(whole.crop(whole.getchannel('A').point(lambda value: 255 if value > 20 else 0).getbbox())).save(THUMBS / f'{name}.jpg', quality=90, optimize=True, progressive=True)
    print(name, 'de lejos', atlas.size, half, (OUTPUT / f'{name}.webp').stat().st_size // 1024, 'kB')


def main():
    upscaler = Upscaler(Path(sys.argv[1]), 4)
    fire = flames(np.asarray(Image.open(ART / 'templo_cuyo.webp').convert('RGB')))
    for hero in map(measured, (CUYO, JOHN, PEDRO)):
        if len(sys.argv) > 2 and hero['name'] not in sys.argv[2:]:
            continue
        scene, tall = perform(hero, upscaler, fire)
        puppet(hero['name'], scene)
        far(hero['name'], scene, tall)


if __name__ == '__main__':
    main()
