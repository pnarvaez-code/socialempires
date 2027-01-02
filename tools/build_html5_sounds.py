#!/usr/bin/env python3
"""Banco de sonidos de ataque (assets/html5/sfx): los originales de Social Empires y los que faltaban, sintetizados aquí.

  python tools/build_html5_sounds.py      # Necesita ffmpeg con MP3 y numpy.

Los originales salen de assets/swf/120608_dynamic.swf y del minijuego assets/swf/minigames/SagaOTDC.swf.
Los sintetizados son propios: ruido filtrado, modos de metal y voces con formantes, siempre con la misma semilla.
"""
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from analyze_swf import _decompress_swf
from build_html5_sprites import ROOT, read_rect, tags

OUT = ROOT / 'assets/html5/sfx'
RATE = 44100
LONGEST = 1.8   # Segundos.
LOUDNESS = 0.32  # Potencia del tramo más fuerte de cada sonido.
ORIGINAL = {
    '120608_dynamic.swf': {
        'Sword2Sound': 'sword', 'Sword5Sound': 'sword2', 'Archer3Sound': 'bow', 'CanonSound': 'cannon', 'BallestaSound': 'ballista',
        'FireballSound': 'fireball', 'RockdrillerSound': 'rockdriller', 'Aguila1Sound': 'eagle', 'CurarSound': 'heal', 'BallSound': 'plof',
        'DieManSound': 'die-man', 'DieWomanSound': 'die-woman', 'CatapMuerteSound': 'die-machine', 'MuerteTrol2Sound': 'die-troll',
        'ThreeHeaded_GroarSmall': 'groar', 'ThreeHeaded_GroarBig': 'groar-big', 'ThreeHeaded_Whirlwind': 'whirlwind',
        'ThreeHeaded_EnergyBalls': 'energy-balls', 'ThreeHeaded_Poison': 'poison', 'ThreeHeaded_Beam': 'beam',
    },
    'minigames/SagaOTDC.swf': {
        'thunder_sound': 'thunder', 'bolt_sound': 'bolt', 'shaman_boss_fire': 'fire-cast', 'shaman_cast_1': 'cast',
        'shaman_cast_4': 'cast2', 'skeleton_hit': 'bones', 'enemy_swing': 'swing', 'boss_swing': 'swing-big', 'double_sword': 'double',
        'double_sword2': 'double2', 'attack2_swing': 'swing2', 'arrow_sound': 'arrow', 'stun_sound': 'stun', 'flash_sound': 'flash', 'healing': 'heal2',
    },
}

random = np.random.default_rng(2011)


def span(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def noise(t):
    return random.standard_normal(len(t))


def band(x, low, high, soft=0.35):
    """Filtro por espectro con bordes suaves, en octavas."""
    spectrum = np.fft.rfft(x)
    octave = np.log2(np.maximum(np.fft.rfftfreq(len(x), 1 / RATE), 1))
    gain = 1 / (1 + np.exp(-(octave - np.log2(low)) / soft * 4)) / (1 + np.exp((octave - np.log2(high)) / soft * 4))
    return np.fft.irfft(spectrum * gain, len(x))


def sweep(t, start, end, curve=1.0):
    """Fase de un tono que va de una frecuencia a otra."""
    return 2 * np.pi * np.cumsum(start * (end / start) ** ((t / t[-1]) ** curve)) / RATE


def hit(t, attack, decay):
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-np.maximum(0, t - attack) / decay)


def bell(t, peak, width):
    return np.exp(-((t - peak) / width) ** 2)


def whoosh(seconds, low, high, peak=0.45, width=0.2):
    """Aire que pasa: ruido cuya banda sube y baja."""
    t = span(seconds)
    bands = np.geomspace(low, high, 6)
    out = sum(band(noise(t), f * 0.8, f * 1.3) * bell(t, seconds * (peak + (index - 3) * 0.03), seconds * width) * f ** -0.1 for index, f in enumerate(bands))
    return out


