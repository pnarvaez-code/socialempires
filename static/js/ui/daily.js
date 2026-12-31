// Bono diario del original: cinco premios seguidos y vuelta a empezar.
import { app } from '../core/app.js';
import { number, RESOURCE } from '../core/format.js';
import { state } from '../game/economy.js';
import { art, closeDialog, h, openDialog, thumb } from './dom.js';

export function openDaily(claim) {
  const { config, daily } = state;
  // Cada día de héroe enseña uno de los que pueden tocar.
  const picture = ([kind, amount], day) => (kind === 'hero' ? [thumb(app.catalog.get(config.dailyHeroes[day % config.dailyHeroes.length])), h('span', {}, 'Un héroe')] : [art(RESOURCE[kind].art), h('span', {}, number(amount))]);
  const [kind, amount] = config.daily[daily.day];
  openDialog('Bono diario', [
    h('p', {}, '¡Entra cada día y reclama tu premio!'),
    h('p', { class: 'won-today' }, kind === 'hero' ? '¡Hoy te toca un héroe!' : `Hoy ganas ${number(amount)} de ${RESOURCE[kind].name}`),
    h('ol', { class: 'days', style: 'margin:0;padding:0;list-style:none' }, config.daily.map((prize, day) => h('li', { class: day < daily.day ? 'done' : day === daily.day ? 'today' : '' },
      h('strong', {}, `Día ${day + 1}`), h('div', { class: 'prize-box' }, picture(prize, day)), day === daily.day ? h('em', {}, 'Hoy') : day === daily.day + 1 ? h('em', {}, 'Mañana') : null))),
    h('div', { class: 'actions' }, h('button', { class: 'btn gold big', id: 'claim-daily', onclick: () => { closeDialog(); claim(); } }, 'Recoger premio'))]);
}
