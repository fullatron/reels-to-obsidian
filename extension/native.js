// One connection from an extension page to the reels tool on your Mac.
function connectTool({ onRun, onLost, onSlow }) {
  const port = chrome.runtime.connectNative('com.reels_to_obsidian.host');
  const waiting = new Map();
  let next = 1;
  port.onMessage.addListener((m) => {
    if (m.run) return onRun?.(m.run);
    const w = waiting.get(m.id);
    if (!w) return;
    if ('part' in m) return void w.parts.push(m.part);
    waiting.delete(m.id);
    if (m.ok) w.resolve(m.data ?? w.parts); else w.reject(new Error(m.error));
  });
  port.onDisconnect.addListener(() => {
    const why = chrome.runtime.lastError?.message || 'The reels tool stopped.';
    waiting.forEach((w) => w.reject(new Error(why)));
    waiting.clear();
    onLost?.(why);
  });
  const call = (cmd, args = {}) => new Promise((resolve, reject) => {
    const id = next++;
    waiting.set(id, { resolve, reject, parts: [] });
    // After a lost connection nothing will ever answer.
    try { port.postMessage({ ...args, id, cmd }); } catch (e) { waiting.delete(id); reject(e); }
    if (['library', 'settings'].includes(cmd) && onSlow) setTimeout(() => waiting.has(id) && onSlow(), 3000);
  });
  if (onRun) call('watch', { version: chrome.runtime.getManifest().version }).catch(() => {});
  return call;
}

// Build an element. Text always goes in as text, because captions come from strangers.
function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids.flat().filter((k) => k != null && k !== false));
  return e;
}

const reelTitle = (r) => r.title || r.first_line || `Reel by @${r.user}`;
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

// Why the connection failed, in words that say what to do. The browser's own message goes underneath.
function drawLost(box, why) {
  const steps = /forbidden/i.test(why) ? ['This copy of the extension has an ID the reels tool doesn’t know. In Terminal, in the project folder, run:', `./reels connect --extension-id ${chrome.runtime.id}`]
    : /not found/i.test(why) ? ['Setup hasn’t been done for this browser. In Terminal, in the project folder, run:', './reels setup']
      : ['The reels tool stopped. If you moved the project folder, run ./reels setup there. Otherwise, to see what’s wrong, run:', './reels doctor'];
  box.hidden = false;
  box.replaceChildren(el('strong', { textContent: 'Not connected to your Mac' }), el('p', { textContent: steps[0] }), el('code', { textContent: steps[1] }),
    el('p', { textContent: 'Then open this again.' }), el('p', { className: 'soft', textContent: `Browser’s message: ${why}` }));
}

// The progress block shared by the pop-up and the library.
function drawRun(box, run, call) {
  box.replaceChildren();
  const failed = run.failed || [];
  const going = run.state === 'running';
  box.hidden = !going && !run.error && !failed.length && !['stopped', 'interrupted'].includes(run.state);
  if (box.hidden) return;
  const act = (label, cmd) => {
    const b = el('button', { type: 'button', className: cmd === 'stop' ? 'link' : '', textContent: label });
    b.onclick = () => { b.disabled = true; if (cmd === 'stop') b.textContent = 'Stopping…'; call(cmd).catch(() => { b.disabled = false; }); };
    return b;
  };
  if (going) {
    const steps = Object.values(run.active);
    // Everything is downloaded before any reel is finished, so a bar would sit at zero and look stuck.
    const fetching = !run.done && steps.every((s) => s.step === 'Downloading');
    const bar = el('progress', { max: run.total || 1, ariaLabel: fetching ? 'Downloading' : 'Reels done' });
    if (!fetching) bar.value = run.done;
    const names = steps.map((s) => `@${s.user}`);
    const now = fetching ? (names.length > 2 ? `${names.slice(0, 2).join(', ')} and ${names.length - 2} more` : names.join(', '))
      : steps.map((s) => `${s.step}: @${s.user}`).join('\n');
    box.append(
      el('div', { className: 'row' }, el('strong', { textContent: fetching ? `Downloading ${plural(run.total, 'reel')}` : `${run.done} of ${plural(run.total, 'reel')} done` }), act('Stop', 'stop')),
      bar, el('p', { className: 'now', textContent: now || 'Starting…' }));
  } else {
    const text = run.state === 'done' ? `${plural(failed.length, 'reel')} didn’t finish`
      : `Stopped at ${run.done} of ${plural(run.total, 'reel')}`;
    box.append(el('div', { className: 'row' }, el('strong', { textContent: text }), act(failed.length && run.state === 'done' ? 'Try again' : 'Continue', 'run')));
  }
  if (run.error) box.append(el('p', { textContent: run.error }));
  if (!failed.length) return;
  const same = new Map(); // one cause often stops many reels: say it once
  failed.forEach((f) => same.set(f.error, [...(same.get(f.error) || []), `@${f.user}`]));
  box.append(el('details', { open: same.size === 1 }, el('summary', { textContent: `What went wrong (${failed.length})` }),
    el('ul', {}, [...same].map(([error, users]) => el('li', { textContent: `${users.slice(0, 3).join(', ')}${users.length > 3 ? ` and ${users.length - 3} more` : ''}: ${error}` })))));
}

// The first time, macOS holds the tool until the person answers its question.
function drawWaiting(box) {
  box.hidden = false;
  box.replaceChildren(el('strong', { textContent: 'Waiting for your Mac' }),
    el('p', { textContent: 'If macOS asks whether “Reels to Obsidian” can access a folder, choose Allow. That is where your notes and reels are kept.' }));
}
