// The Instagram side, against made-up answers. Run: node --test tests/collector.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const code = readFileSync(new URL('../extension/collector.js', import.meta.url), 'utf8');
const reel = (c, extra = {}) => ({ media: { media_type: 2, code: c, user: { username: 'someone' }, caption: { text: 'hi' }, video_versions: [{ url: 'https://x.cdninstagram.com/a.mp4' }], ...extra } });
const json = (body, status = 200) => ({ ok: status < 400, status, json: async () => body });

function page(pathname, answer, { links = [], host = 'www.instagram.com', send } = {}) {
  const sent = [], asked = [];
  const doc = { querySelector: () => null, documentElement: { scrollHeight: 0 }, createElement: () => ({ click() { sent.push('download'); } }),
    querySelectorAll: (q) => (q.includes('/reel/') ? links : []).map((h) => ({ getAttribute: () => h })) };
  const ctx = { location: { hostname: host, pathname }, document: doc, URL: { createObjectURL: () => 'blob:', revokeObjectURL() {} }, Blob, console, BigInt, decodeURIComponent, encodeURIComponent,
    setTimeout: (f) => setTimeout(f, 0), fetch: async (u) => { asked.push(u); return answer(u, asked.length); }, scrollTo() {},
    chrome: { runtime: { id: 'x', sendMessage: async (m) => { sent.push(m.list); return send ? send() : { ok: true, data: { total: m.list.reels.length, new: m.list.reels.length } }; } } } };
  ctx.window = ctx;
  vm.runInNewContext(code, ctx);
  return { c: ctx.reelsCollector, sent, asked };
}

test('recognises each kind of page', () => {
  const kind = (p, o) => page(p, null, o).c.detect()?.kind;
  assert.equal(kind('/me/saved/japan-trip/123/'), 'folder');
  assert.equal(kind('/me/saved/all-posts/'), 'saved');
  assert.equal(kind('/reel/DhMP58bNX0q/'), 'single');
  assert.equal(kind('/someone/reels/'), 'profile');
  assert.equal(kind('/explore/'), undefined);
  assert.equal(kind('/reel/DhMP58bNX0q/', { host: 'notinstagram.com' }), undefined);
});

test('follows pages, skips photos and repeats, stops at the limit', async () => {
  const pages = [{ items: [reel('AAAAA1'), reel('AAAAA2'), reel('PHOTO1', { media_type: 1 })], more_available: true, next_max_id: 'n1' },
    { items: [reel('AAAAA2'), reel('AAAAA3'), reel('AAAAA4')], more_available: true, next_max_id: 'n2' }];
  const { c, sent, asked } = page('/me/saved/film/1/', (u, n) => json(pages[n - 1]));
  await c.start({ limit: 3 });
  assert.deepEqual(Array.from(sent[0].reels, (r) => r.code), ['AAAAA1', 'AAAAA2', 'AAAAA3']);
  assert.match(asked[1], /max_id=n1/);
  assert.equal(c.status.state, 'done');
});

test('a cursor that never moves does not loop forever', async () => {
  const { c, asked } = page('/me/saved/film/1/', () => json({ items: [reel('AAAAA1')], more_available: true, next_max_id: 'same' }));
  await c.start({ limit: 0 });
  assert.equal(asked.length, 2);
});

test('keeps what it has when Instagram says slow down', async () => {
  const { c, sent } = page('/me/saved/film/1/', (u, n) => (n === 1 ? json({ items: [reel('AAAAA1')], more_available: true, next_max_id: 'a' }) : json({}, 429)));
  await c.start({ limit: 0 });
  assert.equal(sent[0].reels.length, 1);
  assert.equal(sent[0].complete, false);
  assert.match(c.status.message, /slow down/);
});

test('says so when Instagram changes its answers', async () => {
  const { c, sent } = page('/me/saved/film/1/', () => json({ data: {} }));
  await c.start();
  assert.equal(c.status.state, 'error');
  assert.match(c.status.message, /needs an update/);
  assert.equal(sent.length, 0);
});

test('a deleted reel on a profile is skipped', async () => {
  const { c, sent } = page('/someone/reels/', (u, n) => (n === 1 ? json({}, 404) : json({ items: [reel('AAAAA2').media] })), { links: ['/reel/AAAAA1/', '/reel/AAAAA2/'] });
  await c.start({ limit: 0 });
  assert.deepEqual(Array.from(sent[0].reels, (r) => r.code), ['AAAAA2']);
});

test('a private reel with a long code is looked up by its first 11 characters', async () => {
  const long = page('/reel/DhMP58bNX0qAAAAAAAAAAAAAAAAAAAAAAAAAAA/', () => json({ items: [] }));
  const short = page('/reel/DhMP58bNX0q/', () => json({ items: [] }));
  await long.c.start(); await short.c.start();
  assert.equal(long.asked[0], short.asked[0]);
});

test('falls back to Downloads and gives the reason', async () => {
  const { c, sent } = page('/me/saved/film/1/', () => json({ items: [reel('AAAAA1')] }), { send: () => ({ ok: false, error: 'host not found' }) });
  await c.start();
  assert.equal(sent.at(-1), 'download');
  assert.match(c.status.message, /host not found.*Downloads/);
});
