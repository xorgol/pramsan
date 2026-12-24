'use strict';
const REPO = 'https://github.com/xorgol/pramsan';
const DAYS = [0, 1, 3, 7, 14, 30, 60];           // review intervals, by box
const $ = s => document.querySelector(s);
const app = $('#app'), dlg = $('#dlg');

// ---------- helpers ----------
function h(tag, props, ...kids) {
  const [name, ...cls] = tag.split('.'), el = document.createElement(name || 'div');
  if (cls.length) el.className = cls.join(' ');
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, '');
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  el.append(...kids.flat().filter(k => k != null && k !== false));
  return el;
}
const fold = s => s.normalize('NFD').toLowerCase().replace(/[^a-z]/g, '');
const exact = s => s.normalize('NFC').toLowerCase().replace(/[’`´]/g, "'").replace(/\s+/g, ' ').trim();
const shuffle = a => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0; [a[i], a[j]] = [a[j], a[i]]; } return a; };
const dayKey = (n = 0) => { const d = new Date(); d.setDate(d.getDate() + n); return d.toLocaleDateString('sv'); };
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// ---------- install and offline use ----------
let installEvent = null;                         // set only where the browser offers its own install dialog
const installed = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
const showInstall = () => { const b = $('#install'); if (b) b.hidden = !installEvent; };
window.addEventListener('beforeinstallprompt', e => { installEvent = e; showInstall(); });
window.addEventListener('appinstalled', () => { installEvent = null; showInstall(); });
navigator.serviceWorker?.register('sw.js').catch(() => { /* the site works without it */ });

// ---------- progress, kept in this browser only ----------
const KEY = 'pramsan-v1';
const fresh = () => ({ done: {}, srs: {}, xp: 0, streak: 0, last: '', tab: 0 });
let S = fresh();
try { S = Object.assign(fresh(), JSON.parse(localStorage.getItem(KEY)) || {}); } catch { /* start fresh */ }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch { /* private mode */ } };
const streak = () => (S.last === dayKey() || S.last === dayKey(-1)) ? S.streak : 0;
function grade(id, ok) {
  const box = ok ? Math.min((S.srs[id]?.[0] ?? 0) + 1, DAYS.length - 1) : 0;
  S.srs[id] = [box, dayKey(DAYS[box])];
}
const due = () => Object.keys(S.srs).filter(id => W.has(id) && S.srs[id][1] <= dayKey()).sort((a, b) => S.srs[a][0] - S.srs[b][0]);

// ---------- data ----------
let D, W, wordPool, idiomPool, sentPool, sentOf;   // sentOf: word id -> sentences that hide it
const meanings = w => new Set([...w.i.split(','), ...(w.a || [])].map(fold).filter(Boolean));
const overlap = (a, b) => { const m = meanings(b); return [...meanings(a)].some(x => m.has(x)); };
const isIdiom = w => w.t === 4, isSent = w => w.t === 5;
const bare = x => x.replace(/ \(.*\)$/, '');           // "älbor (antiquato)" -> "älbor"
const capacchi = w => [...(w.k || []), ...(w.kd || [])].map(bare);   // k = same word in his spelling, kd = a different word
const capLines = w => [w.k && 'Grafia di Capacchi: ', w.kd && 'Capacchi dà un’altra parola: '].map((t, i) => t && h('p.more', null, t, h('b.pr', null, (i ? w.kd : w.k).join(', '))));
function distractors(w, n) {
  const pool = shuffle(isIdiom(w) ? idiomPool : wordPool).filter(o => o.id !== w.id && o.t <= Math.max(w.t, 2) && !overlap(o, w) && !(w.y || []).includes(o.p) && !capacchi(w).some(x => fold(x) === fold(o.p)));
  const near = pool.filter(o => o.c === w.c && Math.abs(o.i.length - w.i.length) < 7);
  return [...new Set([...near, ...pool])].slice(0, n);
}
function accepted(w) {
  const same = isIdiom(w) ? [] : D.items.filter(o => o.t < 4 && o.i.split(',').some(x => w.i.split(',').some(y => fold(x) === fold(y)))).flatMap(o => [o.p, ...(o.v || []), ...capacchi(o)]);
  return [w.p, ...(w.v || []), ...(w.y || []), ...capacchi(w), ...same];
}

// ---------- screens ----------
const screens = { impara, ripassa, vocabolario, info };
function route() {
  if (!D) return;
  const name = location.hash.slice(1), scr = screens[name] ? name : 'impara';
  session = null; document.body.classList.remove('in-session');
  if (dlg.open) dlg.close();
  document.querySelectorAll('nav a').forEach(a => a.getAttribute('href') === '#' + scr ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  const n = streak();
  $('#stats').replaceChildren(h('div', { title: 'Giorni di fila' }, `${n} `, h('span', null, n === 1 ? 'giorno' : 'giorni')), h('div', { title: 'Punti' }, `${S.xp} `, h('span', null, 'punti')));
  app.replaceChildren(...screens[scr]());
  window.scrollTo(0, 0);
  if (scr === 'impara') { const nx = app.querySelector('section .node.next, details[open] .node.next'); if (nx && Object.keys(S.done).length) nx.scrollIntoView({ block: 'center' }); }
}
const flat = sec => sec.units.flatMap(u => u.lessons.map((ids, i) => ({ id: `${sec.name}/${u.name}/${i}`, ids, unit: u, n: i + 1 })));

function impara() {
  const sec = D.path[S.tab] || D.path[0], all = flat(sec), first = all.find(l => !S.done[l.id]);
  const seg = h('div.seg', { role: 'group', 'aria-label': 'Percorsi' }, D.path.map((s, i) =>
    h('button', { 'aria-pressed': String(s === sec), onclick: () => { S.tab = i; save(); route(); } }, s.name)));
  let k = 0;
  const units = sec.units.map(u => {
    const ls = all.filter(l => l.unit === u), got = ls.filter(l => S.done[l.id]).length;
    const next = sec.free ? ls.find(l => !S.done[l.id]) : first;        // free: every theme can be started on its own
    return h(sec.free ? 'details.unit' : 'section.unit', sec.free && { open: S.unit === u.name, ontoggle: e => { if (e.target.open) { S.unit = u.name; save(); } } },
      h(sec.free ? 'summary' : 'header', null, h('h2', null, u.name), h('span', null, `${got} / ${ls.length}`)),
      h('ol.path', null, ls.map(l => {
        const st = S.done[l.id] ? 'done' : l === next ? 'next' : 'locked', x = Math.sin(k++ * Math.PI / 3).toFixed(2);
        const lab = { done: 'completata', next: 'da fare', locked: 'bloccata' }[st];
        return h('li', { style: `--x:${x}` }, h(`button.node.${st}`, { 'aria-label': `${u.name}, lezione ${l.n}, ${lab}`, onclick: () => st === 'locked' ? askSkip(sec, l) : start(l.ids, 'lesson', { lesson: l }) }, st === 'done' ? '✓' : String(l.n)));
      })));
  });
  const hello = Object.keys(S.done).length ? [] : [h('h1', null, 'Impara il parmigiano, poche parole alla volta'), h('p.note', null, 'Tocca la prima lezione per cominciare. Se sai già qualcosa, tocca una lezione più avanti: con una breve prova puoi saltarci direttamente.')];
  return [...hello, seg, sec.free && h('p.note', null, 'Parole meno comuni, divise per tema. Scegli quello che ti interessa: non serve seguire l’ordine.'), ...units].filter(Boolean);
}
function ask(title, text, ...buttons) {
  dlg.replaceChildren(h('h2', null, title), h('p', null, text), h('div.row', null, buttons.map(([t, fn, ghost]) => h(ghost ? 'button.btn.ghost' : 'button.btn', { onclick: () => { dlg.close(); fn?.(); } }, t))));
  dlg.showModal();
}
function askSkip(sec, l) {
  const all = flat(sec).filter(x => !sec.free || x.unit === l.unit), before = all.slice(0, all.findIndex(x => x.id === l.id)).filter(x => !S.done[x.id]);
  ask('Vuoi saltare fin qui?', 'Dodici domande sulle lezioni precedenti. Con non più di due errori le sblocchi tutte.',
    ['Fai la prova', () => start(shuffle(before.flatMap(x => x.ids)).slice(0, 12), 'test', { before })], ['Annulla', null, true]);
}

function ripassa() {
  const d = due(), seen = Object.keys(S.srs).filter(id => W.has(id)), solid = seen.filter(id => S.srs[id][0] >= 4).length;
  const out = [h('h1', null, 'Ripassa')];
  if (!seen.length) return [...out, h('p', null, 'Qui tornano le parole che hai già incontrato, al momento giusto per non dimenticarle. Fai la prima lezione per iniziare.'), h('a', { href: '#impara' }, 'Vai alle lezioni')];
  out.push(h('p', null, `Hai incontrato ${plural(seen.length, 'parola', 'parole')}; ${solid === 1 ? '1 è ben salda' : solid + ' sono ben salde'}.`));
  if (d.length) out.push(h('p', null, d.length === 1 ? 'Oggi c’è 1 parola da ripassare.' : `Oggi ci sono ${d.length} parole da ripassare.`), h('button.btn', { onclick: () => start(d.slice(0, 12), 'review') }, 'Inizia il ripasso'));
  else out.push(h('p', null, 'Per oggi sei in pari. Se vuoi, puoi allenarti lo stesso.'), h('button.btn', { onclick: () => start(shuffle(seen).slice(0, 12), 'review', { extra: true }) }, 'Allenati comunque'));
  return out;
}

const details = w => [
  ...capLines(w),
  w.a && h('p', null, 'Anche: ' + w.a.join(', ')),
  w.v && h('p', null, 'Varianti: ' + w.v.join(', ')),
  w.y && h('p', null, 'Si dice anche: ' + w.y.join(', ')),
  w.m && fold(w.m) !== fold(w.i) && h('p', null, `Malaspina traduce: «${w.m}»`),
  w.d && h('p', null, w.d),
  ...(w.x || []).map(([p, i]) => h('p', null, h('b.pr', null, p), ' – ' + i)),
];
// Page scans: Malaspina on the Internet Archive (matched page by page), Capacchi on the Parma libraries' site.
const SCANS = {
  Malaspina: (v, p) => {
    const [copy, shift] = v === 1 ? ['11', p < 38 ? 16 : 18] : v === 2 ? ['07', 9] : v === 4 ? ['12', 6]
      : p === 76 || p === 77 ? ['09', 6] : ['05', p < 76 ? 9 : 7]; // copy 05 lacks pages 76 and 77
    return `https://archive.org/details/vocabolarioparm${copy}malagoog/page/n${p + shift}/mode/1up`;
  },
  Capacchi: (v, p) => `https://flippingbooks.comune.parma.it/Libri/Capacchi_Dizionario%20vol.%20${v}/files/assets/common/page-substrates/page${String(p).padStart(4, '0')}.jpg`,
};
function source(s) {
  let book;
  return s.split(/(Malaspina|Capacchi|vol\. \d, scansione p\. \d+)/).map(t => {
    if (SCANS[t]) book = t;
    const m = book && t.match(/^vol\. (\d), scansione p\. (\d+)$/);
    return m ? h('a', { href: SCANS[book](+m[1], +m[2]), target: '_blank', rel: 'noopener', 'aria-label': `${book}, ${t} (si apre in una nuova scheda)` }, t) : t;
  });
}
// Trade terms, slang and set phrases: looked up here only, never in lessons, so they are fetched when needed.
let terms, termsAsked, index;
const LABELS = { gergo: 'Gergo furbesco, la parlata segreta di ladri e vagabondi', frase: 'Modo di dire' };
const loadTerms = () => termsAsked ||= fetch('mestieri.json').then(r => { if (!r.ok) throw Error(r.status); return r.json(); }).then(l => {
  terms = l.map(([id, p, i, b, ref, d]) => { const [v, n] = ref.split('/'); return { id, p, i, b, d, s: `Malaspina, vol. ${v}` + (n > 0 ? `, scansione p. ${n}` : '') }; });
  index = null;
}).catch(e => { termsAsked = null; throw e; });
const searchIndex = () => index ||= [...D.items, ...(terms || [])].map(w => ({ w, p: fold(w.p), its: [...new Set([w.i, ...w.i.split(','), ...(w.a || []), ...capacchi(w)].map(fold))], b: w.b && fold(w.b) }));
function vocabolario() {
  const list = h('div'), count = h('p.note', { role: 'status' }), hint = h('p.note');
  const input = h('input.search', { type: 'search', placeholder: 'Cerca in parmigiano o in italiano', 'aria-label': 'Cerca una parola', autocapitalize: 'off', spellcheck: 'false', oninput: () => show() });
  const show = () => {
    const f = fold(input.value), all = searchIndex();
    let r = all.map(x => x.w);
    if (f) {
      const score = x => x.p === f || x.its.includes(f) ? 0 : x.b === f ? 1 : x.p.startsWith(f) || x.its.some(y => y.startsWith(f)) ? 2 : x.p.includes(f) || x.its.some(y => y.includes(f)) ? 3 : 9;
      r = all.map((x, i) => [score(x), i, x.w]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2]);
    }
    count.textContent = !r.length ? 'Nessun risultato. Prova con una parola italiana o senza accenti.' : r.length > 60 ? `${r.length.toLocaleString('it')} voci, ecco le prime 60` : plural(r.length, 'voce', 'voci');
    list.replaceChildren(...r.slice(0, 60).map(w => h('details.word', null,
      h('summary', null, h('span.pr', null, w.p), h('span', null, w.i), (w.c || w.b) && h('span.c', null, w.c || w.b)),
      h('div.body', null, w.b && h('p', null, LABELS[w.b] || `Termine di mestiere o di settore: ${w.b}`), details(w), h('p.src', null, source(w.s))))));
  };
  const ready = () => { hint.textContent = 'Ci sono anche i termini dei mestieri, le piante, gli animali e il gergo: prova a cercare «gergo», «cappellai» o «piante».'; };
  show();
  if (terms) ready();
  else {
    hint.textContent = 'Carico anche i termini dei mestieri e il gergo…';
    // keep what is already open on screen: only refresh the list if a search is under way or nothing is open
    loadTerms().then(() => { ready(); if (input.value || !list.querySelector('[open]')) show(); }, () => { hint.textContent = 'Non riesco a caricare i termini dei mestieri e il gergo: qui sotto cerchi solo tra le altre voci.'; });
  }
  return [h('h1', null, 'Vocabolario'), input, hint, count, list];
}