def metal(seconds, base, modes, decay=0.18, bright=0.6):
    t = span(seconds)
    return sum(np.sin(2 * np.pi * base * m * t + index) * np.exp(-t / (decay / (1 + index * 0.35))) * bright ** index for index, m in enumerate(modes)) * np.minimum(1, t / 0.001)


def thump(seconds, start, end, decay):
    t = span(seconds)
    return np.sin(sweep(t, start, end, 0.4)) * hit(t, 0.003, decay)


def debris(seconds, amount, low, high, after=0.05):
    """Trozos que caen: golpes cortos repartidos."""
    t = span(seconds)
    out = np.zeros(len(t))
    for _ in range(amount):
        at = after + random.random() ** 1.6 * (seconds - after - 0.06)
        piece = span(0.05)
        start = int(at * RATE)
        out[start:start + len(piece)] += np.sin(2 * np.pi * random.uniform(low, high) * piece) * hit(piece, 0.001, 0.008) * random.uniform(0.3, 1) * np.exp(-at * 2)
    return out


def voice(seconds, pitch, end, formants, rough=0.5, breath=0.4, peak=0.3):
    """Voz de animal: pulsos con temblor que pasan por la garganta (formantes) y algo de aire."""
    t = span(seconds)
    shake = np.cumsum(noise(t))
    shake = band(shake, 12, 60)
    shake /= np.abs(shake).max()
    phase = sweep(t, pitch, end, 1.2) * 1 + shake * 2.2 * rough
    source = ((phase / (2 * np.pi)) % 1) * 2 - 1
    source = source * (1 + rough * 0.8 * np.sin(phase / 2)) + noise(t) * breath
    throat = sum(band(source, f * 0.78, f * 1.28, 0.25) * gain for f, gain in formants)
    throat = np.tanh(throat / (np.abs(throat).std() * 2.2)) * (1 + 0.35 * shake)
    rise = seconds * peak
    return throat * np.minimum(1, t / rise) ** 0.7 * np.minimum(1, (seconds - t) / (seconds * 0.45)) ** 1.3


def crackle(seconds, rate, low=900, high=7000):
    t = span(seconds)
    sparks = (random.random(len(t)) < rate / RATE) * random.uniform(0.3, 1, len(t))
    tail = np.exp(-span(0.012) / 0.0025) * random.standard_normal(int(0.012 * RATE))
    return band(np.convolve(sparks, tail)[:len(t)], low, high)


def mix(*layers):
    """Suma capas (señal, volumen, retraso), cada una a su pico."""
    length = max(len(x) + int(delay * RATE) for x, _, delay in layers)
    out = np.zeros(length)
    for x, gain, delay in layers:
        start = int(delay * RATE)
        out[start:start + len(x)] += x / (np.abs(x).max() + 1e-9) * gain
    return out


def zap(seconds, base, harsh):
    t = span(seconds)
    wobble = band(np.cumsum(noise(t)), 30, 400)
    buzz = np.sign(np.sin(2 * np.pi * base * t + wobble / np.abs(wobble).max() * 9)) * 0.6 + noise(t) * harsh
    gate = 0.35 + 0.65 * (band(noise(t), 8, 45) > 0)
    return band(buzz * gate, 300, 8000) * hit(t, 0.002, seconds * 0.35)


