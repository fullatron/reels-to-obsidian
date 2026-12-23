const $ = (id) => document.getElementById(id);
let tabId, page = null, run = null;

// Without injectImmediately the browser waits until the whole page has loaded, and Instagram takes seconds.
const inPage = async (func, ...args) => {
  const [r] = await chrome.scripting.executeScript({ target: { tabId }, func, args, injectImmediately: true });
  return r.result;
};

// One message at a time: the run's own progress says more than "being turned into notes now".
function showStatus() {
  const collecting = page?.state === 'running', making = run?.state === 'running';
  let text = page && page.state !== 'idle' ? page.message : '';
  if (page?.state === 'done' && /being turned into notes/.test(text)) text = '';
  if (making && !collecting && page?.state !== 'error') text = '';
  if (!text && !making && run?.state === 'done' && run.done && !run.failed.length && Date.now() / 1000 - run.finished < 600) text = `Done. ${plural(run.done, 'note')} added to Obsidian.`;
  $('status').hidden = !text;
  $('status').textContent = text;
  $('go').textContent = collecting ? 'Stop collecting' : 'Get reels';
  $('go').classList.toggle('quiet', collecting || making);
  $('limit').disabled = collecting;
}

async function showCount() {
  const { count } = await call('settings');
  $('all').hidden = !count;
  $('all').textContent = count === 1 ? 'See your reel' : `See all ${count} reels`;
}

let lastDone = null, lost = false;
const call = connectTool({
  onSlow: () => drawWaiting($('run')),
  onRun(now) {
    run = now;
    drawRun($('run'), run, call);
    showStatus();
    if (lastDone !== null && lastDone !== `${run.state}${run.done}`) showCount().catch(() => {});
    lastDone = `${run.state}${run.done}`;
  },
  onLost(why) { lost = true; drawLost($('run'), why); },
});
$('all').onclick = () => chrome.tabs.create({ url: 'library.html' });
$('visit').onclick = () => chrome.tabs.create({ url: 'https://www.instagram.com/' });

// How many to get is remembered by the browser. The settings are in config.json, which only the tool can write.
document.querySelector(`#limit [value="${localStorage.getItem('limit') || 25}"]`).checked = true;
$('limit').onchange = (e) => localStorage.setItem('limit', e.target.value);

function drawSettings(s) {
  $('set-ideas').checked = s.ideas;
  $('set-model').replaceChildren(...s.models.map(([id, label]) => new Option(label, id, false, id === s.ideas_model)));
  $('model-row').hidden = !s.ideas;
  $('set-where').textContent = `${s.notes}. To choose another vault, run ./reels setup in Terminal.`;
}
function flip(open) {
  $('settings').hidden = $('back').hidden = !open;
  $('home').hidden = $('gear').hidden = open;
  $('bar-title').textContent = open ? 'Settings' : 'Reels to Obsidian';
  (open ? $('back') : $('gear')).focus({ focusVisible: false });
}
// Follows a collection for as long as it is going.
async function poll() {
  page = await inPage(() => globalThis.reelsCollector.status).catch(() => null);
  showStatus();
  if (page?.state === 'running') setTimeout(poll, 700);
}
const say = (text) => { $('set-said').textContent = text; };
$('gear').onclick = () => {
  say('Changes apply to the next run.');
  flip(true);
  for (const id of ['set-ideas', 'set-model']) $(id).disabled = true; // until the tool has said what they are
  call('settings').then((s) => { drawSettings(s); for (const id of ['set-ideas', 'set-model']) $(id).disabled = false; }).catch((e) => say(`These settings can’t be read: ${e.message}`));
};
$('back').onclick = () => flip(false);
$('settings').onsubmit = (e) => e.preventDefault();
$('set-ideas').onchange = $('set-model').onchange = async () => {
  try { drawSettings(await call('settings', { set: { ideas: $('set-ideas').checked, ideas_model: $('set-model').value } })); say('Saved. This applies to the next run.'); }
  catch (e) { say(`That wasn’t saved: ${e.message}`); }
};
showCount().catch((e) => { // for example, settings that can't be read
  if (lost) return;
  $('run').hidden = false;
  $('run').replaceChildren(el('strong', { textContent: 'The reels tool needs attention' }), el('p', { textContent: e.message }));
});

(async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  tabId = tab.id;
  // The pop-up starts out saying what to do. Some pages, like Edge's new tab, never answer, so only Instagram is asked.
  if (tab.url && !/^https:\/\/([\w-]+\.)?instagram\.com\//.test(tab.url)) return;
  const welcome = [$('title').textContent, $('hint').textContent];
  if (tab.url) {
    $('visit').hidden = true;
    $('title').textContent = 'Reading this page…';
    $('hint').textContent = 'If this stays, refresh the Instagram page and click this icon again.';
  }
  const ready = (async () => {
    await chrome.scripting.executeScript({ target: { tabId }, files: ['collector.js'], injectImmediately: true });
    return inPage(() => globalThis.reelsCollector.detect());
  })().catch(() => null); // not a page the extension can run on
  // The address alone names a saved folder, so there is no need to wait for the page.
  const folder = tab.url && new URL(tab.url).pathname.match(/^\/[^/]+\/saved\/([^/]+)\/\d+\/?$/);
  const source = folder ? { kind: 'folder', name: decodeURIComponent(folder[1]) } : await ready;

  if (!source) {
    [$('title').textContent, $('hint').textContent] = welcome;
    if (tab.url) $('title').textContent = 'No reels on this page';
    $('visit').hidden = !!tab.url;
    return;
  }
  $('visit').hidden = true;
  $('title').textContent = source.name || source.label;
  if (source.kind === 'posted') {
    $('hint').textContent = 'These are left out of Obsidian. Open a saved folder to collect reels.';
    return;
  }
  $('hint').textContent = source.name ? 'Saved folder on Instagram' : 'Reels that already have a note are skipped.';
  if (source.name) call('settings', { folder: source.name }).then((s) => { $('hint').textContent = `Goes to ${s.home} in Obsidian. Reels you already have are skipped.`; }).catch(() => {});
  $('controls').hidden = false;
  if (source.kind === 'single') $('limit').hidden = true;

  $('go').onclick = async () => {
    if (!await ready) {
      page = { state: 'error', message: 'This page isn’t answering. Refresh it, then click this icon again.' };
      return showStatus();
    }
    await inPage((limit) => {
      const c = globalThis.reelsCollector;
      if (c.status.state === 'running') c.stop(); else c.start({ limit });
    }, Number(document.querySelector('#limit :checked').value));
    if (page?.state !== 'running') poll();
  };
  if (!await ready) return;
  poll();
})();