function info() {
  const a = (href, t) => h('a', { href }, t);
  return [h('div.prose', null,
    h('h1', null, 'Da dove vengono queste parole'),
    h('p', null, 'Le parole, le espressioni e le definizioni vengono dal ', h('em', null, 'Vocabolario parmigiano-italiano'), ' di Carlo Malaspina, stampato a Parma in quattro volumi tra il 1856 e il 1859.'),
    h('p', null, 'Il database digitale è opera di ', h('strong', null, 'FuoriFuoco APS'), ', con il progetto ', a('https://mocodit.fuorifuocoaps.org/', 'Mo Co’ Dit'), ', realizzato con il sostegno del Comune di Parma e della Regione Emilia-Romagna. Per consultare il vocabolario completo, con quasi 55.000 voci, usa la loro app (', a('https://github.com/FuoriFuoco-APS/Mo-Co-Dit', 'codice su GitHub'), ').'),
    h('p', null, 'Per 6.498 parole su 7.391 trovi anche la grafia novecentesca del ', h('em', null, 'Dizionario italiano-parmigiano'), ' di Guglielmo Capacchi (Artegrafica Silva, Parma 1992), letta dalle scansioni pubblicate dalle ', a('https://dialetto.comune.parma.it/', 'Biblioteche del Comune di Parma'), '. Nelle risposte scritte valgono tutte e due le grafie. Quando Capacchi usa proprio un’altra parola, è indicato. Le forme di Capacchi sono usate con il permesso, per questo progetto senza scopo di lucro.'),
    h('p', null, 'Pramsan è un progetto indipendente: non è un prodotto di FuoriFuoco APS né dell’editore del dizionario di Capacchi.'),
    h('h2', null, 'Come si legge'),
    h('ul', null, h('li', null, h('b', null, 'oeu'), ' si pronuncia come ', h('em', null, 'eu'), ' in francese: ', h('b.pr', null, 'foèugh'), ', fuoco.'),
      h('li', null, h('b', null, 'é'), ' è stretta, ', h('b', null, 'è'), ' è aperta.'),
      h('li', null, 'L’apostrofo in mezzo alla parola separa due suoni: ', h('b.pr', null, 'farén\'na'), ', farina.'),
      h('li', null, 'Capacchi scrive spesso ', h('b', null, 'ä'), ' dove Malaspina ha ', h('b', null, 'a'), ' (', h('b.pr', null, 'andar'), ', ', h('b.pr', null, 'andär'), '), e ', h('b', null, 'ó'), ' al posto di ', h('b', null, 'oeu'), ' (', h('b.pr', null, 'foèugh'), ', ', h('b.pr', null, 'fógh'), ').')),
    h('h2', null, 'Cosa tenere presente'),
    h('p', null, 'È il parmigiano dell’Ottocento: parole, grafia e definizioni riflettono la loro epoca, e oggi qualcosa si dice diversamente. Il testo è stato acquisito da una scansione, quindi può contenere errori. Nel vocabolario ogni voce indica volume e pagina della scansione: toccali per vedere la pagina originale, su Internet Archive per Malaspina e sul sito delle Biblioteche di Parma per Capacchi.'),
    h('p', null, 'I termini dei mestieri, le piante, gli animali, il gergo furbesco e altri modi di dire, circa 10.500 voci, si trovano solo nel vocabolario e non nelle lezioni. Sono stati scelti in modo automatico, quindi qualche errore di lettura è più probabile: in caso di dubbio guarda la pagina originale.'),
    h('p', null, 'Per i modi di dire delle lezioni la traduzione in italiano corrente è stata aggiunta per questa app; quella di Malaspina resta visibile accanto. Anche le frasi da completare vengono dal suo vocabolario, scelte a mano e tradotte per questa app.'),
    ...(installed() ? [] : [
      h('h2', null, 'Installa l’app'),
      h('p', null, 'Puoi aggiungere Pramsan al telefono o al computer: si apre come un’app e funziona anche senza connessione.'),
      h('button.btn', { id: 'install', hidden: !installEvent, onclick: () => { installEvent?.prompt(); installEvent = null; showInstall(); } }, 'Installa'),
      h('ul', null,
        h('li', null, h('b', null, 'iPhone e iPad'), ': in Safari tocca Condividi, poi «Aggiungi alla schermata Home». L’app installata parte da zero, senza i progressi già fatti in Safari: meglio installarla prima di cominciare.'),
        h('li', null, h('b', null, 'Android e computer'), ': se non vedi il pulsante, cerca «Installa» o «Aggiungi a schermata Home» nel menu del browser.'))]),
    h('h2', null, 'Anche in Anki'),
    h('p', null, 'Le stesse parole sono disponibili come mazzo di 16.282 carte: ', a(REPO + '/raw/main/parmigiano.apkg', 'scarica il mazzo Anki'), '. Il codice di questa app è ', a(REPO, 'su GitHub'), '.'),
    h('h2', null, 'I tuoi progressi'),
    h('p', null, 'Restano solo su questo dispositivo: niente account, niente tracciamento.'),
    h('button.btn.ghost', { onclick: () => ask('Cancellare i progressi?', 'Lezioni, punti e ripassi verranno azzerati. Non si può annullare.', ['Cancella tutto', () => { S = fresh(); save(); location.hash = '#impara'; }], ['Annulla', null, true]) }, 'Cancella i progressi'))];
}

