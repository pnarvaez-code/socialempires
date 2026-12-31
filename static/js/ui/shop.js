// Tienda «Construir» del juego original, almacén y colocación de edificios sobre el mapa.
import { app } from '../core/app.js';
import { clock, RESOURCE } from '../core/format.js';
import { asset } from '../net/site.js';
import { affordable, freePopulation, missing, state } from '../game/economy.js';
import { $, closeSheet, h, icon, openSheet, price, thumb, toast } from './dom.js';
import { packCards, packGroups } from './packs.js';

const TABS = [['news', 'Noticias'], ['village', 'Edificios'], ['decorations', 'Decoraciones'], ['defense', 'Defensa'], ['attack', 'Ataque'],
  ['characters', 'Personajes'], ['expand', 'Expandir'], ['storage', 'Almacén'], ['wonders', 'Maravillas']];
const TAB_OF = { 1: 'village', 2: 'defense', 3: 'attack', 4: 'decorations', 5: 'wonders' };
// Las civilizaciones no tienen categoría propia: cada edificio va con los que sirven para lo mismo.
const TOWER = 21;
const WALL = 22;
const CASTLE = 23;
const CIVILIZATION = 121;
const DEFENSES = { 211: TOWER, 221: WALL, 231: CASTLE, 1711: TOWER };
const KINDS = [['dragon', 'Dragones'], ['rider', 'Jinetes de dragón'], ['draggy', 'Dragoncitos'], ['god', 'Dioses y colosos'], ['ranged', 'A distancia'],
  ['melee', 'Cuerpo a cuerpo'], ['siege', 'Asedio'], ['other', 'Otros']];
const CARD = [158, 176]; // Tamaño mínimo de una ficha para decidir cuántas caben por página.
const plain = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

function kindOf(item) {
  const groups = item.groups || '';
  if (/\bdragon\b/.test(groups)) return /jinete|rider/i.test(`${item.img} ${item.name}`) ? 'rider' : 'dragon';
  if (/\bdraggy\b/.test(groups)) return 'draggy';
  if (/\b(god|colossus)\b/.test(groups)) return 'god';
  return ['siege', 'ranged', 'melee'].find(kind => groups.includes(kind)) || 'other';
}

// Pestaña y filtro de cada artículo.
function place(item) {
  if (item.type === 'u') return ['characters', kindOf(item)];
  if (item.in_store === 2) return ['troll', 0];
  if (TAB_OF[item.category_id] && item.category_id !== 2) return [TAB_OF[item.category_id], item.subcategory_id];
  const defense = DEFENSES[item.subcat_functional] || (item.category_id === 2 ? item.subcategory_id : 0);
  if (defense) return ['defense', defense];
  if (item.subcat_functional === 411) return ['decorations', CIVILIZATION];
  return [Math.floor(item.subcat_functional / 100) === 3 ? 'attack' : 'village', CIVILIZATION];
}

export class Shop {
  constructor({ buy, placeStored, move, land, battles }) {
    Object.assign(this, { buy, placeStored, move, land, battles });
    this.stored = {};
    this.view = { category: 'village', sub: 0, text: '', page: 0 };
    this.shelves = new Map();
    this.products = app.items.filter(item => item.in_store);
    for (const item of this.products) {
      const [tab, sub] = place(item);
      item.shelf = sub;
      if (!this.shelves.has(tab)) this.shelves.set(tab, []);
      this.shelves.get(tab).push(item);
    }
    for (const [tab, items] of this.shelves) {
      items.sort(tab === 'characters' ? (a, b) => a.cost_type.localeCompare(b.cost_type) * -1 || a.cost - b.cost || a.id - b.id
        : (a, b) => (a.shelf === CIVILIZATION) - (b.shelf === CIVILIZATION) || a.shelf - b.shelf || a.display_order - b.display_order || a.id - b.id);
    }
    addEventListener('resize', () => { if (document.body.dataset.sheet === 'shop') this.fill(); });
  }