def blades():
    t = span
    return {
        'swing-light': whoosh(0.24, 900, 5200),
        'swing-heavy': whoosh(0.42, 260, 2200),
        'clang': mix((metal(0.5, 1240, [1, 1.51, 2.13, 2.76, 3.9, 5.3], 0.16), 0.8, 0.07), (whoosh(0.18, 1200, 6000), 0.5, 0), (band(noise(t(0.04)), 2500, 9000) * hit(t(0.04), 0.001, 0.01), 0.6, 0.07)),
        'greatsword': mix((metal(0.7, 560, [1, 1.47, 2.09, 2.93, 4.1, 5.6], 0.24), 0.75, 0.13), (whoosh(0.3, 300, 2600), 0.7, 0), (thump(0.25, 190, 70, 0.07), 0.7, 0.13)),
        'axe': mix((whoosh(0.22, 350, 2400), 0.6, 0), (thump(0.25, 210, 65, 0.06), 0.9, 0.1), (metal(0.3, 830, [1, 1.38, 2.4, 3.3], 0.07), 0.4, 0.1), (band(noise(t(0.09)), 500, 3500) * hit(t(0.09), 0.001, 0.02), 0.7, 0.1)),
        'mace': mix((whoosh(0.24, 220, 1500), 0.5, 0), (thump(0.4, 150, 42, 0.1), 1, 0.13), (band(noise(t(0.14)), 200, 1800) * hit(t(0.14), 0.001, 0.03), 0.7, 0.13), (metal(0.25, 420, [1, 1.7, 2.6], 0.05), 0.35, 0.13)),
        'spear': mix((whoosh(0.16, 1500, 7000, 0.6), 0.8, 0), (band(noise(t(0.05)), 900, 5000) * hit(t(0.05), 0.001, 0.012), 0.8, 0.1), (metal(0.16, 2100, [1, 1.6, 2.7], 0.035), 0.3, 0.1)),
        'claw': mix(*[(whoosh(0.1, 1600, 7500, 0.5, 0.25), 0.8 - index * 0.1, index * 0.045) for index in range(3)], (band(noise(t(0.12)), 700, 3000) * hit(t(0.12), 0.002, 0.03), 0.5, 0.1)),
        'bite': mix((band(noise(t(0.03)), 800, 6000) * hit(t(0.03), 0.0005, 0.005), 1, 0.06), (thump(0.1, 320, 110, 0.02), 0.8, 0.06), (band(noise(t(0.14)), 300, 1500) * hit(t(0.14), 0.01, 0.04), 0.5, 0.07), (whoosh(0.1, 500, 2000), 0.3, 0)),
        'punch': mix((thump(0.2, 230, 60, 0.045), 1, 0.05), (band(noise(t(0.07)), 300, 2500) * hit(t(0.07), 0.001, 0.015), 0.7, 0.05), (whoosh(0.12, 400, 2500), 0.35, 0)),
        'stomp': mix((thump(0.7, 110, 30, 0.2), 1, 0), (band(noise(t(0.4)), 80, 700) * hit(t(0.4), 0.003, 0.1), 0.8, 0), (debris(0.7, 26, 250, 1500), 0.5, 0.02)),
        'staff': mix((whoosh(0.18, 700, 3200), 0.5, 0), (thump(0.14, 520, 340, 0.03), 0.9, 0.08), (metal(0.12, 690, [1, 2.7], 0.025), 0.4, 0.08)),
        'kick': mix((thump(0.22, 260, 85, 0.05), 1, 0), (band(noise(t(0.05)), 900, 4500) * hit(t(0.05), 0.0005, 0.009), 0.8, 0), (whoosh(0.4, 500, 2600, 0.35), 0.45, 0.03)),
    }


