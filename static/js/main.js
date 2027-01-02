// Arranque del cliente: crea el motor, conecta la barra de herramientas y entra.
import { app, failed, go, veil } from './core/app.js';
import { playMusic, soundState } from './core/audio.js';
import { speak } from './core/i18n.js';
import { calm, device, isDark, onChange, particlesOn, snowing } from './core/settings.js';
import { memory, progress } from './engine/assets.js';
import { Engine, GIANT_SIZE } from './engine/engine.js';
import * as eco from './game/economy.js';
import * as api from './net/api.js';
import { resetPassword, setupAuth, startSession } from './scenes/auth.js';
import { motion, PACES } from './game/combat.js';
import { openBattles } from './scenes/battle.js';
import { home } from './scenes/home.js';
import { travel } from './scenes/visit.js';
import { openAllies } from './ui/allies.js';
import { $, closeSheet, dialogOpen, setupOverlays, sheetOpen, toast } from './ui/dom.js';
import { closeHangers, setupDock } from './ui/dock.js';
import { setupMinimap } from './ui/hud.js';
import { collections } from './ui/legends.js';
import { setupOnline } from './ui/online.js';
import { openSettings } from './ui/settings.js';
import { advance } from './ui/tutorial.js';

setupOverlays();
app.engine = new Engine($('map'));
setupMinimap();
setupDock(neighbor => { if (app.scene === home && !dialogOpen()) travel(neighbor); });
setupAuth();
setupOnline();

const applySettings = () => {
  const { engine } = app;
  const { sky } = engine;
  // Sin ciclo, el mapa acompaña al tema: de noche si los paneles son oscuros.
  Object.assign(sky, { weather: device.weather, cycle: device.dayNight, snow: snowing(), fixedNight: isDark() ? 1 : 0, still: calm.matches });
  engine.lights = device.lights;
  engine.grown = device.people !== 'original';
  engine.giants = GIANT_SIZE[device.dragons] || 1;
  motion.pace = PACES[device.pace] || PACES.fast;
  engine.stride = motion.pace ** 0.7;
  engine.setQuality(device.quality);
  engine.particles.enabled = particlesOn();
};
onChange(applySettings);
applySettings();
app.engine.night = app.engine.sky.update(0);

app.boxTool = on => {
  app.engine.boxTool = on;
  document.querySelector('[data-tool="box"]').setAttribute('aria-pressed', String(on));
};

// Los estantes de la tienda a los que llevan los submenús del regalo.
const shelves = { packs: 'news', storage: 'storage' };
const sheets = { shop: () => app.shop.enter(), battles: openBattles, allies: () => openAllies(travel) };

app.tool = name => {
  const { engine, scene } = app;
  if (dialogOpen() || !scene?.map || document.body.dataset.view !== 'game') return;
  closeHangers();
  if (name !== 'remove') home.removing(false);
  if (name === 'home') { (scene.hall || scene.home).call(scene); return; }
  if (name === 'box') {
    app.boxTool(!engine.boxTool);
    if (engine.boxTool) toast('Arrastra sobre el mapa para elegir tropas.');
    return;
  }
  if (name === 'army') {
    const soldiers = scene.name === 'battle' ? scene.battle.alive : home.soldiers();
    if (soldiers.length) engine.select(soldiers); else toast('No tienes tropas. Entrena soldados en un cuartel.');
    return;
  }
  if (scene !== home) return;
  if (engine.ghost) app.shop.cancel();
  if (name === 'collect') { home.collectAll(); return; }
  if (name === 'remove') { home.removing(!home.erasing); return; }
  if (name === 'collections') { closeSheet(); collections(); return; }
  if (shelves[name]) { engine.select([]); app.shop.open({ category: shelves[name], sub: 0, text: '' }); return; }
  if (sheetOpen() === name) { closeSheet(); return; }
  engine.select([]);
  sheets[name]();
};

for (const button of document.querySelectorAll('[data-tool]')) button.addEventListener('click', () => app.tool(button.dataset.tool));
$('open-settings').addEventListener('click', openSettings);
$('daily').addEventListener('click', () => { closeSheet(); home.daily(); });
$('empire-name').addEventListener('click', () => home.rename());
$('res-cash').parentElement.addEventListener('click', () => home.exchange());

// Al esconder la pestaña se guarda la posición de las tropas; si se vuelve
// después de un rato largo, el mapa se pone al día con el servidor.
let hiddenAt = 0;
document.addEventListener('visibilitychange', () => {
  if (app.scene !== home) return;
  if (document.hidden) { hiddenAt = Date.now(); home.flushMoves(); } else if (Date.now() - hiddenAt > 300000 && !app.engine.ghost && !dialogOpen()) home.reload().catch(() => {});
});

// Botón «atrás» del móvil: cierra lo último que se abrió. Devuelve false si ya no queda nada y la aplicación puede salir.
function back() {
  const { engine, scene } = app;
  if (!$('coach').hidden && $('coach-skip')) { $('coach-skip').click(); return true; }
  if (dialogOpen()) {
    if (!$('dialog').dataset.locked) $($('dialog-back').hidden ? 'dialog-close' : 'dialog-back').click();
    return true;
  }
  if (sheetOpen()) { closeSheet(); return true; }
  if (document.querySelector('[data-hanger][aria-expanded="true"]')) { closeHangers(); return true; }
  if (document.body.dataset.view !== 'game' || !scene?.map) return false;
  if (engine.ghost || engine.selection.size || engine.boxTool || scene.erasing || scene.casting || scene.name === 'visit') {
    engine.emit('key', 'Escape');
    app.boxTool(false);
    return true;
  }
  if (scene.name !== 'battle') return false;
  $('retreat')?.click(); // En batalla pregunta antes de retirarse.
  return true;
}

async function boot() {
  veil('Conectando…', 0.1);
  try {
    await speak(device.language);
    const [session, site] = await Promise.all([api.session(), api.site().catch(() => ({}))]);
    app.site = site;
    startSession(session);
    const token = window.location.hash.match(/^#recuperar=(.+)$/)?.[1];
    if (token) {
      window.history.replaceState(null, '', window.location.pathname);
      await go('auth');
      resetPassword(token);
    } else if (session.authenticated) await go('home', {}, { text: 'Cargando tu imperio…' });
    else await go('auth', { admin: session.admin });
  } catch (error) { failed(error); }
}
$('loading-retry').addEventListener('click', boot);

// Punto de apoyo para las pruebas automáticas de navegador; no concede ventajas:
// cada acción se valida en el servidor.
window.socialEmpires = { app, engine: app.engine, eco, progress, memory, playMusic, soundState, advance, back };
boot();