  // Filtros de la pestaña, como los rótulos «Todo · Torretas · Muros» del original.
  filters(tab) {
    if (tab === 'news') return packGroups();
    const items = this.shelves.get(tab) || [];
    if (tab === 'characters') return KINDS.filter(([id]) => items.some(item => item.shelf === id));
    const names = new Map(state.config.categories.flatMap(entry => entry.sub));
    names.set(CIVILIZATION, 'Civilizaciones');
    return [...new Set(items.map(item => item.shelf))].filter(id => names.has(id)).map(id => [id, names.get(id)]);
  }

  open(view = {}) {
    Object.assign(this.view, { page: 0 }, view);
    const { category: current, sub, text } = this.view;
    const choose = change => () => this.open({ text: '', ...change });
    const amount = Object.values(this.stored).reduce((sum, value) => sum + value, 0);
    const search = h('input', { type: 'search', id: 'shop-search', placeholder: 'Buscar edificio o unidad', value: text, 'aria-label': 'Buscar en la tienda',
      oninput: event => { Object.assign(this.view, { text: event.target.value, page: 0 }); this.fill(); } });
    const filters = this.filters(current);
    const turn = (step, id, label) => h('button', { class: `turn ${id}`, id, 'aria-label': label, onclick: () => { this.view.page += step; this.fill(); } });
    openSheet('shop', 'Construir', [
      h('div', { class: 'tabs', role: 'tablist' }, TABS.map(([id, name]) => h('button', { class: 'tab', role: 'tab', id: `tab-${id}`, title: name,
        'aria-selected': String(id === current || (id === 'expand' && current === 'troll')), onclick: choose({ category: id, sub: 0 }) },
      id === 'expand' ? icon('expand') : h('img', { src: asset(`/assets/html5/ui/shop-${id}.webp`), alt: '' }),
      h('span', {}, name), id === 'storage' && amount ? h('b', { class: 'badge' }, amount > 99 ? '99+' : amount) : null))),
      h('div', { class: 'filters' }, h('div', { class: 'chips' }, filters.length > 1 ? [[0, 'Todo'], ...filters].map(([id, name]) => h('button', {
        class: 'chip', 'aria-pressed': String(id === sub), onclick: choose({ sub: id }) }, name)) : null),
      h('label', { class: 'search' }, icon('search'), search)),
      h('div', { class: 'shelf' }, turn(-1, 'shop-prev', 'Página anterior'), h('div', { class: 'cards', id: 'shop-cards' }), turn(1, 'shop-next', 'Página siguiente')),
      h('p', { id: 'shop-page' })]);
    this.fill();
    const tab = document.querySelector('.tab[aria-selected="true"]');
    if (tab) tab.parentElement.scrollLeft = tab.offsetLeft - tab.parentElement.offsetLeft - 60;
    this.swipe($('shop-cards'));
  }

  swipe(box) {
    let from = null;
    box.addEventListener('pointerdown', event => { from = event.clientX; });
    box.addEventListener('pointerup', event => {
      const moved = event.clientX - from;
      const button = $(moved < 0 ? 'shop-next' : 'shop-prev');
      if (from !== null && Math.abs(moved) > 60 && !button.disabled) button.click();
      from = null;
    });
    box.addEventListener('wheel', event => {
      if (performance.now() - (this.wheeled || 0) < 220 || Math.abs(event.deltaY) < 8) return;
      this.wheeled = performance.now();
      const button = $(event.deltaY > 0 ? 'shop-next' : 'shop-prev');
      if (!button.disabled) button.click();
    }, { passive: true });
  }

  // Lo que toca enseñar: cada entrada sabe dibujar su ficha.
  entries() {
    const { category, sub, text } = this.view;
    const wanted = plain(text.trim());
    if (wanted) return this.products.filter(item => plain(item.name).includes(wanted)).map(item => () => this.card(item));
    if (category === 'news') return packCards(sub);
    if (category === 'expand') return this.expansions();
    if (category === 'storage') {
      return Object.entries(this.stored).map(([id, amount]) => [app.catalog.get(Number(id)), amount]).filter(([item]) => item)
        .map(([item, amount]) => () => h('button', { class: 'card', 'data-item': item.id, title: item.name, onclick: () => this.start(item, 'stored') },
          h('strong', {}, item.name), thumb(item, 120), h('span', { class: 'fact' }, h('i', {}, 'Tienes'), h('b', {}, `× ${amount}`))));
    }
    return (this.shelves.get(category) || []).filter(item => !sub || item.shelf === sub).map(item => () => this.card(item));
  }

