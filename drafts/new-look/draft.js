// SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
// A clickable draft of the new look. All content is sample data and nothing is saved.
{
const $ = id => document.getElementById(id);
const dev = $('dev'), frame = $('frame');
const esc = s => s.replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const wrap = (n, max) => (n + max) % max;

// ---- Drawings: lines are paths, circles are pieces ----
const dots = (points, r = 5) => points.map(([x, y]) => `<circle class="k" cx="${x}" cy="${y}" r="${r}"/>`).join('');
const piece = (x, y, kind, r = 16) => kind === 'k' ? `<circle class="k" cx="${x}" cy="${y}" r="${r}"/>`
  : `<circle class="k" cx="${x + 2.5}" cy="${y + 2.5}" r="${r}"/><circle class="w" cx="${x}" cy="${y}" r="${r}"/>`;
const draw = (inner, size) => `<svg width="${size}" height="${size}" viewBox="0 0 250 250" aria-hidden="true">${inner}</svg>`;
const art = {
  morris: '<path class="l" d="M19 19H231V231H19ZM54 54H196V196H54ZM89 89H161V161H89ZM125 19V89M125 161V231M19 125H89M161 125H231"/>'
    + dots([[19, 231], [231, 231], [54, 54], [196, 54], [54, 196], [89, 161], [161, 161], [89, 89], [161, 89], [125, 89], [231, 125], [125, 231], [19, 125], [161, 125], [54, 125], [125, 196]])
    + [[19, 19, 'w'], [125, 19, 'w'], [231, 19, 'w'], [196, 125, 'w'], [125, 54, 'k'], [89, 125, 'k'], [196, 196, 'k'], [125, 161, 'k']].map(p => piece(...p)).join(''),
  streets: '<path class="l" d="M10 10H240V240H10ZM58 10V240M106 58V240M154 10V240M202 10V192M10 58H240M10 106H154M10 154H240M58 202H240M106 58L58 10M154 106H240M202 192L154 240"/>'
    + '<path class="l" style="stroke-width:9" d="M58 202V154H154V58H202"/>' + dots([[58, 154], [106, 154], [154, 154], [154, 106], [154, 58]], 8)
    + piece(58, 202, 'w') + '<circle class="w" cx="202" cy="58" r="18"/><circle class="k" cx="202" cy="58" r="11"/>',
  globe: '<circle class="l" cx="125" cy="125" r="112"/><ellipse class="l" cx="125" cy="125" rx="50" ry="112"/><path class="l" d="M125 13V237M13 125H237M30 66H220M30 184H220"/>'
    + dots([[125, 66], [125, 184], [13, 125], [237, 125], [75, 125], [125, 13], [125, 237], [82, 66], [168, 184], [220, 66], [30, 184], [220, 184]])
    + piece(125, 125, 'k') + piece(168, 66, 'w') + piece(82, 184, 'w'),
  card: '<path class="w" d="M46 14H168L208 54V236H46Z"/>' + [0, 1, 2, 3, 4].map(i => `<rect class="k" x="${66 + i * 22}" y="28" width="10" height="34"/>`).join('')
    + '<path class="l" d="M78 104H176V203H78ZM78 137H176M78 170H176M110.6 104V203M143.3 104V203"/>'
    + [[78, 104, 'w'], [110.6, 137, 'w'], [143.3, 170, 'w'], [176, 203, 'k'], [176, 104, 'k'], [78, 203, 'w']].map(p => piece(...p, 12)).join(''),
};
{
  const cell = 22, edge = 15, at = n => edge + n * cell, blocks = [[1, 5], [2, 5], [5, 4], [6, 4], [7, 4], [8, 7], [9, 7], [9, 6]];
  for (const x of [0, 1, 2, 3, 7, 8, 9]) blocks.push([x, 8]);
  for (const x of [0, 1, 2, 3, 6, 7, 8, 9]) blocks.push([x, 9]);
  art.pixels = `<path style="fill:none;stroke:var(--h)" d="${Array.from({length: 9}, (_, i) => `M${at(i + 1)} 15V235M15 ${at(i + 1)}H235`).join('')}"/>`
    + blocks.map(([x, y]) => `<rect class="k" x="${at(x)}" y="${at(y)}" width="22" height="22"/>`).join('')
    + dots([[5, 2], [6, 2], [7, 2], [1, 3], [2, 3]].map(([x, y]) => [at(x) + 11, at(y) + 11])) + '<path class="l" d="M15 15H235V235H15Z"/>' + piece(105, 149, 'w', 17);
  const five = [25, 75, 125, 175, 225];
  // 25 pieces stand for the whole card. Filled ones are used space.
  art.pieces = `<path class="l" d="${five.map(x => `M${x} 25V225M25 ${x}H225`).join('')}M25 25L225 225M225 25L25 225M125 25L225 125L125 225L25 125Z"/>`
    + [...five].reverse().flatMap((y, row) => five.map((x, i) => piece(x, y, row * 5 + i < 16 ? 'k' : 'w'))).join('');
}
const icons = {
  retro: '<path class="l" d="M9 3H39V45H9ZM14 8H34V22H14ZM19 28V38M14 33H24"/><circle class="k" cx="32" cy="33" r="3.4"/>',
  board: '<path class="l" d="M6 6H42V42H6ZM16 16H32V32H16ZM24 6V16M24 32V42M6 24H16M32 24H42"/><circle class="k" cx="24" cy="6" r="5"/><circle class="w" cx="42" cy="24" r="5"/>',
  virtua: '<path class="l" d="M5 5H21V21H5ZM27 5H43V21H27ZM5 27H21V43H5Z"/><circle class="k" cx="35" cy="35" r="8.5"/>',
  neogeo: '<path class="l" d="M6 30H42V43H6ZM17 30V16"/><circle class="k" cx="17" cy="11" r="6.5"/><circle class="k" cx="33" cy="23" r="3.6"/>',
  xbox: '<path class="l" d="M13 12H35L44 37H36L31 31H17L12 37H4ZM17 17V25M13 21H21"/><circle class="k" cx="31" cy="21" r="3.2"/>',
  chat: '<path class="l" d="M5 7H43V35H22L13 44V35H5Z"/><circle class="k" cx="15" cy="21" r="3.2"/><circle class="k" cx="24" cy="21" r="3.2"/><circle class="k" cx="33" cy="21" r="3.2"/>',
  web: '<circle class="l" cx="24" cy="24" r="19"/><ellipse class="l" cx="24" cy="24" rx="8.5" ry="19"/><path class="l" d="M5 24H43"/><circle class="k" cx="24" cy="24" r="4.5"/>',
  maps: '<path class="l" d="M6 34H42M14 6V42M34 18V42M14 14H28"/><circle class="l" cx="34" cy="14" r="7.5"/><circle class="k" cx="34" cy="14" r="3"/>',
  media: '<circle class="l" cx="24" cy="24" r="19"/><path class="k" d="M19 15L34 24L19 33Z"/>',
  books: '<path class="l" d="M24 11C18 6 10 6 5 8V40C10 38 18 38 24 42C30 38 38 38 43 40V8C38 6 30 6 24 11ZM24 11V42"/>',
  camera: '<path class="l" d="M5 13H16L19 7H29L32 13H43V41H5Z"/><circle class="l" cx="24" cy="26" r="8.5"/><circle class="k" cx="24" cy="26" r="3"/>',
  storage: '<path class="l" d="M6 4H42V13H6ZM6 19.5H42V28.5H6ZM6 35H42V44H6ZM12 13V19.5M36 13V19.5M12 28.5V35M36 28.5V35"/>',
  vault: '<path class="l" d="M5 5H43V43H5ZM24 9V14.5M24 33.5V39M9 24H14.5M33.5 24H39"/><circle class="l" cx="24" cy="24" r="9.5"/><circle class="k" cx="24" cy="24" r="3"/>',
  settings: '<path class="l" d="M5 11H43M5 24H43M5 37H43"/><circle class="k" cx="31" cy="11" r="5"/><circle class="w" cx="15" cy="24" r="5"/><circle class="k" cx="27" cy="37" r="5"/>',
};
const icon = (name, size = 50, thin = '') => `<svg class="${thin}" width="${size}" height="${size}" viewBox="0 0 48 48" aria-hidden="true">${icons[name]}</svg>`;

// ---- Sample content ----
const tiles = [
  {id: 'retro', name: 'Retro games', text: '248 games on this card', art: 'pixels', open: 'games', more: ['Continue Thwaite', () => play(0)]},
  {id: 'board', name: 'Board games', text: '90 traditional games', art: 'morris'},
  {id: 'virtua', name: 'Virtua', text: 'Android, Windows and Linux'},
  {id: 'neogeo', name: 'NeoGeo', text: 'Neo Geo games'},
  {id: 'xbox', name: 'Xbox', text: 'Stream from your console'},
  {id: 'chat', name: 'AI chat', text: 'Claude, Mistral, ChatGPT', open: 'chat'},
  {id: 'web', name: 'Web', text: '4 bookmarks', art: 'globe', open: 'web'},
  {id: 'maps', name: 'Maps', text: 'Offline: Malta', art: 'streets', open: 'map', more: ['Continue in Valletta', () => go('map')]},
  {id: 'media', name: 'Media', text: 'Music and videos'},
  {id: 'books', name: 'Books', text: 'Books on this card'},
  {id: 'camera', name: 'Camera', text: 'Take a photo'},
  {id: 'storage', name: 'Storage', text: '41 of 64 GB used', art: 'pieces', open: 'storage'},
  {id: 'vault', name: 'Vault', text: 'Passwords and keys'},
  {id: 'settings', name: 'Settings', text: 'Sound, screen, Wi-Fi', open: 'settings'},
];
const games = [['Thwaite', 'NES', 'thwaite'], ['Blast Arena Advance', 'Game Boy Advance', 'blast'], ['Concentration Room', 'NES', 'croom'],
  ['Horizontal Shooter', 'Super Nintendo', 'shooter'], ['Nova the Squirrel', 'NES'], ['robotfindskitten', 'NES']];
const systems = [['Game Boy Advance', 88], ['NES', 82], ['Mega Drive', 62], ['Super Nintendo', 14], ['Game Boy', 2]];
const services = ['Claude', 'Mistral', 'ChatGPT'];
const sample = {q: 'Which board games are good for a train?', a: 'Three that need almost no space:\n<b>Nine Men’s Morris.</b> Draw the board and use coins.\n<b>Hare and Hounds.</b> One hunts, one escapes.\n<b>Tapatan.</b> Learn it in a minute.'};
// Offsets in map pixels from Valletta at zoom 13.
const places = [['Valletta', 78, -7], ['Tas-Sliema', -57, -205], ['Il-Birgu', 196, 149], ['L-Isla', 120, 163], ['Il-Furjana', -20, 79], ['L-Imsida', -208, 40]];
const state = {screen: 'home', back: [], dark: false, tile: 0, tab: 0, pick: 0, stars: new Set([1]), game: 0, menu: 0, slot: 2, fast: false, wide: false,
  service: 0, chats: [[sample], [], []], text: '', shift: false, symbols: false, row: 2, col: 5, typing: 'chat', bookmark: 0,
  zoom: 13, x: 78, y: -7, saved: [], place: 0, setting: 0, volume: 6, bright: 8, lock: 1, store: 0, hold: 0};

// ---- Building blocks ----
const status = () => `<div class="stat"><span>10:08</span><span><svg width="24" height="18" viewBox="0 0 24 18" role="img" aria-label="Wi-Fi connected"><path class="l" d="M2 6.5a14 14 0 0 1 20 0M6 11a8.5 8.5 0 0 1 12 0"/><circle class="k" cx="12" cy="15" r="2"/></svg><span><svg width="32" height="16" viewBox="0 0 32 16" aria-hidden="true"><path class="l" style="stroke-width:2" d="M1 1H27V15H1Z"/><path class="k" d="M4 4H21V12H4ZM28 5H31V11H28Z"/></svg>86%</span></span></div>`;
const hints = list => `<div class="hint">${list.map(([k, label]) => `<span><b>${k}</b>${label}</span>`).join('')}</div>`;
const tabs = (names, on) => `<div class="tabs">L1<div>${names.map((n, i) => `<button tabindex="-1" data-tab="${i}" class="${i === on ? 'on' : ''}">${n}</button>`).join('')}</div>R1</div>`;
const rows = (list, on, height = 52) => `<div>${list.map(([name, note], i) => `<button tabindex="-1" class="row ${i === on ? 'on' : ''}" data-i="${i}" style="height:${height}px">${name}${note !== undefined ? `<small>${note}</small>` : i === on ? '<span class="dot"></span>' : ''}</button>`).join('')}</div>`;
const shot = game => games[game][2] ? `<img class="shot" src="assets/${games[game][2]}.webp" alt="">` : draw(art.pixels, 203);
const track = v => `<svg width="230" height="30" viewBox="0 0 230 30" aria-hidden="true"><path class="l" d="M10 15H220"/>${dots(Array.from({length: 11}, (_, i) => [10 + i * 21, 15]), 3.5)}<circle class="w" cx="${10 + v * 21}" cy="15" r="9"/></svg>`;
const list = () => state.tab === 1 ? games.map((g, i) => i).filter(i => state.stars.has(i)) : games.map((g, i) => i);

let timer, holding;
function say(text) {
  render();
  clearTimeout(timer);
  dev.insertAdjacentHTML('beforeend', `<div class="say">${esc(text)}</div>`);
  timer = setTimeout(render, 1900);
}
function go(screen, keep = true) {
  if (keep && state.screen !== screen) state.back.push(state.screen);
  state.screen = screen;
  render();
}
function back() { state.screen = state.back.pop() || 'home'; render(); }
function play(game) { state.game = game; go('play'); say('Start opens the game menu'); }
const move = (key, value, max) => key === 'up' ? wrap(value - 1, max) : key === 'down' ? wrap(value + 1, max) : value;

// ---- Screens ----
const screens = {
  home: {
    draw() {
      const t = tiles[state.tile];
      return status() + `<div class="hero"><div><h2>${t.name}</h2><p>${t.text}</p></div>${t.art ? draw(art[t.art], 176) : icon(t.id, 168, 'thin')}</div>`
        + `<div class="board">${tiles.map((x, i) => `<button tabindex="-1" data-i="${i}" aria-label="${x.name}" class="${i === state.tile ? 'on' : ''}">${icon(x.id)}</button>`).join('')}</div>`
        + hints([['A', 'Open'], ...(t.more ? [['X', t.more[0]]] : [])]);
    },
    key(k) {
      const row = Math.floor(state.tile / 7) * 7, col = state.tile % 7;
      if (k === 'left') state.tile = row + wrap(col - 1, 7);
      if (k === 'right') state.tile = row + wrap(col + 1, 7);
      if (k === 'up' || k === 'down') state.tile = wrap(state.tile + 7, 14);
      if (k === 'a') return go(tiles[state.tile].open || 'later');
      if (k === 'x' && tiles[state.tile].more) return tiles[state.tile].more[1]();
    },
    tap(i) { state.tile = i; this.key('a'); },
  },
  later: {
    draw() {
      const t = tiles[state.tile];
      return `<div class="bar"><h2>${t.name}</h2></div><div class="line"></div><div class="two" style="grid-template-columns:1fr 230px"><p style="margin:14px 20px;font-size:21px;line-height:1.45">${t.id === 'board' ? 'Your board game library stays exactly as it is. This look comes from it.' : 'This screen is not part of the draft yet. It would keep working as it does today.'}</p><div class="side">${t.art ? draw(art[t.art], 180) : icon(t.id, 170, 'thin')}</div></div>` + hints([['B', 'Back']]);
    },
    key() {},
  },
  games: {
    draw() {
      const items = list(), names = ['Recent', 'Favorites', 'Systems'];
      state.pick = Math.min(state.pick, Math.max(0, (state.tab === 2 ? systems : items).length - 1));
      const game = items[state.pick], head = `<div class="bar"><h2>Retro games</h2><em>248 games</em></div>` + tabs(names, state.tab);
      if (state.tab === 2) return head + `<div class="two">${rows(systems, state.pick)}<div class="side">${draw(art.pixels, 220)}</div></div>` + hints([['A', 'Open'], ['B', 'Back']]);
      if (!items.length) return head + '<p style="margin:10px 20px;font-size:21px">Press X on a game to keep it here.</p>' + hints([['B', 'Back']]);
      return head + `<div class="two">${rows(items.map(i => [games[i][0]]), state.pick)}<div class="side">${shot(game)}<div><b>${games[game][1]}</b><br><span>${game ? 'No saved state' : 'Saved in slot 2'}</span></div></div></div>`
        + hints([['A', game ? 'Play' : 'Continue'], ['X', state.stars.has(game) ? 'Remove favorite' : 'Favorite'], ['B', 'Back']]);
    },
    key(k) {
      const items = list(), max = state.tab === 2 ? systems.length : items.length;
      if (k === 'l' || k === 'r') { state.tab = wrap(state.tab + (k === 'r' ? 1 : -1), 3); state.pick = 0; }
      if (!max) return;
      state.pick = move(k, state.pick, max);
      if (k === 'a' && state.tab === 2) return say('This list is not in the draft');
      if (k === 'a') return play(items[state.pick]);
      if (k === 'x' && state.tab < 2) { const g = items[state.pick]; if (!state.stars.delete(g)) state.stars.add(g); }
    },
    tab(i) { state.tab = i; state.pick = 0; },
    tap(i) { state.pick = i; this.key('a'); },
  },
  play: {
    draw: () => games[state.game][2] ? `<img src="assets/${games[state.game][2]}.webp" alt="${games[state.game][0]}" style="width:640px;height:480px;object-fit:${state.wide ? 'fill' : 'contain'};background:#000">`
      : `<div style="flex:1;display:grid;place-items:center">${draw(art.pixels, 400)}</div>`,
    key(k) { if (k === 's') { state.menu = 0; go('menu', false); } },
  },
  menu: {
    items: () => [['Resume'], ['Save', `Slot ${state.slot}`], ['Load', `Slot ${state.slot}`], ['Speed', state.fast ? 'Fast' : 'Normal'], ['Picture', state.wide ? 'Full screen' : 'Original'], ['Restart'], ['Leave game']],
    draw() {
      return `<div class="bar"><h2>Paused</h2><em>${games[state.game][0]}</em></div><div class="line"></div><div class="two">${rows(this.items(), state.menu, 50)}<div class="side">${shot(state.game)}<span>Save slot</span><div class="slots">${[1, 2, 3, 4].map(i => `<button tabindex="-1" data-slot="${i}" class="num ${i === state.slot ? 'on' : ''}">${i}</button>`).join('')}</div></div></div>`
        + hints([['A', 'Choose'], ['L1', 'Slot'], ['R1', ''], ['B', 'Resume']].filter(h => h[1]));
    },
    key(k) {
      state.menu = move(k, state.menu, 7);
      if (k === 'l' || k === 'r') state.slot = wrap(state.slot - 1 + (k === 'r' ? 1 : -1), 4) + 1;
      if (k === 'b' || k === 's') return go('play', false);
      if (k !== 'a') return;
      if (state.menu === 0) return go('play', false);
      if (state.menu === 3) state.fast = !state.fast;
      else if (state.menu === 4) state.wide = !state.wide;
      else if (state.menu === 6) return back();
      else { go('play', false); say(['', `Saved in slot ${state.slot}`, `Loaded slot ${state.slot}`, '', '', 'Game restarted'][state.menu]); }
    },
    tap(i) { state.menu = i; this.key('a'); },
  },
  card: {
    draw() {
      return `<div style="flex:1;display:grid;grid-template-columns:1fr 236px;gap:12px;padding:34px 20px 0"><div><h2 style="font-size:44px;line-height:1.04;letter-spacing:-.025em">Your games are on this card</h2><p style="margin:16px 0 0;font-size:20px;line-height:1.4">Diamond found 248 games and can play them as they are. It only adds a folder for your saves.</p><button tabindex="-1" class="big" data-i="0">Keep my games</button><p style="margin:18px 0 0;font-size:18px;line-height:1.4;color:var(--s)">Need an empty card instead? Hold Y for three seconds to erase everything on it.</p></div><div>${draw(art.card, 236)}${state.hold ? `<svg width="230" height="30" viewBox="0 0 230 30" role="img" aria-label="Hold to erase"><path class="l" d="M10 15H220"/>${dots(Array.from({length: 11}, (_, i) => [10 + i * 21, 15]).slice(0, state.hold + 1), 8)}</svg>` : ''}</div></div>`
        + hints([['A', 'Keep'], ['Y', 'Hold to erase']]);
    },
    key(k) {
      if (k === 'a') { back(); return say('Your games stay on the card'); }
      if (k === 'y' && !holding) holding = setInterval(() => {
        state.hold += 1;
        if (state.hold > 10) { release(); back(); say('Draft only: nothing was erased'); } else render();
      }, 300);
    },
    tap() { this.key('a'); },
  },
  chat: {
    draw() {
      const chip = kind => `<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><circle class="${kind}" cx="11" cy="11" r="8.5"/></svg>`, chat = state.chats[state.service], name = services[state.service];
      return '<div style="height:10px;flex:none"></div>' + tabs(services, state.service) + `<div class="talk" ${chat.length < 2 ? 'style="justify-content:flex-start"' : ''}>${chat.slice(-3).map(m => `<div>${chip('w')}<p class="me">${m.user ? esc(m.q) : m.q}</p></div><div>${chip('k')}<p>${m.a}</p></div>`).join('')}</div>`
        + `<div class="ask">Ask ${name}</div>` + hints([['A', 'Write'], ['X', 'New chat'], ['B', 'Back']]);
    },
    key(k) {
      if (k === 'l' || k === 'r') state.service = wrap(state.service + (k === 'r' ? 1 : -1), 3);
      if (k === 'x') state.chats[state.service] = [];
      if (k === 'a') { state.typing = 'chat'; state.text = ''; return go('keys'); }
    },
    tab(i) { state.service = i; },
  },
  keys: {
    lines: () => state.symbols ? ['1234567890', '!@#$%&*()_', '+-=/:;"~^|', '[]{}<>\\€£¥'] : ['1234567890', 'qwertyuiop', "asdfghjkl'", 'zxcvbnm,.?'].map(l => state.shift ? l.toUpperCase() : l),
    wide: [['Shift', 2], ['Space', 5], ['Symbols', 3]],
    draw() {
      const cells = this.lines().flatMap((line, r) => [...line].map((ch, c) => `<button tabindex="-1" data-key="${r},${c}" class="${state.row === r && state.col === c ? 'on' : ''}">${esc(ch)}</button>`));
      const low = this.wide.map(([name, span], i) => `<button tabindex="-1" data-key="4,${i}" style="grid-column:span ${span};font-size:19px" class="${state.row === 4 && state.col === i ? 'on' : ''}">${name}</button>`);
      return `<div class="type"><span>${state.typing === 'chat' ? `Ask ${services[state.service]}` : 'Search or enter an address'}</span><p>${esc(state.text)}<i></i></p></div><div class="keys">${cells.join('')}${low.join('')}</div>`
        + hints([['A', 'Type'], ['X', 'Delete'], ['Y', 'Space'], ['Start', state.typing === 'chat' ? 'Send' : 'Go'], ['B', 'Hide']]);
    },
    key(k) {
      const spans = [0, 0, 1, 1, 1, 1, 1, 2, 2, 2];
      if (k === 'left' || k === 'right') state.col = wrap(state.col + (k === 'right' ? 1 : -1), state.row === 4 ? 3 : 10);
      if (k === 'up' || k === 'down') {
        const next = wrap(state.row + (k === 'down' ? 1 : -1), 5);
        if (next === 4 && state.row !== 4) state.col = spans[state.col];
        else if (state.row === 4 && next !== 4) state.col = [0, 4, 8][state.col];
        state.row = next;
      }
      if (k === 'x') state.text = state.text.slice(0, -1);
      if (k === 'y') this.add(' ');
      if (k === 'a' && state.row < 4) { this.add(this.lines()[state.row][state.col]); state.shift = false; }
      else if (k === 'a') { if (state.col === 0) state.shift = !state.shift; else if (state.col === 1) this.add(' '); else state.symbols = !state.symbols; }
      if (k === 's') {
        const text = state.text.trim();
        if (text && state.typing === 'chat') state.chats[state.service].push({q: text, user: true, a: 'This is a draft. Your message was not sent.'});
        back();
        if (text && state.typing === 'web') say('Draft only: no page was opened');
      }
    },
    add(ch) { if (state.text.length < 90) state.text += ch; },
  },
  web: {
    items: [['Wikipedia'], ['OpenStreetMap'], ['Project Gutenberg'], ['DuckDuckGo']],
    draw() {
      return `<div class="ask" style="margin:10px 20px 16px">Search or enter an address<b class="num" style="color:var(--i)">X</b></div><div class="two">${rows(this.items, state.bookmark, 58)}<div class="side">${draw(art.globe, 236)}</div></div>` + hints([['A', 'Open'], ['X', 'Address'], ['B', 'Back']]);
    },
    key(k) {
      state.bookmark = move(k, state.bookmark, 4);
      if (k === 'a') return say('Draft only: no page was opened');
      if (k === 'x') { state.typing = 'web'; state.text = ''; return go('keys'); }
    },
    tap(i) { state.bookmark = i; this.key('a'); },
  },
  map: {
    // Each picture is 1500 x 1150 pixels around the same point. The view is 640 x 374.
    fits: zoom => Math.abs(state.x * 2 ** (zoom - 13)) <= 430 && Math.abs(state.y * 2 ** (zoom - 13)) <= 388,
    near() { const [name, x, y] = places.reduce((a, b) => Math.hypot(a[1] - state.x, a[2] - state.y) < Math.hypot(b[1] - state.x, b[2] - state.y) ? a : b); return Math.hypot(x - state.x, y - state.y) < 70 ? name : 'Malta'; },
    draw() {
      const f = 2 ** (state.zoom - 13), size = 512 * 2 ** 13, base = (14.507 + 180) / 360 * size;
      const merc = Math.log(Math.tan(Math.PI / 4 + 35.8985 * Math.PI / 360)), lat = Math.atan(Math.sinh(merc - state.y / size * 2 * Math.PI)) * 180 / Math.PI, lon = (base + state.x) / size * 360 - 180;
      const metres = 40075016 * Math.cos(lat * Math.PI / 180) / (512 * 2 ** state.zoom), step = [2000, 1000, 500, 200][state.zoom - 12];
      return `<div class="bar" style="height:58px"><h2>${this.near()}</h2><em>${lat.toFixed(4)}° N, ${lon.toFixed(4)}° E</em></div><div class="map"><img src="assets/map-${state.zoom}.webp" alt="Map of Valletta and its harbours" style="left:${Math.round(320 - 750 - state.x * f)}px;top:${Math.round(187 - 575 - state.y * f)}px">`
        + state.saved.map(([x, y]) => `<svg style="position:absolute;left:${320 + (x - state.x) * f - 14}px;top:${187 + (y - state.y) * f - 14}px" width="30" height="30" viewBox="0 0 30 30" aria-label="Saved place">${piece(14, 14, 'w', 10)}</svg>`).join('')
        + `<svg class="aim" width="104" height="56" viewBox="0 0 104 56" fill="none" aria-hidden="true">${['#fff;stroke-width:9', '#000;stroke-width:4'].map(s => `<path style="stroke:${s}" d="M22 6H6V20M82 6H98V20M22 50H6V36M82 50H98V36"/>`).join('')}</svg>`
        + `<div class="box" style="left:20px"><div style="width:${Math.round(step / metres)}px;height:7px;border:2px solid var(--i);border-top:0;margin-bottom:6px"></div>${step < 1000 ? step + ' m' : step / 1000 + ' km'}</div><div class="box" style="right:124px;font-size:15px;font-weight:400;padding:4px 6px">© OpenStreetMap</div>`
        + `<div class="zoom"><button tabindex="-1" data-press="l" aria-label="Zoom out" ${state.zoom < 13 ? 'disabled' : ''}>−</button><button tabindex="-1" data-press="r" aria-label="Zoom in" ${state.zoom > 14 ? 'disabled' : ''}>+</button></div></div>` + hints([['X', 'Search'], ['L1', 'Out'], ['R1', 'In'], ['Start', 'Save place'], ['B', 'Back']]);
    },
    key(k) {
      const f = 2 ** (state.zoom - 13), step = 48 / f, limit = (v, max) => Math.max(-max / f, Math.min(max / f, v));
      if (k === 'left' || k === 'right') state.x = limit(state.x + (k === 'right' ? step : -step), 430);
      if (k === 'up' || k === 'down') state.y = limit(state.y + (k === 'down' ? step : -step), 388);
      if (k === 'l' && state.zoom > 12) state.zoom -= 1;
      if (k === 'r' && state.zoom < 15) { if (!this.fits(state.zoom + 1)) return say('The draft has no closer map here'); state.zoom += 1; }
      if (k === 's') { state.saved.push([state.x, state.y]); return say('Place saved'); }
      if (k === 'x') return go('places');
    },
  },
  places: {
    draw: () => `<div class="bar"><h2>Go to a place</h2></div><div class="line"></div><div class="two">${rows(places.map(p => [p[0]]), state.place)}<div class="side">${draw(art.streets, 236)}</div></div>` + hints([['A', 'Go there'], ['B', 'Back']]),
    key(k) {
      state.place = move(k, state.place, places.length);
      if (k === 'a') { [, state.x, state.y] = places[state.place]; state.zoom = 13; return back(); }
    },
    tap(i) { state.place = i; this.key('a'); },
  },
  storage: {
    draw: () => `<div class="bar"><h2>Storage</h2><em>41 of 64 GB used</em></div><div class="line"></div><div class="two">${rows([['Games', '29 GB'], ['Maps', '7 GB'], ['Books and media', '5 GB'], ['Check the card']], state.store)}<div class="side">${draw(art.pieces, 250)}</div></div>` + hints([['A', 'Open'], ['B', 'Back']]),
    key(k) {
      state.store = move(k, state.store, 4);
      if (k === 'a') return state.store === 3 ? go('card') : say('This folder is not in the draft');
    },
    tap(i) { state.store = i; this.key('a'); },
  },
  settings: {
    draw() {
      const seg = `<span class="seg"><span class="${state.dark ? '' : 'on'}">Light</span><span class="${state.dark ? 'on' : ''}">Dark</span></span>`;
      const level = v => `<span style="display:flex;align-items:center;gap:12px;font-size:20px;letter-spacing:0">${track(v)}<b style="width:50px;text-align:right">${v * 10}%</b></span>`;
      const items = [['Volume', level(state.volume)], ['Brightness', level(state.bright)], ['Appearance', seg], ['Wi-Fi', 'Connected'], ['Auto-lock', ['1 minute', '5 minutes', '15 minutes', 'Never'][state.lock]], ['Language', 'English']];
      return `<div class="bar"><h2>Settings</h2><em>10:08</em></div><div class="line"></div>${items.map(([name, value], i) => `<button tabindex="-1" class="row ${i === state.setting ? 'on' : ''}" data-i="${i}" style="height:56px;flex:none"><span>${name}</span>${value.startsWith('<') ? value : `<small style="font-size:20px">${value}</small>`}</button>`).join('')}`
        + hints(state.setting < 2 ? [['‹ ›', 'Adjust'], ['B', 'Back']] : [['A', 'Change'], ['B', 'Back']]);
    },
    key(k) {
      const step = k === 'right' || k === 'a' ? 1 : k === 'left' || k === 'x' ? -1 : 0;
      state.setting = move(k, state.setting, 6);
      if (!step) return;
      const clamp = v => Math.max(0, Math.min(10, v));
      if (state.setting === 0) state.volume = clamp(state.volume + step);
      if (state.setting === 1) state.bright = Math.max(1, clamp(state.bright + step));
      if (state.setting === 2) state.dark = k === 'a' ? !state.dark : step > 0;
      if (state.setting === 4) state.lock = wrap(state.lock + step, 4);
      if (state.setting === 3 || state.setting === 5) return say('Not in this draft');
    },
    tap(i) { state.setting = i; if (i > 1) this.key('a'); },
  },
};

// ---- Drawing and input ----
const jumps = [['Home', 'home'], ['Retro games', 'games'], ['Game menu', 'menu'], ['SD card', 'card'], ['AI chat', 'chat'], ['Keyboard', 'keys'], ['Web', 'web'], ['Maps', 'map'], ['Storage', 'storage'], ['Settings', 'settings']];
$('jump').innerHTML = jumps.map(([name, id]) => `<button data-go="${id}">${name}</button>`).join('');
function render() {
  clearTimeout(timer);
  dev.className = state.dark ? 'dark' : '';
  dev.innerHTML = screens[state.screen].draw();
  for (const b of $('jump').children) b.setAttribute('aria-current', b.dataset.go === state.screen);
}
function press(key) {
  const screen = screens[state.screen], before = state.screen;
  const own = state.screen === 'menu';
  if (key === 'b' && !own) return state.screen === 'home' ? undefined : back();
  const said = dev.querySelector('.say');
  screen.key(key);
  // A message drawn by the screen must stay visible.
  if (state.screen === before && dev.querySelector('.say') === said) render();
}
function release() { clearInterval(holding); holding = 0; if (state.hold) { state.hold = 0; if (state.screen === 'card') render(); } }
function fit() {
  const width = document.querySelector('main').clientWidth - 32, k = Math.min(width / 644, Math.max(.5, (innerHeight - 150) / 484), 1.5);
  frame.style.width = 640 * k + 4 + 'px'; frame.style.height = 480 * k + 4 + 'px';
  dev.style.transform = `scale(${k})`;
}
$('jump').onclick = e => {
  const id = e.target.dataset.go;
  if (!id) return;
  state.back = id === 'home' ? [] : ['home'];
  if (id === 'menu') state.back.push('games');
  if (id === 'keys') { state.typing = 'chat'; state.back.push('chat'); }
  go(id, false);
};
dev.onclick = e => {
  const b = e.target.closest('button'), screen = screens[state.screen];
  if (!b || b.disabled) return;
  const d = b.dataset, before = dev.querySelector('.say');
  if (d.press) return press(d.press);
  if (d.key) { [state.row, state.col] = d.key.split(',').map(Number); return press('a'); }
  if (d.slot) state.slot = +d.slot;
  if (d.tab) screen.tab(+d.tab);
  if (d.i) { screen.tap(+d.i); if (dev.querySelector('.say') !== before) return; }
  render();
};
let repeat;
const stop = () => { clearTimeout(repeat); release(); document.querySelectorAll('#pad .hit').forEach(b => b.classList.remove('hit')); };
$('pad').addEventListener('pointerdown', e => {
  const b = e.target.closest('button');
  if (!b) return;
  e.preventDefault();
  b.classList.add('hit');
  const key = b.dataset.k, again = () => { press(key); repeat = setTimeout(again, 120); };
  press(key);
  // Held directions repeat at the pace of the real app runner.
  if (['up', 'down', 'left', 'right'].includes(key)) repeat = setTimeout(again, 360);
});
for (const type of ['pointerup', 'pointercancel', 'blur']) addEventListener(type, stop);
// Enter and Space on a focused pad button do not send pointer events.
$('pad').addEventListener('click', e => { if (!e.detail && e.target.closest('button')) press(e.target.closest('button').dataset.k); });
const letters = {ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Escape: 'b', a: 'a', b: 'b', x: 'x', y: 'y', l: 'l', r: 'r', s: 's'};
addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const key = letters[e.key.length === 1 ? e.key.toLowerCase() : e.key];
  if (!key || (e.repeat && key.length === 1)) return;
  e.preventDefault();
  press(key);
});
addEventListener('keyup', release);
addEventListener('resize', fit);
fit();
render();
}
