// Runs inside an instagram.com tab, using the login that tab already has.
// It only reads. The list goes straight to the reels tool on your Mac. If the tool isn't connected, it is
// saved to Downloads instead, where `./reels` picks it up.
// The extension popup injects this file, and Claude in Chrome can run the same file directly.
(() => {
  const VERSION = 4; // an updated extension must replace the copy an open tab already has
  if (globalThis.reelsCollector?.version === VERSION) return;

  const HEADERS = { 'x-ig-app-id': '936619743392459', 'x-requested-with': 'XMLHttpRequest' };
  const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
  const status = { state: 'idle', message: '', count: 0 };
  let stopped = false;

  const pause = (ms) => new Promise((r) => setTimeout(r, ms + Math.random() * ms * 0.6));
  // Reels from private accounts have a longer code. Only the first 11 characters are the number.
  const mediaId = (code) => [...code.slice(0, 11)].reduce((n, ch) => n * 64n + BigInt(ALPHABET.indexOf(ch)), 0n).toString();

  function detect() {
    if (!/(^|\.)instagram\.com$/.test(location.hostname)) return null;
    const parts = location.pathname.split('/').filter(Boolean);
    const reel = location.pathname.match(/\/(?:reel|reels|p)\/([\w-]{5,})\/?/);
    if (reel) return { kind: 'single', code: reel[1], label: 'This reel' };
    if (parts[1] === 'saved') {
      if (/^\d+$/.test(parts[3] || '')) {
        const name = decodeURIComponent(parts[2]);
        return { kind: 'folder', id: parts[3], name, label: `Saved folder “${name}”` };
      }
      return { kind: 'saved', label: 'Everything you saved' };
    }
    const reserved = ['explore', 'direct', 'accounts', 'reels', 'stories', 'p', 'reel'];
    if (parts.length && !reserved.includes(parts[0]) && (parts.length === 1 || parts[1] === 'reels')) {
      const own = !!document.querySelector('main a[href*="/accounts/edit"]')
        || /edit profile/i.test(document.querySelector('main')?.innerText || '');
      return { kind: own ? 'posted' : 'profile', user: parts[0], label: own ? 'Reels you posted' : `Reels by @${parts[0]}` };
    }
    return null;
  }

  async function getJson(url) {
    let r;
    try { r = await fetch(url, { credentials: 'include', headers: HEADERS }); } catch { throw new Error('Instagram couldn’t be reached. Check your connection and try again.'); }
    if (!r.ok) {
      throw Object.assign(new Error({
        429: 'Instagram asked us to slow down. Wait at least an hour before trying again.',
        401: 'Instagram says you’re not logged in. Log in, reload this page and try again.',
        403: 'Instagram refused. Reload this page and check that you’re logged in. If it keeps happening, wait a day.',
      }[r.status] || `Instagram answered with error ${r.status}. Reload this page and try again.`), { status: r.status });
    }
    try { return await r.json(); } catch { throw new Error('Instagram sent a page instead of data. Check that you’re logged in, then reload this page.'); }
  }

  // Say so when the answer has a new shape, instead of claiming there are no reels.
  function itemsOf(page) {
    if (!Array.isArray(page?.items)) throw new Error('Instagram changed how it sends reels, so this tool needs an update. See docs/how-it-works.md in the project.');
    return page.items;
  }

  // Works for reels only: photos and carousels return null.
  function toReel(m) {
    if (!m || m.media_type !== 2 || !m.video_versions?.length) return null;
    const audio = m.clips_metadata;
    return {
      code: m.code,
      user: m.user?.username || '',
      name: m.user?.full_name || '',
      caption: m.caption?.text || '',
      taken_at: m.taken_at || null,
      duration: m.video_duration || null,
      location: m.location?.name || null,
      music: audio?.music_info?.music_asset_info
        ? `${audio.music_info.music_asset_info.title} · ${audio.music_info.music_asset_info.display_artist}` : null,
      plays: m.play_count ?? m.ig_play_count ?? null,
      likes: m.like_and_view_counts_disabled ? null : m.like_count ?? null,
      comments: m.comment_count ?? null,
      folder_ids: (m.saved_collection_ids || []).map(String),
      video_url: m.video_versions[0].url,
    };
  }

  async function fromFeed(url, limit, out) {
    let cursor = '';
    const seen = new Set();
    do {
      const page = await getJson(url + (cursor ? `?max_id=${encodeURIComponent(cursor)}` : ''));
      for (const item of itemsOf(page)) {
        const reel = toReel(item.media || item);
        if (reel && !seen.has(reel.code) && (!limit || out.length < limit)) { seen.add(reel.code); out.push(reel); }
      }
      progress(out.length);
      cursor = page.more_available && page.next_max_id !== cursor ? page.next_max_id : '';
      if (cursor) await pause(1000);
    } while (cursor && !stopped && (!limit || out.length < limit));
  }

  // Instagram has no simple feed for a profile, so scroll its Reels tab and look each one up.
  async function fromProfile(limit, out) {
    const codes = new Set();
    let still = 0;
    while (!stopped && still < 5 && (!limit || codes.size < limit)) {
      const before = codes.size;
      document.querySelectorAll('main a[href*="/reel/"]').forEach((a) => codes.add(a.getAttribute('href').match(/\/reel\/([\w-]+)/)[1]));
      status.message = `Found ${codes.size} reels on the page…`;
      still = codes.size === before ? still + 1 : 0;
      window.scrollTo(0, document.documentElement.scrollHeight);
      await pause(900);
    }
    const list = [...codes].slice(0, limit || undefined);
    for (const code of list) {
      if (stopped) break;
      // One deleted reel must not end the list. Anything else would fail for every reel.
      await fromCode(code, out).catch((e) => { if (![400, 404].includes(e.status)) throw e; });
      progress(out.length, list.length);
      await pause(900);
    }
  }

  async function fromCode(code, out) {
    const reel = toReel(itemsOf(await getJson(`/api/v1/media/${mediaId(code)}/info/`))[0]);
    if (reel) out.push(reel);
  }

  function progress(n, total) {
    status.count = n;
    status.message = total ? `Collected ${n} of ${total} reels…` : `Collected ${n} reels…`;
  }

  function folderNames() {
    const names = {};
    document.querySelectorAll('a[href*="/saved/"]').forEach((a) => {
      const m = a.getAttribute('href').match(/\/saved\/([^/]+)\/(\d+)/);
      if (m) names[m[2]] = decodeURIComponent(m[1]);
    });
    return names;
  }

  async function deliver(source, reels, complete) {
    const data = { version: 1, source, folder_names: folderNames(), collected_at: new Date().toISOString(), complete, reels };
    let why = 'The extension was updated. Reload this page.';
    if (globalThis.chrome?.runtime?.id) {
      const res = await chrome.runtime.sendMessage({ type: 'list', list: data }).catch((e) => ({ error: e.message }));
      why = res?.error || 'The reels tool didn’t answer.';
      if (res?.ok) {
        const { total, new: fresh } = res.data;
        return `Found ${total} ${total === 1 ? 'reel' : 'reels'}. ${fresh ? `${fresh} new, being turned into notes now.` : 'All of them already have notes.'}`;
      }
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: 'application/json' }));
    a.download = `instagram-reels-${source.kind}-${new Date().toISOString().replace(/[:.]/g, '-')}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    return `The list couldn’t go straight to the reels tool (${why}), so it’s in your Downloads. Run ./reels in Terminal to make the notes.`;
  }

  async function start({ limit = 25 } = {}) {
    if (status.state === 'running') return;
    const source = detect();
    if (!source) { Object.assign(status, { state: 'error', message: 'This page has no reels to collect.' }); return; }
    if (source.kind === 'posted') { Object.assign(status, { state: 'error', message: 'Reels you posted are left out.' }); return; }
    if (source.kind === 'profile' && !location.pathname.includes('/reels')) {
      Object.assign(status, { state: 'error', message: 'Open the Reels tab on this profile first.' });
      return;
    }
    stopped = false;
    Object.assign(status, { state: 'running', message: 'Starting…', count: 0 });
    const reels = [];
    let problem = '';
    try {
      if (source.kind === 'single') await fromCode(source.code, reels);
      else if (source.kind === 'folder') await fromFeed(`/api/v1/feed/collection/${source.id}/posts/`, limit, reels);
      else if (source.kind === 'saved') await fromFeed('/api/v1/feed/saved/posts/', limit, reels);
      else await fromProfile(limit, reels);
    } catch (e) { problem = e.message; }
    const result = reels.length ? await deliver(source, reels, !problem && !stopped) : 'No reels found here.';
    status.count = reels.length;
    status.state = problem ? 'error' : 'done';
    status.message = [problem, result].filter(Boolean).join(' ');
  }

  globalThis.reelsCollector = { version: VERSION, detect, start, stop: () => { stopped = true; }, status };
})();