  fill() {
    const box = $('shop-cards');
    const { category, text } = this.view;
    const wide = !text.trim() && (category === 'news' || category === 'expand');
    const entries = this.entries();
    box.classList.toggle('packs', wide && category === 'news');
    box.classList.toggle('lands', wide && category === 'expand');
    const [width, height] = category === 'news' && wide ? [330, 116] : category === 'expand' && wide ? [170, 1e4] : CARD;
    const columns = Math.max(category === 'news' && wide ? 1 : 2, Math.min(6, Math.floor((box.clientWidth + 12) / (width + 12))));
    const rows = Math.max(1, Math.floor((box.clientHeight + 12) / (height + 12)));
    const size = category === 'expand' && wide ? 3 : columns * rows;
    const pages = Math.max(1, Math.ceil(entries.length / size));
    const page = this.view.page = Math.max(0, Math.min(pages - 1, this.view.page));
    box.style.setProperty('--columns', columns);
    box.style.setProperty('--rows', rows);
    box.replaceChildren(...entries.slice(page * size, (page + 1) * size).map(draw => draw()));
    if (!entries.length) {
      box.append(h('p', { class: 'empty' }, text.trim() ? `No hay nada que se llame «${text.trim()}».` : 'Aquí se guardan los edificios que retires del mapa. Selecciona uno y pulsa «Guardar».'));
    }
    $('shop-prev').disabled = page === 0;
    $('shop-next').disabled = page === pages - 1;
    $('shop-page').textContent = pages > 1 ? `${page + 1} / ${pages}` : '';
  }

  expansions() {
    const card = (image, name, text, act, id) => () => h('button', { class: 'card land', id, onclick: act }, h('img', { src: asset(`/assets/html5/ui/shop-${image}.webp`), alt: name }), h('p', {}, text));
    return [card('expand', 'Amplía tu pueblo', 'Pulsa un cartel «En venta» del mapa para ampliar tu pueblo.', () => { closeSheet(); this.land(); }, 'expand-land'),
      card('conquer', 'Conquista el mundo', 'Compite contra otros imperios y conquista el mundo.', () => this.battles(), 'expand-world'),
      card('troll', 'Civilización troll', 'Construye con la civilización de los trolls.', () => this.open({ category: 'troll', sub: 0, text: '' }), 'expand-troll')];
  }

  // Pone al día qué se puede pagar sin cambiar de página.
  refresh() { this.fill(); }

  card(item) {
    const cost = [[item.cost_type, item.cost]];
    const locked = state.resources.level < item.min_level;
    const canPay = affordable(cost);
    const facts = [];
    if (item.population && item.type === 'b') facts.push(`+${item.population} población`);
    if (item.collect && item.activation) facts.push(`${item.collect} de ${RESOURCE[item.collect_type]?.name ?? 'recursos'} cada ${clock(item.activation)}`.replace(' 0 min', '').replace(' 0 s', ''));
    if (item.trains) facts.push(`Entrena ${app.catalog.get(item.trains)?.name ?? ''}`);
    if (item.attack) facts.push(`Ataque ${item.attack}`, `Vida ${item.life}`);
    return h('button', { class: `card${canPay && !locked ? '' : ' off'}`, 'data-item': item.id, title: item.name, onclick: () => {
      if (locked) toast(`Necesitas el nivel ${item.min_level}.`, 'error');
      else if (!canPay) toast(missing(cost), 'error');
      else if (item.type === 'u' && freePopulation() < item.population) toast('No hay población libre. Construye más casas.', 'error');
      else this.start(item, 'buy');
    } }, h('strong', {}, item.name), thumb(item, 120), facts.length ? h('small', {}, facts.join(' · ')) : null,
    item.xp ? h('span', { class: 'fact' }, h('i', {}, 'Exp. ganada'), h('b', {}, `${item.xp} exp`)) : null,
    h('span', { class: 'fact' }, h('i', {}, 'Coste'), locked ? h('span', { class: 'price missing' }, icon('lock'), `Nivel ${item.min_level}`) : price(...cost[0], canPay)));
  }

