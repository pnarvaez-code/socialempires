#!/usr/bin/env python3
"""Templos de Cuyo y de John Narváez, con la misma idea que el del dragón supremo: su cabeza tallada al frente y su figura en lo alto.

    python tools/build_hero_temples.py --ffdec /ruta/ffdec-cli.jar --model /ruta/realesrgan-x4plus-anime.param

La escalinata, el arco y las llamas salen de edificios originales de 2011 (golemstatue, altarheroes y perrodorado);
las cabezas y las figuras, de los retratos y las poses de cada personaje (tools/art). Hace falta opencv-python-headless.
"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from build_html5_hd import Upscaler
from build_html5_sprites import OUTPUT, ROOT, pack
from build_html5_thumbs import THUMBS, fit

ART = ROOT / 'tools' / 'art'
SWFS = ROOT / 'assets' / 'buildingsprites'
WIDE, TALL = 1728, 2300  # Se compone a 4 píxeles por píxel del juego: 432 de ancho, cuatro casillas.
SCALE = 2                # El atlas se guarda a la mitad.

# Contorno aproximado de las cabezas en los retratos de 480x480; GrabCut lo ajusta al dibujo.
CUYO_HEAD = [(0, 185), (14, 158), (60, 108), (110, 98), (150, 104), (200, 82), (284, 62), (286, 38), (336, 12), (420, 34), (458, 60), (472, 96), (440, 102),
             (414, 86), (412, 112), (394, 142), (408, 235), (404, 300), (414, 360), (408, 436), (340, 474), (240, 478), (160, 446), (126, 385), (126, 340),
             (118, 300), (122, 250), (100, 246), (58, 218), (42, 236), (10, 258)]
JOHN_HEAD = [(48, 46), (62, 34), (88, 42), (134, 92), (155, 116), (156, 98), (184, 108), (210, 68), (236, 108), (272, 98), (278, 124), (296, 120), (332, 72),
             (392, 36), (408, 46), (406, 130), (384, 215), (376, 260), (378, 296), (344, 352), (308, 396), (300, 440), (248, 466), (172, 468), (116, 420),
             (96, 370), (72, 312), (58, 250), (68, 200), (56, 130)]


def ramp(image, stops, soft=None):
    """Repinta por luminosidad con una escala de colores: así la cabeza parece tallada en metal."""
    pixels = np.asarray(image).astype(float)
    light = pixels[..., :3] @ (0.3, 0.59, 0.11) / 255
    where, colors = [stop[0] for stop in stops], np.array([stop[1] for stop in stops], float)
    painted = np.dstack([np.interp(light, where, colors[:, channel]) for channel in range(3)])
    share = 1 if soft is None else np.asarray(soft).astype(float)[..., None] / 255
    pixels[..., :3] = pixels[..., :3] * (1 - share) + painted * share
    return Image.fromarray(pixels.clip(0, 255).astype(np.uint8), 'RGBA')


def head(name, outline, upscaler, width):
    picture = np.asarray(Image.open(ART / f'{name}_retrato.webp').convert('RGB'))
    shape = Image.new('L', (480, 480))
    ImageDraw.Draw(shape).polygon(outline, fill=255)
    inside = np.asarray(shape.filter(ImageFilter.MinFilter(13)))
    near = np.asarray(shape.filter(ImageFilter.MaxFilter(5)))
    mask = np.where(inside > 0, cv2.GC_FGD, np.where(near > 0, cv2.GC_PR_FGD, cv2.GC_BGD)).astype(np.uint8)
    cv2.grabCut(picture[..., ::-1].copy(), mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 5, cv2.GC_INIT_WITH_MASK)
    kept = Image.fromarray(np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8))
    kept = kept.filter(ImageFilter.MedianFilter(9)).filter(ImageFilter.GaussianBlur(0.8))
    cut = Image.fromarray(np.dstack([cv2.bilateralFilter(picture, 7, 26, 5), np.asarray(kept)]))
    cut = cut.crop(kept.point(lambda value: 255 if value > 20 else 0).getbbox())
    big = upscaler(cut, 4)
    return big.resize((width, round(big.height * width / big.width)), Image.LANCZOS)


def figure(cell, upscaler, tall):
    cell = cell.crop(cell.getchannel('A').point(lambda value: 255 if value > 24 else 0).getbbox())
    if cell.height < tall / 2:
        cell = upscaler(cell, 4)
    return cell.convert('RGBa').resize((round(cell.width * tall / cell.height), tall), Image.LANCZOS).convert('RGBA')


def outlined(image, color, thick):
    """Contorno de tinta y sombra propia, como el resto de dibujos del juego."""
    page = Image.new('RGBA', (image.width + 4 * thick, image.height + 4 * thick))
    page.paste(image, (2 * thick, 2 * thick))
    edge = page.getchannel('A').filter(ImageFilter.MaxFilter(2 * thick + 1)).filter(ImageFilter.GaussianBlur(1.2))
    back = Image.new('RGBA', page.size, color)
    back.putalpha(edge)
    back.alpha_composite(page)
    return back


def put(page, image, middle, bottom):
    page.alpha_composite(image, (round(middle - image.width / 2), round(bottom - image.height)))


def shade(page, middle, bottom, wide, deep, strength=120):
    shadow = Image.new('L', page.size)
    ImageDraw.Draw(shadow).ellipse((middle - wide, bottom - deep, middle + wide, bottom + deep), fill=strength)
    dark = Image.new('RGBA', page.size, (40, 18, 4, 255))
    dark.putalpha(ImageChops.multiply(shadow.filter(ImageFilter.GaussianBlur(14)), page.getchannel('A')))
    page.alpha_composite(dark)


def plinth(page, middle, bottom, wide=215, tall=46):
    draw = ImageDraw.Draw(page)
    deep, ink = wide / 2.4, (74, 36, 8)
    draw.ellipse((middle - wide, bottom + tall - deep, middle + wide, bottom + tall + deep), fill=(196, 122, 24), outline=ink, width=6)
    draw.rectangle((middle - wide + 3, bottom, middle + wide - 3, bottom + tall), fill=(196, 122, 24))
    for side in (-wide + 3, wide - 3):
        draw.line((middle + side, bottom, middle + side, bottom + tall), fill=ink, width=6)
    draw.ellipse((middle - wide, bottom - deep, middle + wide, bottom + deep), fill=(255, 205, 78), outline=ink, width=6)


def banner(emblem, cloth, trim, wide=150, tall=330):
    """Estandarte colgado, con punta doble y el emblema del personaje."""
    big = Image.new('RGBA', (wide * 2, tall * 2))
    draw = ImageDraw.Draw(big)
    w, t = wide * 2, tall * 2
    shape = [(6, 6), (w - 6, 6), (w - 6, t - 8), (w / 2, t - 90), (6, t - 8)]
    draw.polygon(shape, fill=cloth)
    draw.polygon([(w * 0.62, 6), (w - 6, 6), (w - 6, t - 8), (w * 0.62, t - 70)], fill=tuple(round(value * 0.86) for value in cloth))
    draw.line([*shape, shape[0]], fill=trim, width=20, joint='curve')
    emblem(draw, w / 2, t * 0.4, w * 0.27, trim)
    draw.line([*shape, shape[0]], fill=(58, 28, 10), width=5, joint='curve')
    return big.resize((wide, tall), Image.LANCZOS)


def paw(draw, x, y, size, color):
    draw.ellipse((x - size * 0.72, y - size * 0.1, x + size * 0.72, y + size), fill=color)
    for dx, dy, r in ((-0.95, -0.35, 0.3), (-0.36, -0.85, 0.34), (0.36, -0.85, 0.34), (0.95, -0.35, 0.3)):
        draw.ellipse((x + (dx - r) * size, y + (dy - r * 1.25) * size, x + (dx + r) * size, y + (dy + r * 1.25) * size), fill=color)


def sun(draw, x, y, size, color):
    turns = np.arange(32) * np.pi / 16
    draw.polygon([(x + np.cos(turn) * size * (1.25 if step % 2 == 0 else 0.72), y + np.sin(turn) * size * (1.25 if step % 2 == 0 else 0.72)) for step, turn in enumerate(turns)], fill=color)
    draw.ellipse((x - size * 0.5, y - size * 0.5, x + size * 0.5, y + size * 0.5), fill=color, outline=(140, 60, 20), width=5)


def hang(page, cloth, x, y, slope):
    """Lo cuelga siguiendo la pared: las líneas del mapa suben una casilla de alto por cada dos de ancho."""
    drop = cloth.width * abs(slope)
    leaning = cloth.transform((cloth.width, round(cloth.height + drop)), Image.AFFINE, (1, 0, 0, -slope, 1, 0 if slope > 0 else -drop), Image.BICUBIC)
    page.alpha_composite(leaning, (x, y))


def cuyo(pieces, upscaler):
    """Escalinata de bronce y cuero con pebeteros, la cabeza de Cuyo y Cuyo sentado de guardia."""
    steps = pieces['golemstatue']
    bowls = Image.new('L', steps.size)
    draw = ImageDraw.Draw(bowls)
    draw.polygon([(200, 60), (500, 60), (500, 240), (424, 312), (398, 338), (398, 414), (360, 434), (280, 398), (280, 300), (200, 240)], fill=255)
    draw.polygon([(1236, 80), (1520, 80), (1520, 260), (1440, 300), (1440, 402), (1360, 438), (1283, 400), (1283, 322), (1236, 260)], fill=255)
    kept = Image.composite(steps, Image.new('RGBA', steps.size), bowls)
    # Fuera el gólem: se repinta la plataforma que tapaba.
    hole = Image.new('L', steps.size)
    ImageDraw.Draw(hole).rectangle((640, 0, 1076, 470), fill=255)
    top = Image.new('RGBA', steps.size)
    draw = ImageDraw.Draw(top)
    draw.polygon([(862, 110), (1326, 342), (862, 575), (398, 342)], fill=(255, 215, 58), outline=(150, 92, 8), width=5)
    draw.polygon([(862, 166), (1214, 342), (862, 518), (510, 342)], fill=(255, 172, 10), outline=(226, 140, 8), width=5)
    steps = Image.composite(top, steps, hole)
    steps.alpha_composite(kept)
    bronze = [(0, (28, 12, 4)), (0.3, (86, 44, 18)), (0.52, (140, 80, 36)), (0.66, (186, 116, 52)), (0.8, (226, 168, 88)), (1, (255, 232, 170))]
    solid = steps.getchannel('A').point(lambda value: 255 if value > 200 else 0)
    steps = ramp(steps, bronze, ImageChops.multiply(solid, Image.eval(bowls, lambda value: 255 - value)))  # Los pebeteros siguen dorados.
    page = Image.new('RGBA', (WIDE, TALL))
    page.alpha_composite(steps, (0, TALL - steps.height))
    base = TALL - steps.height
    cloth = banner(paw, (150, 32, 24), (246, 190, 62))
    hang(page, cloth, 400, base + 372, 0.5)
    hang(page, cloth, WIDE - 404 - cloth.width, base + 372, -0.5)
    shade(page, 862, base + 350, 300, 110)
    sheet = Image.open(ART / 'cuyo_poses.webp').convert('RGBA')
    put(page, outlined(figure(sheet.crop((205, 0, 412, 266)), upscaler, 900), (44, 22, 10, 255), 4), 880, base + 430)
    plinth(page, 868, base + 868)
    carved = head('cuyo', CUYO_HEAD, upscaler, 540)
    gold = [(0, (40, 16, 2)), (0.14, (98, 50, 8)), (0.34, (186, 112, 18)), (0.55, (240, 172, 40)), (0.75, (255, 217, 92)), (1, (255, 250, 208))]
    carved = outlined(ramp(carved, gold), (58, 28, 6, 255), 6)
    shade(page, 868, base + 868, 200, 60, 150)
    put(page, carved, 868, base + 898)
    fires = [(354, base + 190, 1.5), (1380, base + 205, 1.5)]
    return page, fires


def john(pieces, upscaler):
    """Altar de mármol y plata con arco, leones y gemas rojas, la cabeza coronada de John y John con su espada en alto."""
    altar = pieces['altarheroes']
    x = lambda *points: [tuple(point) for point in points]  # noqa: E731
    draw = ImageDraw.Draw(altar)
    # Fuera la valquiria: se despeja lo que había detrás y se rehace la pata del arco.
    hole = Image.new('L', altar.size)
    ImageDraw.Draw(hole).polygon(x((440, 170), (600, 170), (612, 250), (690, 262), (776, 230), (776, 596), (640, 700), (500, 640), (440, 580)), fill=255)
    altar.putalpha(ImageChops.subtract(altar.getchannel('A'), hole))
    line, pale, mid, deep = (176, 92, 40, 255), (255, 218, 92, 255), (252, 190, 90, 255), (232, 150, 70, 255)
    draw.polygon(x((612, 246), (686, 238), (686, 600), (612, 600)), fill=mid)
    draw.polygon(x((686, 238), (768, 200), (768, 600), (686, 600)), fill=pale)
    for top in range(262, 560, 84):
        draw.polygon(x((624, top + 66), (674, top + 66), (649, top + 8)), outline=pale, width=7)
    for places in (x((612, 200), (612, 600)), x((686, 200), (686, 600)), x((768, 190), (768, 600))):
        draw.line(places, fill=line, width=5)
    draw.ellipse((306, 566, 934, 894), fill=pale, outline=line, width=5)
    draw.ellipse((368, 606, 868, 850), outline=mid, width=14)
    for turn in np.arange(0, 2 * np.pi, np.pi / 9):
        point = lambda angle, size: (618 + np.cos(angle) * 236 * size, 728 + np.sin(angle) * 114 * size)  # noqa: E731
        draw.polygon([point(turn - 0.15, 0.97), point(turn + 0.15, 0.97), point(turn, 0.62)], fill=mid)
    # Delante del león central irá la cabeza: lo que asomaría se tapa con el otro lado del disco, que es simétrico.
    clean = altar.copy()
    clean.paste(altar.crop((374, 800, 522, 1204)).transpose(Image.Transpose.FLIP_LEFT_RIGHT), (722, 800))
    near = Image.new('L', altar.size)
    ImageDraw.Draw(near).rectangle((700, 826, 842, 1204), fill=255)
    altar = Image.composite(clean, altar, near.filter(ImageFilter.GaussianBlur(9)))
    pixels = np.asarray(altar).astype(int)
    green = Image.fromarray(np.where((pixels[..., 1] > pixels[..., 0] + 18) & (pixels[..., 3] > 60), 255, 0).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))
    orange = Image.fromarray(((pixels[..., 0] - pixels[..., 1] - 44) * 7).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1))
    ImageDraw.Draw(orange).polygon(x((0, 560), (262, 560), (262, 740), (222, 880), (222, 940), (0, 940)), fill=235)  # El león, de oro macizo.
    ruby = ramp(altar, [(0, (50, 0, 4)), (0.35, (170, 14, 24)), (0.6, (236, 46, 46)), (0.85, (255, 190, 180)), (1, (255, 255, 255))])
    marble = ramp(altar, [(0, (40, 36, 46)), (0.4, (112, 112, 128)), (0.62, (150, 154, 174)), (0.84, (206, 210, 224)), (1, (250, 251, 255))])
    gold = ramp(altar, [(0, (70, 28, 4)), (0.35, (164, 84, 14)), (0.6, (232, 156, 34)), (0.8, (255, 208, 84)), (1, (255, 246, 190))])
    shown = altar.getchannel('A')
    altar = Image.composite(ruby, Image.composite(gold, marble, orange), green)
    altar.putalpha(shown)
    carpet = ImageDraw.Draw(altar)
    carpet.ellipse((368, 606, 868, 850), fill=(158, 24, 26), outline=(246, 190, 62), width=16)
    carpet.ellipse((392, 618, 844, 838), outline=(108, 12, 16), width=5)
    grow = WIDE / 1296
    altar = altar.convert('RGBa').resize((WIDE, round(altar.height * grow)), Image.LANCZOS).convert('RGBA')
    page = Image.new('RGBA', (WIDE, TALL))
    base = TALL - altar.height
    page.alpha_composite(altar, (0, base))
    shade(page, 620 * grow, base + 725 * grow, 260, 90)
    sheet = Image.open(ART / 'john_poses.webp').convert('RGBA')
    put(page, outlined(figure(sheet.crop((2 * 760, 2 * 900, 3 * 760, 2700)), upscaler, 1180), (44, 22, 10, 255), 4), 810, base + 760 * grow)
    carved = head('john', JOHN_HEAD, upscaler, 470)
    plinth(page, 915, base + 1094 * grow)
    metal = [(0, (40, 16, 2)), (0.16, (98, 50, 8)), (0.38, (186, 112, 18)), (0.6, (240, 172, 40)), (0.8, (255, 217, 92)), (1, (255, 250, 208))]
    carved = outlined(ramp(carved, metal), (58, 28, 6, 255), 6)
    shade(page, 915, base + 1094 * grow, 200, 60, 150)
    put(page, carved, 915, base + 1116 * grow)
    return page, []


def flames(folder):
    found = []
    for number in range(1, 7):
        image = Image.open(next(folder.rglob(f'DefineSprite_3/{number}.png'))).convert('RGBA')
        if not any(ImageChops.difference(image, other).getbbox() for other in found[-1:]) and found:
            continue
        found.append(image)
    return found


def save(name, page, fires, frames):
    drawn = []
    for frame in frames if fires else [None]:
        full = page.copy()
        for index, (x, y, grow) in enumerate(fires):
            fire = frames[(frames.index(frame) + index) % len(frames)]
            put(full, fire.resize((round(fire.width * grow), round(fire.height * grow)), Image.LANCZOS), x, y)
        drawn.append(full)
    box = page.getchannel('A').point(lambda value: 255 if value > 4 else 0).getbbox()
    for full in drawn:
        other = full.getchannel('A').point(lambda value: 255 if value > 4 else 0).getbbox()
        box = (0, min(box[1], other[1]), WIDE, TALL)
    share = 4 // SCALE
    small = [full.crop(box).convert('RGBa').resize((WIDE // share, (TALL - box[1]) // share), Image.LANCZOS).convert('RGBA') for full in drawn]
    everything = small + [image.transpose(Image.Transpose.FLIP_LEFT_RIGHT) for image in small]
    cuts = [image.getchannel('A').point(lambda value: 255 if value > 2 else 0).getbbox() for image in everything]
    parts = [image.crop(cut) for image, cut in zip(everything, cuts)]
    spots, width, height = pack(parts)
    places = [spots[index] for index in range(len(parts))]
    atlas = Image.new('RGBA', (width, height))
    for place, part in zip(places, parts):
        atlas.paste(part, place)
    tall = small[0].height / SCALE
    half = len(small)
    meta = {'fps': 24, 'scale': SCALE, 'frames': [[*place, *part.size, cut[0] / SCALE, cut[1] / SCALE] for place, part, cut in zip(places, parts, cuts)],
            'states': [{'f': list(range(first, first + half)), 'b': [WIDE / 4, tall], **({'s': 4} if half > 1 else {})} for first in (0, half)]}
    atlas.save(OUTPUT / f'{name}.webp', quality=88, alpha_quality=92, method=6)
    (OUTPUT / f'{name}.json').write_text(json.dumps(meta, separators=(',', ':')))
    fit(small[0].crop(cuts[0])).save(THUMBS / f'{name}.jpg', quality=90, optimize=True, progressive=True)
    print(name, atlas.size, half, 'llamas', (OUTPUT / f'{name}.webp').stat().st_size // 1000, 'kB')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--ffdec', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    options = parser.parse_args()
    upscaler = Upscaler(options.model, 4)
    with tempfile.TemporaryDirectory() as work:
        pieces = {}
        for name, kind in (('golemstatue', 'image'), ('altarheroes', 'image'), ('perrodorado', 'sprite')):
            subprocess.run(['java', '-jar', str(options.ffdec), '-zoom', '4', '-export', kind, f'{work}/{name}', str(SWFS / f'{name}.swf')], check=True, capture_output=True)
            if kind == 'image':
                pieces[name] = upscaler(Image.open(next(Path(work, name).rglob('1.png'))).convert('RGBA'), 4)
        fire = flames(Path(work, 'perrodorado'))
        save('templo_cuyo', *cuyo(pieces, upscaler), fire)
        save('templo_john', *john(pieces, upscaler), fire)


if __name__ == '__main__':
    main()