def shots():
    t = span
    string = lambda base, seconds: np.sin(sweep(t(seconds), base * 1.15, base)) * hit(t(seconds), 0.001, seconds * 0.22) + 0.5 * np.sin(sweep(t(seconds), base * 2.3, base * 2)) * hit(t(seconds), 0.001, seconds * 0.12)
    return {
        'bow-deep': mix((string(118, 0.3), 1, 0), (whoosh(0.3, 900, 4200, 0.35), 0.6, 0.02), (band(noise(t(0.03)), 700, 3000) * hit(t(0.03), 0.001, 0.006), 0.6, 0)),
        'bow-high': mix((string(262, 0.22), 1, 0), (whoosh(0.24, 1800, 7500, 0.35), 0.7, 0.015)),
        'crossbow': mix((band(noise(t(0.03)), 1200, 6000) * hit(t(0.03), 0.0005, 0.005), 1, 0), (string(180, 0.16), 0.8, 0.008), (metal(0.1, 1500, [1, 2.3], 0.02), 0.35, 0), (whoosh(0.2, 1500, 6500, 0.3), 0.5, 0.02)),
        'gun': mix((band(noise(t(0.35)), 200, 7000) * hit(t(0.35), 0.0005, 0.035), 1, 0), (thump(0.25, 180, 50, 0.05), 0.9, 0), (band(noise(t(0.5)), 150, 1200) * hit(t(0.5), 0.01, 0.14), 0.3, 0.02)),
        'mortar': mix((thump(0.6, 130, 32, 0.17), 1, 0), (band(noise(t(0.5)), 90, 1600) * hit(t(0.5), 0.002, 0.1), 0.8, 0), (whoosh(0.5, 300, 1300, 0.5), 0.35, 0.08)),
        'catapult': mix((band(noise(t(0.08)), 300, 1800) * hit(t(0.08), 0.001, 0.02), 0.9, 0.06), (string(74, 0.35), 0.9, 0.06), (np.sin(sweep(t(0.1), 420, 760)) * bell(t(0.1), 0.05, 0.03), 0.25, 0), (whoosh(0.45, 250, 1500, 0.4), 0.7, 0.1)),
        'boulder': mix((whoosh(0.5, 180, 900, 0.4), 0.7, 0), (thump(0.5, 120, 38, 0.13), 1, 0.2), (debris(0.6, 30, 300, 2200), 0.7, 0.2)),
        'throw': mix((whoosh(0.14, 600, 3000), 0.8, 0), (whoosh(0.14, 700, 3400), 0.7, 0.1), (whoosh(0.14, 800, 3800), 0.5, 0.2)),
        'web': mix((band(noise(t(0.3)), 1500, 6500) * hit(t(0.3), 0.02, 0.07), 0.7, 0), (np.sin(sweep(t(0.25), 900, 260)) * hit(t(0.25), 0.01, 0.07), 0.6, 0)),
        'spit': mix((band(noise(t(0.09)), 900, 5000) * hit(t(0.09), 0.004, 0.02), 0.8, 0), (np.sin(sweep(t(0.2), 620, 190)) * hit(t(0.2), 0.005, 0.05), 0.8, 0.02), (crackle(0.35, 130, 700, 4500), 0.5, 0.08)),
    }