// ---------- lesson engine ----------
let session = null;
function start(ids, mode, extra = {}) {
  const ws = ids.map(id => W.get(id)), q = [];
  const gap = (w, k = 'gap') => ({ k, w, f: isSent(w) ? w : shuffle(sentOf.get(w.id))[0] });
  const recall = w => isSent(w) ? (Math.random() < .5 && w.p.split(' ').length > 3 ? { k: 'tiles', w } : gap(w, 'gapType')) : ({ k: isIdiom(w) ? 'tiles' : Math.random() < .5 ? 'type' : 'toPr', w });
  if (mode === 'lesson' && isSent(ws[0])) {
    for (let i = 0; i < ws.length; i += 3) { const g = ws.slice(i, i + 3); q.push(...g.map(w => gap(w)), ...shuffle(g).map(recall)); }
  } else if (mode === 'lesson') {
    for (let i = 0; i < ws.length; i += 3) {
      const g = ws.slice(i, i + 3);
      q.push(...g.filter(w => (w.o || isIdiom(w)) && !S.srs[w.id]).map(w => ({ k: 'intro', w })));
      q.push(...shuffle(g).map(w => ({ k: 'toIt', w })));
    }
    if (ws.length >= 4) q.push({ k: 'match', ws: shuffle(ws).slice(0, isIdiom(ws[0]) ? 4 : 5) });
    q.push(...shuffle(ws).map(recall));
    q.push(...shuffle(ws.filter(w => sentOf.has(w.id))).slice(0, 2).map(w => gap(w)));   // the new words at work in a sentence
  } else if (mode === 'review') q.push(...ws.map(w => isSent(w) && (S.srs[w.id]?.[0] ?? 0) < 2 || sentOf.has(w.id) && Math.random() < .35 ? gap(w) : (S.srs[w.id]?.[0] ?? 0) < 2 && Math.random() < .5 ? { k: 'toIt', w } : recall(w)));
  else q.push(...ws.map((w, i) => isSent(w) ? gap(w) : ({ k: i % 2 ? 'toPr' : 'toIt', w })));
  session = { q, mode, extra, total: q.length, ok: 0, errors: 0, missed: new Set() };
  document.body.classList.add('in-session');
  step();
}
function quit() {
  if (!session.ok) return route();
  ask('Vuoi uscire?', 'I progressi di questa lezione andranno persi.', ['Continua la lezione'], ['Esci', route, true]);
}
function step() {
  const s = session; if (!s) return;
  if (!s.q.length || (s.mode === 'test' && s.errors > 2)) return finish();
  s.cur = s.q.shift(); s.locked = false;
  const body = kinds[s.cur.k](s.cur);
  app.replaceChildren(h('div.session', null,
    h('div.bar', null, h('button.x', { 'aria-label': 'Esci dalla lezione', onclick: quit }, '×'),
      h('div.track', { role: 'progressbar', 'aria-label': 'Avanzamento', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': Math.round(s.ok / s.total * 100) }, h('i', { style: `width:${s.ok / s.total * 100}%` }))),
    body));
  window.scrollTo(0, 0);
  (app.querySelector('.typed, .intro .btn, .intro + .btn') || app).focus({ preventScroll: true });
}
function answer(ok, note) {
  const s = session, c = s.cur; if (s.locked) return; s.locked = true;
  const w = c.w;
  if (w && !c.retry && s.mode !== 'test') (s.marks ||= new Map()).set(w.id, (s.marks.get(w.id) ?? true) && ok);
  if (ok) s.ok++; else { s.errors++; if (w) s.missed.add(w); if (s.mode === 'test') s.ok++; else s.q.push({ ...c, retry: true }); }
  const go = h('button.btn', { onclick: step }, 'Continua');
  const f = c.f, key = f && W.get(f.l);
  if (f) { const b = app.querySelector('.gap'); b.textContent = f.g[1]; b.classList.add(ok ? 'ok' : 'no'); b.removeAttribute('aria-label'); }
  const extra = f ? key && capLines(key) : w && [...capLines(w), w.m && fold(w.m) !== fold(w.i) && h('p.more', null, `Malaspina: «${w.m}»`), w.d && h('p.more', null, w.d), w.x && h('p.more', null, h('b', null, w.x[0][0]), ' – ' + w.x[0][1])];
  app.append(h(`div.fb.${ok ? 'ok' : 'no'}`, { role: 'status' }, h('div', null, h('div', null,
    h('h2', null, ok ? ['Esatto!', 'Giusto!', 'Ben fatto!'][Math.random() * 3 | 0] : 'Non proprio'),
    f ? h('p', null, note ? note + ' ' : '', h('b.pr', null, key ? key.p : f.g[1]), key && ' = ' + key.i) : w && (!ok || note) && h('p', null, note ? note + ' ' : '', h('b.pr', null, w.p), ' = ' + w.i), extra), go)));
  go.focus({ preventScroll: true });
}
function finish() {
  const s = session, pass = s.mode !== 'test' || s.errors <= 2; let pts = 0;
  if (pass) {
    pts = s.mode === 'test' ? 20 : 10 + (s.errors ? 0 : 5);
    if (s.mode === 'test') s.extra.before.forEach(l => { S.done[l.id] = 1; l.ids.forEach(id => { S.srs[id] ||= [1, dayKey(1 + (Math.random() * 7 | 0))]; }); });
    else s.marks?.forEach((ok, id) => { if (!(s.extra.extra && ok)) grade(id, ok); });
    if (s.extra.lesson) S.done[s.extra.lesson.id] = 1;
    S.streak = S.last === dayKey() ? S.streak : streak() + 1; S.last = dayKey(); S.xp += pts; save();
  }
  const title = !pass ? 'Non ancora' : s.mode === 'test' ? 'Prova superata!' : s.mode === 'review' ? 'Ripasso finito!' : 'Lezione finita!';
  const text = !pass ? 'Troppi errori per saltare: riparti dalle lezioni precedenti, ci arrivi in fretta.' : `Hai guadagnato ${pts} punti${s.errors ? '' : ' senza nemmeno un errore'}. ${S.streak === 1 ? 'Torna domani per iniziare una serie.' : `Sei a ${S.streak} giorni di fila.`}`;
  const sec = s.extra.lesson && D.path.find(p => p.units.includes(s.extra.lesson.unit)), todo = sec ? flat(sec).filter(l => !S.done[l.id]) : [], next = sec?.free ? todo.find(l => l.unit === s.extra.lesson.unit) : todo[0];
  const main = next ? h('button.btn', { onclick: () => start(next.ids, 'lesson', { lesson: next }) }, 'Prossima lezione') : h('button.btn', { onclick: route }, 'Continua');
  app.replaceChildren(h('div.end', null, h('img', { src: 'favicon.svg', alt: '' }), h('h1', null, title), h('p', null, text),
    s.missed.size ? h('div', null, h('p.note', null, 'Da rivedere:'), h('ul', null, [...s.missed].map(w => h('li', null, h('b.pr', null, w.p), ' = ' + w.i)))) : null,
    h('div.row', null, main, next && h('button.btn.ghost', { onclick: route }, 'Torna al percorso'))));
  s.cur = null; main.focus();
}

// a sentence with one word missing, and its translation
const gapHead = f => [h('p.ask', null, 'Completa la frase'), h('p.gloss', null, f.i),
  h('p.sentence.pr', null, f.g[0], h('span.gap', { 'aria-label': 'parola mancante' }, '\u00a0'), f.g[2])];
function choice(w, askText, prompt, promptCls, label, optCls) {
  const btns = options(w, label, optCls);
  return h('div', null, h('p.ask', null, askText), h(`h1.prompt${promptCls}`, null, prompt), h('div.opts', null, btns));
}
function options(w, label, optCls, skip = () => false) {
  const seen = new Set([label(w)]), opts = [w];
  for (const o of distractors(w, 12)) { if (opts.length === 4) break; if (!skip(o) && !seen.has(label(o))) { seen.add(label(o)); opts.push(o); } }
  const btns = shuffle(opts).map((o, i) => h(`button.opt${optCls}`, { 'data-id': o.id, onclick: e => {
    if (session.locked) return;
    btns.forEach(b => { b.disabled = true; if (b.dataset.id === w.id) b.classList.add('ok'); });
    if (o !== w) e.currentTarget.classList.add('no');
    answer(o === w);
  } }, h('kbd', { 'aria-hidden': 'true' }, String(i + 1)), label(o)));
  return btns;
}
function typed(head, ok, right) {
  const inp = h('input.typed', { type: 'text', 'aria-label': 'La tua risposta', autocomplete: 'off', autocapitalize: 'off', autocorrect: 'off', spellcheck: 'false' });
  const add = c => { const [a, b] = [inp.selectionStart, inp.selectionEnd]; inp.setRangeText(c, a, b, 'end'); inp.focus(); };
  return h('form', { onsubmit: e => {
    e.preventDefault(); if (session.locked || !fold(inp.value)) return;
    const hit = ok.find(x => fold(x) === fold(inp.value)); inp.disabled = true;
    answer(!!hit, hit && fold(hit) !== fold(right) ? `Va bene anche ${hit}. Qui:` : hit && !ok.some(x => exact(x) === exact(inp.value)) ? 'Occhio agli accenti:' : '');
  } }, head, inp,
    h('div.keys', { 'aria-label': 'Lettere accentate' }, [...'àäèéìòóôù\''].map(c => h('button', { type: 'button', onclick: () => add(c) }, c))),
    h('div.row', null, h('button.btn', { type: 'submit' }, 'Verifica'), h('button.btn.ghost', { type: 'button', onclick: () => { inp.disabled = true; answer(false); } }, 'Non lo so')));
}
const kinds = {
  intro: ({ w }) => h('div', null, h('p.ask', null, isIdiom(w) ? 'Nuovo modo di dire' : 'Parola nuova'),
    h('div.intro', null, h('h1.prompt', null, w.p), h('p.big', null, w.i), ...capLines(w), w.m && fold(w.m) !== fold(w.i) && h('p.more', null, `Malaspina: «${w.m}»`), w.x && h('p.more', null, h('b', null, w.x[0][0]), ' – ' + w.x[0][1])),
    h('button.btn', { onclick: () => { if (session.locked) return; session.locked = true; session.ok++; step(); } }, 'Ho capito')),
  toIt: ({ w }) => choice(w, 'Cosa vuol dire?', w.p, '.pr', o => o.i, ''),
  toPr: ({ w }) => choice(w, 'Come si dice in parmigiano?', w.i, '.it', o => o.p, '.pr'),
  gap: ({ f }) => {
    const w = W.get(f.l) || { id: f.id, p: f.g[1], i: f.g[1], t: 2, c: 'verbo' };   // the unlinked ones are all verbs
    // some entries carry no category: guess it, so that grammar alone doesn't give the answer away
    const key = { ...w, c: w.c || (/[aei]re$/.test(w.i) ? 'verbo' : ['occ', 'oeuv', 'sgnor'].includes(w.id) ? 's. m.' : w.c) }, there = new Set(f.p.split(/[ ']/).map(fold));
    const label = o => (o === key ? f.g[1] : o.p).toLowerCase();
    return h('div', null, gapHead(f), h('div.opts', null, options(key, label, '.pr', o => there.has(fold(o.p)) || o.p.includes(' '))));
  },
  gapType: ({ f }) => { const key = W.get(f.l); return typed(gapHead(f), [f.g[1], ...(key ? accepted(key) : [])], f.g[1]); },
  type: ({ w }) => typed([h('p.ask', null, 'Scrivilo in parmigiano'), h('h1.prompt.it', null, w.i)], accepted(w), w.p),
  tiles: ({ w }) => {
    const words = p => isSent(w) ? p.toLowerCase().replace(/[.,:?]/g, '').split(' ') : p.split(' ');
    const right = words(w.p), have = new Set(right.map(fold));
    const wrong = [...new Set(shuffle(isSent(w) ? sentPool : idiomPool).flatMap(o => words(o.p)))].filter(t => fold(t) && !have.has(fold(t))).slice(0, 3);
    const picked = [], slot = h('div.slot.tiles', { 'aria-label': 'La tua frase', role: 'group' }), check = h('button.btn', { disabled: true, onclick: () => {
      if (session.locked) return; bank.querySelectorAll('button').forEach(b => { b.disabled = true; });
      const got = picked.map(p => p.textContent).join(' '); check.disabled = true; answer(fold(got) === fold(w.p));
    } }, 'Verifica');
    const draw = () => { slot.replaceChildren(...picked.map((b, i) => h('button.tile', { 'aria-label': `Togli ${b.textContent}`, onclick: () => { if (session.locked) return; picked.splice(i, 1); b.disabled = false; draw(); } }, b.textContent))); check.disabled = !picked.length; };
    const bank = h('div.tiles', { style: 'margin-bottom:26px' }, shuffle([...right, ...wrong]).map(t => { const b = h('button.tile', { onclick: () => { picked.push(b); b.disabled = true; draw(); } }, t); return b; }));
    return h('div', null, h('p.ask', null, isSent(w) ? 'Componi la frase' : 'Componi il modo di dire'), h('h1.prompt.it', null, w.i), slot, bank, check);
  },
  match: ({ ws }) => {
    let sel = null, left = ws.length;
    const mk = (w, side) => { const b = h(`button.opt${side ? '' : '.pr'}`, { onclick: () => {
      if (session.locked) return;
      if (!sel || sel.side === side) { sel?.b.classList.remove('sel'); sel = sel?.b === b ? null : { b, w, side }; sel?.b.classList.add('sel'); return; }
      const o = sel; sel = null; o.b.classList.remove('sel');
      if (o.w === w) { [b, o.b].forEach(x => { x.disabled = true; x.classList.add('ok', 'gone'); }); if (!--left) answer(true); }
      else { [b, o.b].forEach(x => { x.classList.add('no'); setTimeout(() => x.classList.remove('no'), 500); }); }
    } }, side ? w.i : w.p); return b; };
    return h('div', null, h('p.ask', null, 'Abbina le coppie'), h('div.pairs', null, h('div', null, shuffle(ws).map(w => mk(w, 0))), h('div', null, shuffle(ws).map(w => mk(w, 1)))));
  },
};
document.addEventListener('keydown', e => {
  if (!session?.cur || session.locked || dlg.open || e.ctrlKey || e.metaKey || e.altKey || !['toIt', 'toPr', 'gap'].includes(session.cur.k)) return;
  if (/^[1-4]$/.test(e.key)) app.querySelectorAll('.opts .opt')[e.key - 1]?.click();
});
window.addEventListener('hashchange', route);

fetch('data.json').then(r => { if (!r.ok) throw Error(r.status); return r.json(); }).then(d => {
  D = d; W = new Map(d.items.map(w => [w.id, w]));
  const used = d.path.flatMap(s => s.units.flatMap(u => u.lessons.flat())).map(id => W.get(id));
  wordPool = used.filter(w => w.t < 4); idiomPool = used.filter(isIdiom); sentPool = used.filter(isSent);
  sentOf = new Map(); sentPool.forEach(f => f.l && sentOf.set(f.l, [...(sentOf.get(f.l) || []), f]));
  route();
}).catch(() => app.replaceChildren(h('h1', null, 'Vocabolario non disponibile'), h('p', null, 'Non riesco a scaricare i dati. Controlla la connessione e ricarica la pagina.'), h('button.btn', { onclick: () => location.reload() }, 'Ricarica')));