  // ------------------------------------------------------------- colocación

  start(item, mode, entity = null) {
    const { engine } = app;
    closeSheet();
    engine.select([]);
    const from = entity || engine.tileAt(engine.width / 2, engine.height / 2);
    engine.ghost = { item, mode, moving: entity, orientation: entity?.row[3] || 0, x: from.x, y: from.y, ok: false };
    if (!entity) this.suggest(item, from);
    this.aim(engine.ghost);
    this.render();
  }

  // Hueco válido más cercano al centro: en móvil no hace falta buscarlo a mano.
  suggest(item, from) {
    const { world, ghost } = app.engine;
    let best = Infinity;
    for (let dy = -22; dy <= 22; dy += 1) {
      for (let dx = -22; dx <= 22; dx += 1) {
        const x = from.x + dx;
        const y = from.y + dy;
        const distance = Math.hypot(dx, dy);
        if (distance >= best || !world.canPlace(item, x, y)) continue;
        // Detrás de un edificio alto quedaría tapado: mejor uno despejado.
        const score = distance + (this.hidden(item, x, y) ? 9 : 0);
        if (score < best) { best = score; ghost.x = x; ghost.y = y; }
      }
    }
  }
  hidden(item, x, y) {
    const { world } = app.engine;
    for (let step = 1; step <= 7; step += 1) {
      const cx = x - Math.floor(item.width / 2) + step;
      const cy = y - Math.floor(item.height / 2) + step;
      if (world.inside(cx, cy) && world.solid[cy * world.size + cx]) return true;
    }
    return false;
  }

  aim(tile) {
    const { ghost, world } = app.engine;
    if (!ghost) return;
    ghost.x = tile.x;
    ghost.y = tile.y;
    ghost.ok = world.canPlace(ghost.item, tile.x, tile.y, ghost.moving);
  }

  // En táctil el primer toque apunta y el segundo sobre el mismo sitio coloca.
  tap(tile, touch) {
    const { ghost } = app.engine;
    const same = ghost.x === tile.x && ghost.y === tile.y;
    this.aim(tile);
    if (!touch || same) this.confirm();
  }

  confirm() {
    const { ghost } = app.engine;
    if (!ghost) return;
    if (!ghost.ok) { toast('Aquí no cabe: necesitas espacio libre en tu territorio.', 'error'); return; }
    const { item, x, y, mode, moving } = ghost;
    if (mode === 'move') { this.cancel(); this.move(moving, x, y); return; }
    if (mode === 'stored') { this.cancel(); this.placeStored(item, x, y); return; }
    const cost = [[item.cost_type, item.cost]];
    if (!affordable(cost)) { this.cancel(); toast(missing(cost), 'error'); return; }
    this.buy(item, x, y);
    // Murallas y adornos se suelen poner en serie: el cursor sigue armado.
    if (![221, 411].includes(item.subcat_functional)) this.cancel();
    else ghost.ok = false;
  }

  cancel() {
    app.engine.ghost = null;
    this.render();
  }

  render() {
    const { ghost } = app.engine;
    const bar = $('placing');
    bar.hidden = !ghost;
    document.body.classList.toggle('placing', Boolean(ghost));
    if (!ghost) return;
    bar.replaceChildren(thumb(ghost.item, 44), h('div', { class: 'who' }, h('strong', {}, ghost.item.name),
      ghost.mode === 'buy' ? price(ghost.item.cost_type, ghost.item.cost) : h('small', {}, ghost.mode === 'move' ? 'Elige el nuevo sitio' : 'Desde el almacén')),
    h('button', { class: 'btn quiet', id: 'place-cancel', onclick: () => this.cancel() }, 'Cancelar'),
    h('button', { class: 'btn', id: 'place-ok', onclick: () => this.confirm() }, 'Colocar'));
  }
}
