"""El paso de Pedro Narváez: cuerpo y piernas por separado, con rodillas y tobillos que se doblan.

Las poses sueltas no traen un ciclo de caminar. El cuerpo sale de la pose «run» sin sus piernas y
cada pierna se monta con el muslo, la espinilla y el pie de la pose «shield», que se ven de lado.
"""
import math

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

STEPS = 14                     # Dibujos de un ciclo completo: dos pasos, 1,4 s a velocidad original. Así el pie no patina.
REACH, HEIGHT, LIFT = 92, 268, 62  # Medio paso, altura de la cadera sobre el tobillo y cuánto sube el pie.
# Coordenadas dentro de la celda de 1000 x 1060 de cada pose.
HIP, KNEE, ANKLE = (528, 672), (622, 780), (618, 912)
THIGH = [(520, 700), (574, 690), (606, 716), (640, 742), (650, 790), (620, 822), (596, 790), (566, 776), (528, 772)]
SHIN = [(596, 792), (598, 758), (620, 738), (652, 764), (654, 800), (648, 846), (646, 890), (654, 922), (640, 936), (606, 934), (594, 912), (596, 860), (590, 816)]
FOOT = [(592, 906), (612, 900), (648, 912), (712, 944), (716, 972), (590, 972)]
LEGS = [[(418, 748), (484, 748), (498, 730), (520, 737), (497, 775), (520, 826), (460, 1010), (286, 1010), (300, 900), (370, 800)],
        [(598, 744), (626, 727), (640, 712), (700, 742), (730, 752), (730, 870), (590, 990), (486, 990), (486, 830), (522, 820), (578, 795)]]
HIPS = ((572, 702), (512, 706))  # La del fondo y la de delante, sobre el cuerpo.
BELT = (545, 660)


def cut(cell, outline):
    """Recorta una pieza con el borde suavizado."""
    mask = Image.new('L', (cell.width * 2, cell.height * 2))
    ImageDraw.Draw(mask).polygon([(x * 2, y * 2) for x, y in outline], fill=255)
    mask = mask.resize(cell.size, Image.LANCZOS)
    piece = cell.copy()
    piece.putalpha(Image.composite(cell.getchannel('A'), Image.new('L', cell.size), mask))
    return piece


def place(canvas, piece, pivot, target, angle):
    """Gira `angle` grados (positivo, hacia la derecha) alrededor de `pivot` y lo lleva a `target`."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    (px, py), (tx, ty) = pivot, target
    matrix = (c, s, px - c * tx - s * ty, -s, c, py + s * tx - c * ty)
    canvas.alpha_composite(piece.convert('RGBa').transform(canvas.size, Image.AFFINE, matrix, Image.BICUBIC).convert('RGBA'))


def turn(origin, end, start, goal):
    """Grados que hay que girar el hueso origen-fin para que apunte de `start` a `goal`."""
    return math.degrees(math.atan2(goal[1] - start[1], goal[0] - start[0]) - math.atan2(end[1] - origin[1], end[0] - origin[0]))


def stride(phase):
    """Tobillo respecto a la cadera y giro del pie. La mitad del ciclo pisa y la otra va por el aire."""
    if phase < 0.5:
        way = phase / 0.5
        heel = max(0, (way - 0.72) / 0.28)  # Al final del apoyo se levanta el talón.
        toe = max(0, 1 - way / 0.16)        # Y al principio se apoya con él.
        return REACH * (1 - 2 * way) + 8 * heel, HEIGHT - 20 * heel, 24 * heel - 14 * toe
    way = (phase - 0.5) / 0.5
    ease = way * way * (3 - 2 * way)
    return REACH * (2 * ease - 1) + 8 * (1 - way), HEIGHT - 20 * (1 - way) ** 2 - LIFT * math.sin(math.pi * way) ** 1.2, 24 + 20 * math.sin(math.pi * min(1, way * 1.6)) - 38 * ease if way < 0.62 else 24 - 38 * ease


def leg(canvas, parts, hip, phase):
    thigh, shin = math.dist(HIP, KNEE), math.dist(KNEE, ANKLE)
    x, y, foot = stride(phase % 1)
    far = min(math.hypot(x, y), thigh + shin - 1)
    bend = math.acos((thigh ** 2 + far ** 2 - shin ** 2) / (2 * thigh * far))
    aim = math.atan2(y, x) - bend  # La rodilla siempre hacia delante.
    knee = (hip[0] + thigh * math.cos(aim), hip[1] + thigh * math.sin(aim))
    ankle = (hip[0] + x * far / math.hypot(x, y), hip[1] + y * far / math.hypot(x, y))
    place(canvas, parts['foot'], ANKLE, ankle, foot)
    place(canvas, parts['thigh'], HIP, hip, turn(HIP, KNEE, hip, knee))
    place(canvas, parts['shin'], KNEE, knee, turn(KNEE, ANKLE, knee, ankle))


def flutter(body, phase):
    """La capa ondea: cuanto más lejos del cuerpo, más se mueve."""
    result = Image.new('RGBa', body.size)
    source = body.convert('RGBa')
    for x in range(0, body.width, 4):
        away = max(0, 470 - x) / 470
        shift = 20 * away ** 1.5 * math.sin(2 * math.pi * (phase * 2) + away * 3)
        strip = source.crop((x, 0, x + 4, body.height)).transform((4, body.height), Image.AFFINE, (1, 0, 0, 0, 1, -shift), Image.BICUBIC)
        result.paste(strip, (x, 0))
    return result.convert('RGBA')


def frames(cell):
    """Los dibujos del ciclo, en celdas como las de la lámina. `cell(nombre)` da la pose."""
    run, side = cell('run'), cell('shield')
    body = run.copy()
    for outline in LEGS:
        hole = Image.new('L', run.size)
        ImageDraw.Draw(hole).polygon(outline, fill=255)
        body.putalpha(Image.composite(Image.new('L', run.size), body.getchannel('A'), hole.filter(ImageFilter.GaussianBlur(0.7))))
    near = {name: cut(side, outline) for name, outline in (('thigh', THIGH), ('shin', SHIN), ('foot', FOOT))}
    shade = {name: ImageEnhance.Brightness(piece).enhance(0.72) for name, piece in near.items()}
    result = []
    for step in range(STEPS):
        phase = step / STEPS
        canvas = Image.new('RGBA', run.size)
        # El cuerpo baja al apoyar cada pie y sube cuando las piernas se cruzan.
        bob = 7 * math.cos(4 * math.pi * phase)
        hips = [(x, y + bob) for x, y in HIPS]
        leg(canvas, shade, hips[0], phase + 0.5)
        leg(canvas, near, hips[1], phase)
        place(canvas, flutter(body, phase), BELT, (BELT[0], BELT[1] + bob), -9 + 1.3 * math.sin(2 * math.pi * phase))
        result.append(canvas)
    return result
