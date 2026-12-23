const $ = (id) => document.getElementById(id);
let reels = [], openCode = '', videoUrl = '', seen = null, pending = null, lost = false;
const covers = new Map(); // code -> data URL

const call = connectTool({
  onSlow: () => drawWaiting($('run')),
  onRun(run) {
    drawRun($('run'), run, call);
    const now = `${run.state}${run.done}`;
    if (seen !== null && seen !== now) { clearTimeout(pending); pending = setTimeout(refresh, 300); }
    seen = now;
  },
  onLost(why) { lost = true; drawLost($('run'), why); },
});

const lookup = new IntersectionObserver((entries) => entries.filter((e) => e.isIntersecting).forEach(async ({ target }) => {
  lookup.unobserve(target);
  const { code } = target.dataset;
  try {
    if (!covers.has(code)) { const b = await call('thumb', { code }); if (b) covers.set(code, `data:image/jpeg;base64,${b}`); }
    if (covers.has(code)) target.src = covers.get(code);
  } catch { /* leave the plain cover */ }
}), { rootMargin: '300px' });

const state = (r) => (r.note ? '' : r.video ? 'No note yet' : 'Not downloaded yet');

function fill(select, all, counts) {
  const was = select.value;
  select.replaceChildren(new Option(all, ''), ...counts.map(([v, label, n]) => new Option(`${label} (${n})`, v)));
  select.value = counts.some(([v]) => v === was) ? was : '';
}

function tally(list) {
  const n = {};
  list.forEach((k) => { n[k] = (n[k] || 0) + 1; });
  return Object.entries(n).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

function draw() {
  const words = $('search').value.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = reels.filter((r) => (!$('from').value || r.home === $('from').value)
    && (!$('theme').value || r.theme === $('theme').value)
    && words.every((w) => r.haystack.includes(w)));
  $('count').textContent = shown.length === reels.length ? plural(reels.length, 'reel') : `${shown.length} of ${plural(reels.length, 'reel')}`;
  lookup.disconnect();
  $('grid').replaceChildren(...shown.map((r) => {
    const img = el('img', { className: 'cover', alt: '' });
    img.dataset.code = r.code;
    if (covers.has(r.code)) img.src = covers.get(r.code); else if (r.video) lookup.observe(img);
    const card = el('button', { className: 'card', onclick: () => show(r.code) }, img, el('b', { textContent: reelTitle(r) }),
      el('span', { textContent: [`@${r.user}`, state(r)].filter(Boolean).join(' · ') }));
    card.dataset.code = r.code;
    card.ariaCurrent = String(r.code === openCode);
    return card;
  }));
  $('empty').hidden = !!shown.length;
  $('empty').textContent = reels.length ? 'No reels match. Try fewer words or another filter.'
    : 'No reels yet. Open a saved folder on Instagram, then click this extension and choose Get reels.';
}

async function refresh() {
  reels = (await call('library')).flat();
  reels.forEach((r) => { r.haystack = [reelTitle(r), r.summary, r.user, r.theme, (r.topics || []).join(' '), r.search].join(' ').toLowerCase(); });
  fill($('from'), 'All folders', tally(reels.map((r) => r.home)).map(([f, n]) => [f, f, n]));
  fill($('theme'), 'All themes', tally(reels.map((r) => r.theme).filter(Boolean)).map(([t, n]) => [t, t, n]));
  draw();
}

function close() {
  openCode = '';
  history.replaceState(null, '', location.pathname);
  $('side').replaceChildren();
  $('side').hidden = true;
  document.body.classList.add('closed');
  URL.revokeObjectURL(videoUrl);
  document.querySelectorAll('.card').forEach((c) => { c.ariaCurrent = 'false'; });
}

async function show(code) {
  const r = reels.find((x) => x.code === code);
  if (!r) return;
  if (openCode) URL.revokeObjectURL(videoUrl);
  openCode = code;
  history.replaceState(null, '', `#${code}`);
  document.querySelectorAll('.card').forEach((c) => { c.ariaCurrent = String(c.dataset.code === code); });
  document.body.classList.remove('closed');
  const video = el('video', { controls: true, playsInline: true, loop: true, poster: covers.get(code) || '' });
  const note = el('p', { role: 'status', className: 'soft', hidden: true });
  const say = (text) => { note.hidden = false; note.textContent = text; };
  const day = r.taken_at ? new Date(r.taken_at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '';
  const obsidian = el('button', { className: 'go', textContent: 'Open in Obsidian', disabled: !r.note, onclick: () => call('open', { code }).catch((e) => say(e.message)) });
  const body = el('div', { className: 'soft', textContent: 'Loading…' });
  $('side').hidden = false;
  $('side').scrollTop = 0;
  $('side').replaceChildren(
    el('div', { className: 'row' }, obsidian, el('button', { textContent: 'Close', onclick: close })),
    r.video && video,
    el('div', {}, el('h2', { textContent: reelTitle(r) }), el('p', { className: 'soft' },
      el('a', { href: `https://www.instagram.com/reel/${code}/`, target: '_blank', rel: 'noreferrer', textContent: `@${r.user}` }),
      [day, r.plays != null && `${Intl.NumberFormat(undefined, { notation: 'compact' }).format(r.plays)} plays`, state(r)].filter(Boolean).map((x) => ` · ${x}`).join(''))),
    note, body);
  if (r.video) {
    call('video', { code }).then((parts) => {
      if (openCode !== code) return;
      videoUrl = URL.createObjectURL(new Blob(parts.map((p) => Uint8Array.from(atob(p), (c) => c.charCodeAt(0))), { type: 'video/mp4' }));
      video.src = videoUrl;
    }).catch((e) => say(`The video couldn’t be played: ${e.message}`));
  }
  try {
    const d = await call('details', { code });
    if (openCode !== code) return;
    const list = (title, xs) => xs?.length > 0 && el('section', {}, el('h3', { textContent: title }), el('ul', {}, xs.map((x) => el('li', { textContent: x }))));
    const text = (title, x) => x && el('section', {}, el('h3', { textContent: title }), el('p', { className: 'text', textContent: x }));
    const fold = (title, x) => x && el('details', {}, el('summary', { textContent: title }), el('p', { className: 'text', textContent: x }));
    const parts = [r.summary && el('p', { textContent: r.summary }), list('Ideas', d.ideas?.ideas), text('Hook', d.ideas?.hook), text('Format', d.ideas?.format), text('Use it', d.ideas?.reuse),
      r.topics?.length > 0 && el('div', { className: 'tags' }, r.topics.map((t) => el('button', { textContent: t.replace(/-/g, ' '), onclick: () => { $('search').value = t; draw(); } }))),
      fold('Caption', d.caption), fold(d.music ? 'Voice (may be song lyrics)' : 'Voice', d.voice.join('\n')), fold('On-screen text', d.screen.join('\n')), d.music && el('p', { className: 'soft', textContent: `Music: ${d.music}` })];
    body.replaceWith(...parts.filter(Boolean));
  } catch (e) { body.textContent = e.message; }
}

$('search').oninput = $('from').onchange = $('theme').onchange = draw;
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && openCode) close(); });
refresh().then(() => { if (location.hash) show(location.hash.slice(1)); }).catch((e) => { $('empty').hidden = lost; $('empty').textContent = e.message; });