def powers():
    t = span
    flame = lambda seconds, low, high: band(noise(t(seconds)), low, high) * (1 + 0.5 * band(noise(t(seconds)), 6, 30) * 6)
    chime = lambda notes, decay: mix(*[(metal(decay * 4, note, [1, 2.76, 5.4], decay, 0.4), 1 - index * 0.12, index * 0.045) for index, note in enumerate(notes)])
    return {
        'fire-breath': mix((flame(0.95, 90, 1500) * bell(t(0.95), 0.35, 0.3), 1, 0), (crackle(0.95, 160) * bell(t(0.95), 0.4, 0.3), 0.45, 0)),
        'fire-burst': mix((flame(0.5, 120, 2600) * hit(t(0.5), 0.02, 0.12), 1, 0), (thump(0.35, 160, 45, 0.09), 0.8, 0), (crackle(0.5, 120), 0.35, 0.05)),
        'lava': mix((flame(0.8, 60, 700) * hit(t(0.8), 0.04, 0.25), 1, 0), *[(np.sin(sweep(t(0.1), f, f * 1.9)) * bell(t(0.1), 0.05, 0.025), 0.5, 0.08 + index * 0.13) for index, f in enumerate([95, 130, 82, 150])]),
        'ice-shatter': mix((chime([2350, 3120, 2780, 4150, 3650], 0.05), 0.8, 0), (debris(0.5, 34, 2200, 7000, 0.01), 0.7, 0), (band(noise(t(0.08)), 2500, 10000) * hit(t(0.08), 0.001, 0.015), 0.8, 0)),
        'frost-breath': mix((band(noise(t(0.9)), 2600, 9500) * bell(t(0.9), 0.35, 0.28), 0.8, 0), (chime([1870, 2490, 3320], 0.09), 0.3, 0.2)),
        'water-jet': mix((band(noise(t(0.7)), 500, 5500) * bell(t(0.7), 0.25, 0.22) * (1 + 0.4 * np.sin(2 * np.pi * 23 * t(0.7))), 0.9, 0), *[(np.sin(sweep(t(0.06), f, f * 2.1)) * bell(t(0.06), 0.03, 0.014), 0.35, 0.06 + index * 0.07) for index, f in enumerate([420, 610, 380, 720, 510, 880])]),
        'splash': mix((band(noise(t(0.45)), 350, 6000) * hit(t(0.45), 0.008, 0.1), 1, 0.05), (np.sin(sweep(t(0.12), 260, 900)) * bell(t(0.12), 0.06, 0.03), 0.7, 0), (np.sin(sweep(t(0.08), 500, 1300)) * bell(t(0.08), 0.04, 0.02), 0.4, 0.18)),
        'zap': zap(0.4, 110, 0.5),
        'arc': mix((zap(0.8, 74, 0.35), 1, 0), (crackle(0.8, 220, 1800, 9000), 0.5, 0)),
        'laser': mix((np.sign(np.sin(sweep(t(0.32), 2300, 260, 0.6))) * hit(t(0.32), 0.002, 0.1), 0.6, 0), (np.sin(sweep(t(0.32), 3400, 420, 0.6)) * hit(t(0.32), 0.002, 0.08), 0.8, 0)),
        'pulse': mix((np.sin(sweep(t(0.5), 190, 640, 0.5) + 2.6 * np.sin(2 * np.pi * 87 * t(0.5))) * hit(t(0.5), 0.03, 0.13), 1, 0), (whoosh(0.4, 600, 3200), 0.4, 0)),
        'plasma': mix((np.sin(sweep(t(0.75), 330, 120) + 4 * np.sin(2 * np.pi * 41 * t(0.75))) * bell(t(0.75), 0.25, 0.2), 1, 0), (band(noise(t(0.75)), 1200, 5200) * bell(t(0.75), 0.3, 0.2), 0.35, 0)),
        'acid': mix((crackle(0.8, 420, 1500, 8000) * hit(t(0.8), 0.03, 0.3), 0.8, 0.05), (band(noise(t(0.7)), 2200, 8000) * hit(t(0.7), 0.05, 0.2), 0.4, 0), (np.sin(sweep(t(0.16), 300, 680)) * bell(t(0.16), 0.08, 0.04), 0.6, 0)),
        'gust': mix((whoosh(0.8, 300, 2600, 0.45, 0.24), 1, 0), (np.sin(sweep(t(0.8), 520, 840) + 3 * np.sin(2 * np.pi * 5 * t(0.8))) * bell(t(0.8), 0.38, 0.17), 0.14, 0)),
        'leaves': mix((crackle(0.65, 900, 2200, 9000) * bell(t(0.65), 0.25, 0.18), 1, 0), (whoosh(0.5, 600, 3000), 0.5, 0)),
        'roots': mix(*[(band(noise(t(0.05)), 250, 2200) * hit(t(0.05), 0.001, 0.01), 0.9 - index * 0.1, index * 0.055) for index in range(6)], (thump(0.4, 105, 48, 0.12), 0.7, 0.05)),
        'holy': mix((chime([784, 1175, 1568, 2349], 0.16), 0.9, 0), (band(noise(t(0.5)), 4000, 11000) * bell(t(0.5), 0.15, 0.12), 0.18, 0)),
        'crystal': chime([1480, 2217, 2960, 1976], 0.12),
        'dark': mix((np.sin(sweep(t(0.8), 92, 44) + 1.8 * np.sin(2 * np.pi * 31 * t(0.8))) * bell(t(0.8), 0.3, 0.22), 1, 0), (voice(0.7, 150, 95, [(420, 1), (900, 0.5)], 0.9, 1.2), 0.45, 0.02)),
        'ghost': mix((np.sin(sweep(t(0.9), 430, 270) + 1.4 * np.sin(2 * np.pi * 6 * t(0.9))) * bell(t(0.9), 0.4, 0.25), 0.7, 0), (band(noise(t(0.9)), 500, 1500) * bell(t(0.9), 0.4, 0.25), 0.55, 0)),
        'rattle': mix(*[(metal(0.07, f, [1, 2.4, 3.9], 0.012), 0.9, index * 0.042) for index, f in enumerate([880, 1240, 760, 1390, 990, 1120, 840])]),
        'steam': mix((band(noise(t(0.7)), 1800, 9000) * hit(t(0.7), 0.03, 0.22), 1, 0), (metal(0.14, 610, [1, 2.2], 0.03), 0.4, 0)),
        'quake': mix((band(noise(t(0.95)), 30, 260) * hit(t(0.95), 0.03, 0.3), 1, 0), (debris(0.95, 44, 200, 1700), 0.5, 0), (thump(0.6, 85, 28, 0.2), 0.8, 0)),
        'nova': mix((thump(0.8, 210, 30, 0.22), 1, 0.1), (chime([988, 1319, 1976], 0.14), 0.35, 0), (whoosh(0.8, 300, 4200, 0.3), 0.6, 0)),
    }


