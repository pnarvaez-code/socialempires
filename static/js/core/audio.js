// Música original, avisos sintetizados que no descargan nada y el banco de sonidos de ataque (assets/html5/sfx).
import { asset } from '../net/site.js';
import { account, onChange } from './settings.js';

const music = new Audio();
music.loop = true;
music.preload = 'none';
let track = null;
let context = null;
let output = null;

// [notas en Hz, duración, volumen, forma]
const SOUNDS = {
  tap: [[520], 0.05, 0.05, 'sine'],
  open: [[392, 587], 0.09, 0.05, 'sine'],
  collect: [[784, 1175], 0.1, 0.08, 'sine'],
  build: [[196, 294], 0.12, 0.11, 'triangle'],
  level: [[523, 659, 784, 1047], 0.13, 0.1, 'sine'],
  win: [[523, 784, 659, 1047], 0.16, 0.1, 'sine'],
  lose: [[330, 262, 196], 0.2, 0.09, 'sine'],
  error: [[196, 165], 0.09, 0.07, 'triangle'],
};

export function playMusic(name = track) {
  track = name;
  if (!track) return;
  music.volume = account.volume / 100 * 0.5;
  if (!account.music || document.hidden) { music.pause(); return; }
  const url = asset(`/assets/music/${encodeURIComponent(track)}.mp3`);
  if (!music.src.endsWith(url)) music.src = url;
  music.play().catch(() => {}); // Los navegadores esperan al primer toque del jugador.
}
export function stopMusic() { track = null; music.pause(); }

export function sound(name) {
  if (!account.effects || document.hidden || context?.state !== 'running') return;
  // En iPhone y iPad el reloj del audio puede no tener valor mientras cambia la salida de sonido.
  if (!Number.isFinite(context.currentTime)) return;
  const [notes, length, gain, type] = SOUNDS[name];
  notes.forEach((frequency, index) => {
    const at = context.currentTime + index * length * 0.75;
    const oscillator = context.createOscillator();
    const envelope = context.createGain();
    oscillator.type = type;
    oscillator.frequency.value = frequency;
    envelope.gain.setValueAtTime(0.0001, at);
    envelope.gain.exponentialRampToValueAtTime(Math.max(0.0002, gain * account.volume / 100), at + 0.012);
    envelope.gain.exponentialRampToValueAtTime(0.0001, at + length * 1.8);
    oscillator.connect(envelope).connect(output);
    oscillator.start(at);
    oscillator.stop(at + length * 1.9);
  });
}

// Sonidos de ataque. Cada personaje trae su mezcla en effects.json: [[sonido, tono, volumen, retraso], …].
const VOICES = globalThis.matchMedia?.('(pointer: coarse)').matches ? 14 : 22; // Sonidos a la vez; en una gran batalla los demás se callan.
const clips = new Map();
const lately = new Map();
let stage = null;
let playing = 0;
const last = { attack: 0, hit: 0, voice: 0 };
const PAUSE = { attack: 45, hit: 55, voice: 240 }; // Milisegundos entre dos sonidos de la misma clase.

function clip(name) {
  let entry = clips.get(name);
  if (!entry) {
    entry = { buffer: null };
    clips.set(name, entry);
    fetch(asset(`/assets/html5/sfx/${name}.mp3`)).then(answer => (answer.ok ? answer.arrayBuffer() : Promise.reject(new Error(name))))
      // Safari antiguo solo admite la forma con funciones.
      .then(data => new Promise((done, fail) => { context.decodeAudioData(data, done, fail); }))
      .then(buffer => { entry.buffer = buffer; })
      .catch(() => setTimeout(() => clips.delete(name), 8000));
  }
  return entry.buffer;
}

// Eco corto de campo abierto, para que los golpes no suenen pegados al oído. En móviles se ahorra.
function openAir(into) {
  if (globalThis.matchMedia?.('(pointer: coarse)').matches || !context.createConvolver) return;
  const length = Math.round(context.sampleRate * 0.9);
  const echo = context.createBuffer(2, length, context.sampleRate);
  for (let side = 0; side < 2; side += 1) {
    const wave = echo.getChannelData(side);
    let soft = 0;
    for (let index = 0; index < length; index += 1) {
      soft += ((Math.random() * 2 - 1) - soft) * (0.5 - 0.38 * index / length); // Lo agudo se apaga antes.
      wave[index] = soft * (1 - index / length) ** 3.2;
    }
  }
  const space = context.createConvolver();
  const wet = context.createGain();
  space.buffer = echo;
  wet.gain.value = 0.22;
  into.connect(space).connect(wet).connect(context.destination);
}

// `kind` separa ataques, impactos y voces, para que unos no tapen a otros. `who` es el número del personaje; `near`, de 0 a 1, lo cerca que está de lo que se ve; `side`, de -1 a 1, izquierda o derecha.
export function playMix(who, layers, near = 1, side = 0, kind = 'attack') {
  if (!layers || !account.effects || !account.volume || document.hidden || context?.state !== 'running' || !Number.isFinite(context.currentTime)) return false;
  const buffers = layers.map(([name]) => clip(name));
  const time = performance.now();
  if (near < 0.05 || playing >= VOICES || time - last[kind] < PAUSE[kind] || time - (lately.get(kind + who) ?? -1e6) < 160) return false;
  if (!buffers[0]) return false;
  last[kind] = time;
  lately.set(kind + who, time);
  if (!stage) {
    // Un compresor junta muchos golpes sin saturar.
    stage = context.createDynamicsCompressor();
    stage.threshold.value = -20;
    stage.ratio.value = 6;
    stage.connect(context.destination);
    openAir(stage);
  }
  const master = context.createGain();
  master.gain.value = 0.34 * near * (account.volume / 100) * (0.9 + Math.random() * 0.2);
  const pan = context.createStereoPanner?.();
  if (pan) { pan.pan.value = Math.max(-0.7, Math.min(0.7, side)); master.connect(pan).connect(stage); } else master.connect(stage);
  layers.forEach(([, rate, gain, wait], index) => {
    if (!buffers[index]) return;
    const source = context.createBufferSource();
    const level = context.createGain();
    source.buffer = buffers[index];
    source.playbackRate.value = rate * (0.97 + Math.random() * 0.06); // Dos golpes seguidos nunca suenan calcados.
    level.gain.value = gain;
    source.connect(level).connect(master);
    playing += 1;
    source.onended = () => { playing -= 1; level.disconnect(); if (index === 0) setTimeout(() => master.disconnect(), 2500); };
    source.start(context.currentTime + wait);
  });
  return true;
}
export const soundState = () => ({ state: context?.state ?? 'none', clips: [...clips].filter(([, entry]) => entry.buffer).map(([name]) => name), playing });

// El audio solo puede empezar dentro de un gesto; Safari exige crearlo ahí.
function unlock() {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!context && Context) {
    context = new Context();
    output = context.createBiquadFilter();
    output.type = 'lowpass';
    output.frequency.value = 3200;
    output.connect(context.destination);
  }
  if (context?.state === 'suspended') context.resume().catch(() => {});
  if (account.music && track && music.paused) playMusic();
}
for (const type of ['pointerup', 'keydown']) window.addEventListener(type, unlock, { passive: true });
document.addEventListener('visibilitychange', () => { if (document.hidden) music.pause(); else playMusic(); });
onChange(() => playMusic());