def voices():
    return {
        'roar-small': voice(0.5, 310, 190, [(820, 1), (1750, 0.7), (3000, 0.3)], 0.5, 0.35),
        'roar': voice(0.85, 125, 72, [(480, 1), (1150, 0.7), (2400, 0.3)], 0.75, 0.5),
        'roar-deep': voice(1.15, 68, 38, [(250, 1), (640, 0.8), (1500, 0.35)], 0.9, 0.6),
        'growl': voice(0.6, 88, 74, [(360, 1), (900, 0.4)], 1, 0.5),
        'screech': voice(0.5, 1150, 760, [(2100, 1), (3600, 0.8)], 0.35, 0.35, 0.15),
        'squeak': voice(0.22, 1700, 2300, [(2600, 1), (4200, 0.5)], 0.2, 0.2, 0.2),
        'hiss': band(noise(span(0.6)), 3200, 10000) * bell(span(0.6), 0.2, 0.17),
        'trumpet': voice(0.8, 360, 480, [(700, 1), (1500, 0.9), (2600, 0.5)], 0.3, 0.2, 0.15),
        'howl': voice(0.85, 300, 520, [(620, 1), (1200, 0.35)], 0.12, 0.12),
        'buzz': voice(0.45, 205, 235, [(900, 1), (2400, 0.8)], 0.15, 0.1, 0.1),
        'grunt': voice(0.26, 135, 98, [(560, 1), (1150, 0.55), (2500, 0.2)], 0.35, 0.3, 0.12),
        'shout': voice(0.3, 205, 165, [(720, 1), (1250, 0.7), (2700, 0.3)], 0.2, 0.2, 0.12),
        'shout-high': voice(0.28, 330, 290, [(880, 1), (1650, 0.6), (3000, 0.3)], 0.15, 0.2, 0.12),
        'bellow': voice(0.7, 105, 82, [(330, 1), (760, 0.8), (1900, 0.25)], 0.45, 0.25, 0.2),
    }


def impacts():
    """Lo que suena en quien recibe el golpe, según de qué esté hecho, y las máquinas al moverse."""
    t = span
    dust = lambda seconds, low, high, decay: band(noise(t(seconds)), low, high) * hit(t(seconds), 0.001, decay)
    return {
        'hit-flesh': mix((thump(0.18, 190, 62, 0.04), 1, 0), (dust(0.1, 350, 2600, 0.018), 0.75, 0), (dust(0.14, 1200, 5200, 0.03), 0.22, 0.012)),
        'hit-armor': mix((metal(0.42, 870, [1, 1.43, 2.21, 3.07, 4.4, 5.9], 0.1), 0.75, 0), (dust(0.05, 2500, 11000, 0.008), 0.7, 0), (thump(0.2, 240, 80, 0.045), 0.7, 0)),
        'hit-hide': mix((thump(0.34, 120, 40, 0.09), 1, 0), (dust(0.2, 120, 1300, 0.045), 0.7, 0), (dust(0.12, 900, 4200, 0.02), 0.2, 0.01)),
        'hit-wood': mix((thump(0.16, 420, 190, 0.03), 0.9, 0), (dust(0.07, 700, 5000, 0.012), 0.8, 0), (debris(0.45, 16, 350, 1500, 0.03), 0.65, 0.02)),
        'hit-stone': mix((thump(0.3, 150, 52, 0.07), 0.9, 0), (dust(0.16, 400, 4500, 0.03), 0.9, 0), (debris(0.6, 30, 600, 3400, 0.03), 0.6, 0.02)),
        'gears': mix(*[(metal(0.09, f, [1, 1.9, 3.3], 0.016), 0.8, index * 0.075) for index, f in enumerate([520, 690, 560, 730])], (dust(0.34, 180, 1100, 0.14), 0.45, 0)),
    }


def room(x):
    """Un poco de sala."""
    tail = span(0.16)
    echo = np.convolve(x, band(noise(tail), 300, 5000) * np.exp(-tail / 0.045))
    return np.concatenate([x, np.zeros(len(echo) - len(x))]) / np.abs(x).max() + echo / np.abs(echo).max() * 0.13


def ffmpeg(data, *options):
    return subprocess.run(['ffmpeg', '-v', 'error', '-y', *options], input=data, check=True, capture_output=True).stdout


def encode(name, wave):
    """Iguala el volumen percibido, recorta silencios y colas largas, y guarda el MP3."""
    if isinstance(wave, bytes):
        wave = np.frombuffer(ffmpeg(wave, '-f', 'mp3', '-i', '-', '-f', 's16le', '-ac', '1', '-ar', str(RATE), '-'), '<i2') / 32768
    heard = np.flatnonzero(np.abs(wave) > np.abs(wave).max() * 0.02)
    wave = wave[heard[0]:heard[-1] + 1][:int(LONGEST * RATE)].copy()
    power = np.sqrt(np.convolve(wave ** 2, np.ones(RATE // 20) / (RATE // 20), 'same').max())
    wave = np.tanh(wave * LOUDNESS / power)
    fade = min(len(wave) // 3, int(0.25 * RATE) if heard[-1] >= LONGEST * RATE else RATE // 36)
    wave[-fade:] *= np.linspace(1, 0, fade)
    path = OUT / f'{name}.mp3'
    ffmpeg((wave * 0.9 * 32767).astype('<i2').tobytes(), '-f', 's16le', '-ar', str(RATE), '-ac', '1', '-i', '-', '-b:a', '80k', '-map_metadata', '-1', str(path))
    return path.stat().st_size


def originals():
    for file, names in ORIGINAL.items():
        _, _, data = _decompress_swf((ROOT / 'assets/swf' / file).read_bytes())
        _, offset = read_rect(data, 0)
        sounds, classes = {}, {}
        for kind, body in tags(data, offset + 4, len(data)):
            if kind == 14:
                sounds[struct.unpack_from('<H', body)[0]] = body[9:]
            elif kind == 76:
                count, cursor = struct.unpack_from('<H', body)[0], 2
                for _ in range(count):
                    char, end = struct.unpack_from('<H', body, cursor)[0], body.index(0, cursor + 2)
                    classes[body[cursor + 2:end].decode()] = char
                    cursor = end + 1
        for source, name in names.items():
            yield name, sounds[classes[source]]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = list(originals())
    for bank in (blades, shots, powers, voices, impacts):
        jobs += [(name, room(wave)) for name, wave in bank().items()]
    names = [job[0] for job in jobs]
    assert len(names) == len(set(names))
    with ThreadPoolExecutor(3) as pool:
        sizes = list(pool.map(lambda job: encode(*job), jobs))
    print(len(jobs), 'sonidos,', sum(sizes) // 1024, 'kB')


if __name__ == '__main__':
    main()
