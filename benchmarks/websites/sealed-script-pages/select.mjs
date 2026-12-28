// Selects the sealed script pages: select.mjs [--more N | --second-pass | --counts | --pack OUT [STRIKES.tsv]]
import {chromium} from 'playwright';
import {parse} from 'parse5';
import robotsParser from 'robots-parser';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const HERE = import.meta.dirname, C = JSON.parse(fs.readFileSync(`${HERE}/rules.json`)), L = C.limits;
const FIRST = `${HERE}/first.jsonl`, SECOND = `${HERE}/second.jsonl`, PAGES = `${HERE}/pages`, PAGE_JS = fs.readFileSync(`${HERE}/page.js`, 'utf8');
const AGENT = 'Mozilla/5.0 (compatible; page-survey)', WORKERS = 24, BROWSERS = 4;
const SURPLUS = {sealed: {pages: 78, class: 26, site_type: 10, not_english: 16}, reserve: {pages: 20, class: 8, site_type: 4, not_english: 4}};
const sha = data => createHash('sha256').update(data).digest('hex'), sleep = ms => new Promise(r => setTimeout(r, ms));
const paused = () => fs.existsSync(`${HERE}/pause`);  // Create this file to stop after the running pages; the same command continues.
const say = text => console.log(new Date().toISOString(), text);
const rows = file => fs.existsSync(file) ? fs.readFileSync(file, 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l)) : [];
class Reject extends Error { constructor(rule, why) { super(why); this.rule = rule; } }

// Words: two characters of a script without spaces count as one word.
const DENSE = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Thai}\p{Script=Lao}\p{Script=Khmer}\p{Script=Myanmar}]/gu;
const words = t => { const dense = (t.match(DENSE) || []).length; return (t.replace(DENSE, ' ').match(/[\p{L}\p{N}_]+/gu) || []).length + Math.floor(dense / 2); };
const plain = t => t.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

function order() {
  const csv = fs.readFileSync(`${HERE}/tranco/${C.tranco.id}.csv`);
  if (sha(csv) !== C.tranco.csv_sha256) throw new Error('wrong Tranco list');
  const known = fs.readFileSync(`${HERE}/known-hosts.txt`);
  if (sha(known) !== C.known_hosts.sha256) throw new Error('wrong list of known hosts');
  const {randomness} = JSON.parse(fs.readFileSync(`${HERE}/round.json`));
  const names = known.toString().trim().split('\n'), exact = new Set(names), parents = new Set();
  for (const n of names) { const p = n.split('.'); for (let i = 0; i < p.length - 1; i++) parents.add(p.slice(i).join('.')); }
  const isKnown = h => { const p = h.split('.'); return parents.has(h) || p.some((_, i) => i < p.length - 1 && exact.has(p.slice(i).join('.'))); };
  const hosts = csv.toString().split('\n').slice(0, C.tranco.ranks).map(l => l.trim().split(',')[1]);
  const drawn = hosts.map(h => [sha(`${randomness}:${h}`), h]).sort((a, b) => a[0] < b[0] ? -1 : 1).map(x => x[1]);
  return {drawn, isKnown};
}

const sameSite = (url, host) => { const u = new URL(url), h = u.hostname.toLowerCase(); return u.protocol === 'https:' && (h === host || h === `www.${host}`); };

async function get(url) {
  const stop = AbortSignal.timeout(20000);
  const r = await fetch(url, {headers: {'user-agent': AGENT, accept: 'text/html,*/*;q=0.8'}, signal: stop});
  const parts = []; let size = 0;
  for await (const part of r.body || []) { size += part.length; if (size > L.html_bytes) { return {status: r.status, url: r.url, big: true}; } parts.push(part); }
  return {status: r.status, url: r.url, type: r.headers.get('content-type') || '', body: Buffer.concat(parts)};
}

async function robots(origin) {
  let r;
  try { r = await get(`${origin}/robots.txt`); } catch { throw new Reject('2 no answer', 'robots.txt'); }
  if (C.robots_refusal_statuses.includes(r.status) || r.status >= 500) throw new Reject('2 robots', `status ${r.status}`);
  const rule = robotsParser(`${origin}/robots.txt`, r.status === 200 && !r.big ? r.body.toString() : '');
  const delay = rule.getCrawlDelay('*') || 0;
  return {allows: u => rule.isAllowed(u, '*') !== false, pause: Math.max(1, delay) * 1000};
}

function decode(page) {
  const head = page.body.subarray(0, 4096).toString('latin1');
  const label = /charset=["']?([\w-]+)/i.exec(page.type)?.[1] || /<meta[^>]+charset=["']?([\w-]+)/i.exec(head)?.[1] || 'utf-8';
  try { return new TextDecoder(label).decode(page.body); } catch { return page.body.toString(); }
}

function shell(html) {
  let text = '', scripts = 0; const stack = [parse(html)];
  while (stack.length) {
    const n = stack.pop();
    if (n.nodeName === 'script') scripts++;
    if (['script', 'style', 'noscript', 'template', 'head'].includes(n.nodeName)) { scripts += n.nodeName === 'head' ? (n.childNodes || []).filter(k => k.nodeName === 'script').length : 0; continue; }
    if (n.nodeName === '#text') text = `${n.value} ${text}`;
    stack.push(...(n.childNodes || []));
  }
  return {words: words(text), scripts};
}

// Everything the raw HTML says: its text and the data inside its scripts, with escapes resolved.
function rawText(html) {
  const loose = html.replace(/\\u([0-9a-f]{4})/gi, (_, x) => String.fromCharCode(parseInt(x, 16))).replace(/\\[nrt]/g, ' ').replace(/\\(.)/g, '$1');
  const entity = t => t.replace(/&#x([0-9a-f]+);/gi, (m, x) => parseInt(x, 16) < 0x110000 ? String.fromCodePoint(parseInt(x, 16)) : m).replace(/&#(\d+);/g, (m, x) => +x < 0x110000 ? String.fromCodePoint(+x) : m)
    .replace(/&amp;/g, '&').replace(/&(nbsp|quot|apos|lt|gt|[lr][sd]quo|ndash|mdash);/g, ' ');
  return plain(entity(loose).replace(/<[^>]*>/g, ' ')) + ' ' + plain(entity(loose));
}

async function plainPage(url, host) {
  let page;
  try { page = await get(url); } catch { throw new Reject('2 no answer', 'page'); }
  if (!sameSite(page.url, host)) throw new Reject('2 other site', 'redirect');
  if (page.big) throw new Reject('2 not html', 'size');
  if (page.status !== 200) throw new Reject('2 status', `${page.status}`);
  if (!/html/i.test(page.type)) throw new Reject('2 not html', page.type.slice(0, 40));
  const html = decode(page), s = shell(html);
  if (new RegExp(C.check_page, 'i').test(html)) throw new Reject('2 check page', 'raw HTML');
  if (s.words > L.raw_words) throw new Reject('3 has words', `${s.words}`);
  if (!s.scripts) throw new Reject('3 no script', '');
  return {url: page.url, html, body: page.body, raw_words: s.words};
}

async function adult(host) {
  const r = await fetch(`https://family.cloudflare-dns.com/dns-query?name=${host}&type=A`, {headers: {accept: 'application/dns-json'}, signal: AbortSignal.timeout(15000)});
  return ((await r.json()).Answer || []).some(a => a.data === '0.0.0.0');
}

let free = BROWSERS; const queue = [];
const take = async () => { if (free > 0) free--; else await new Promise(r => queue.push(r)); };
const give = () => { const next = queue.shift(); if (next) next(); else free++; };

async function visit(browser, url, host, har) {
  await take();
  let context;
  try {
    context = await browser.newContext({viewport: {width: C.browser.viewport[0], height: C.browser.viewport[1]}, locale: C.browser.locale, timezoneId: C.browser.timezone,
      serviceWorkers: 'block', acceptDownloads: false, ...(har ? {recordHar: {path: har, content: 'attach', mode: 'full'}} : {})});
    const page = await context.newPage();
    page.on('dialog', d => d.dismiss().catch(() => {}));
    let status = 0;
    const work = (async () => {
      const answer = await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 45000});
      status = answer ? answer.status() : 0;
      let last = -1, still = 0;
      for (const end = Date.now() + 30000; Date.now() < end && still < 4;) {
        await sleep(1000);
        const size = await page.evaluate(() => document.body ? document.body.innerText.length : 0).catch(() => -1);
        still = size === last && size > 200 ? still + 1 : 0; last = size;
      }
      return page.evaluate(`(${PAGE_JS})(${JSON.stringify({areas: C.excluded_areas, consent: C.consent_area})})`);
    })();
    work.catch(() => {});
    const seen = await Promise.race([work, sleep(110000).then(() => { throw new Error('page time'); })]);
    const now = page.url();
    await Promise.race([context.close(), sleep(60000).then(() => { throw new Error('close time'); })]); context = null;
    return {...seen, status, url: now, text: seen.lines.map(l => l.t).join('\n')};
  } catch (error) { throw new Reject('2 browser failed', String(error.message).split('\n')[0].slice(0, 80)); }
  finally { if (context) await Promise.race([context.close().catch(() => {}), sleep(10000)]); give(); }
}

function check(seen, host) {
  if (!seen.url.startsWith('https:') || !sameSite(seen.url, host)) throw new Reject('2 other site', 'browser');
  if (seen.status !== 200) throw new Reject('2 status', `browser ${seen.status}`);
  if (seen.password || new RegExp(C.login_path, 'i').test(new URL(seen.url).pathname)) throw new Reject('2 login', '');
  if (words(seen.text) < 400 && new RegExp(C.check_page, 'i').test(`${seen.title}\n${seen.text}`)) throw new Reject('2 check page', 'browser');
  if (new RegExp(C.adult, 'i').test(`${host} ${seen.title} ${seen.description} ${seen.text.slice(0, 5000)}`)) throw new Reject('2 adult', 'pattern');
}

const candidates = (lines, raw) => { const done = new Set(); return lines.filter(l => { const n = words(l.t), p = plain(l.t); if (l.skip || n < L.line_words[0] || n > L.line_words[1] || done.has(p) || raw.includes(p)) return false; done.add(p); return true; }).map(l => l.t); };

function facts(lines) {
  const left = lines.map((t, i) => ({t, at: i / Math.max(1, lines.length - 1)}));
  return L.positions.map(p => { let best = 0; left.forEach((x, i) => { if (Math.abs(x.at - p) < Math.abs(left[best].at - p) - 1e-12) best = i; }); return left.splice(best, 1)[0]; }).sort((a, b) => a.at - b.at).map(x => x.t);
}

function siteType(seen) {
  const text = `${seen.title}\n${seen.description}\n${seen.text}`; let best = 'other', most = 0;
  for (const [name, pattern] of Object.entries(C.site_types)) { const n = (text.match(new RegExp(pattern, 'giu')) || []).length; if (n > most) { most = n; best = name; } }
  return best;
}

function english(text) {
  const all = words(text), hits = (text.toLowerCase().match(/[\p{L}\p{N}_]+/gu) || []).filter(w => C.english_words.includes(w)).length;
  return hits / Math.max(1, all) >= C.english_share;
}

async function examine(browser, index, host, isKnown) {
  if (isKnown(host)) throw new Reject('1 known', '');
  let origin = `https://${host}`, rule;
  try { rule = await robots(origin); } catch (e) { if (e.rule !== '2 no answer') throw e; origin = `https://www.${host}`; rule = await robots(origin); }
  if (!rule.allows(`${origin}/`)) throw new Reject('2 robots', 'start page');
  await sleep(rule.pause);
  const start = await plainPage(`${origin}/`, host);
  const real = new URL(start.url).origin;
  if (real !== origin) { await sleep(rule.pause); rule = await robots(real); if (!rule.allows(start.url)) throw new Reject('2 robots', 'start page'); }
  if (await adult(host)) throw new Reject('2 adult', 'filter');
  const folder = `${PAGES}/${String(index).padStart(6, '0')}`;
  fs.rmSync(folder, {recursive: true, force: true}); fs.mkdirSync(folder, {recursive: true});
  try {
    await sleep(rule.pause);
    const first = await visit(browser, start.url, host, `${folder}/start.zip`); check(first, host);
    const base = new URL(first.url), tried = new Set(); let raw = null, seen = null, har = '';
    for (const link of first.links) {
      let u; try { u = new URL(link); } catch { continue; }
      u.hash = '';
      if (u.protocol !== 'https:' || u.hostname !== base.hostname || u.pathname.split('/').filter(Boolean).length < 2 || tried.has(u.href)) continue;
      if (tried.size === L.links) break;
      tried.add(u.href);
      if (!rule.allows(u.href)) continue;
      try {
        await sleep(rule.pause);
        const page = await plainPage(u.href, host); await sleep(rule.pause);
        const shown = await visit(browser, page.url, host, `${folder}/link.zip`); check(shown, host);
        if (words(shown.text) < L.browser_words) continue;
        raw = page; seen = shown; har = 'link.zip'; break;
      } catch (e) { if (!(e instanceof Reject)) throw e; }
    }
    if (!seen) { if (words(first.text) < L.browser_words) throw new Reject('3 few words in browser', `${words(first.text)}`); raw = start; seen = first; har = 'start.zip'; }
    const lines = candidates(seen.lines, rawText(raw.html));
    if (lines.length < L.facts) throw new Reject('5 few candidate lines', `${lines.length}`);
    fs.renameSync(`${folder}/${har}`, `${folder}/recording.har.zip`);
    for (const f of ['start.zip', 'link.zip']) fs.rmSync(`${folder}/${f}`, {force: true});
    fs.writeFileSync(`${folder}/raw.html`, raw.body); fs.writeFileSync(`${folder}/first.txt`, seen.text);
    fs.writeFileSync(`${folder}/first-lines.json`, JSON.stringify(lines));
    return {url: raw.url, class: seen.cls, site_type: siteType(seen), english: english(seen.text), lang: seen.lang, raw_words: raw.raw_words,
      browser_words: words(seen.text), lines: lines.length, page: har === 'link.zip' ? 'link' : 'start', at: new Date().toISOString()};
  } catch (e) { fs.rmSync(folder, {recursive: true, force: true}); throw e; }
}

// Take pages in the order of the draw; one that would break a limit is left out.
function choose(pages, limits) {
  const out = [], used = new Set(), left = [];
  for (const part of ['sealed', 'reserve']) {
    const m = limits[part], picked = [], n = (k, v) => picked.filter(p => p[k] === v).length;
    for (const p of pages) {
      if (used.has(p.index) || picked.length === m.pages) continue;
      if (n('class', p.class) >= m.class || n('site_type', p.site_type) >= m.site_type || (p.english && n('english', true) >= m.pages - m.not_english)) continue;
      picked.push(p); used.add(p.index);
    }
    out.push(...picked.map(p => ({...p, part})));
    if (picked.length < m.pages) left.push(`${part} ${picked.length}/${m.pages}`);
  }
  return {picked: out, missing: left};
}
const tally = (list, key) => Object.fromEntries(Object.entries(Object.groupBy(list, p => String(p[key]))).map(([k, v]) => [k, v.length]).sort());
const prefix = list => { const by = new Map(list.map(r => [r.index, r])), out = []; for (let i = 0; by.has(i); i++) out.push(by.get(i)); return out; };
const append = (file, row) => fs.appendFileSync(file, JSON.stringify(row) + '\n');
const online = async () => { let lost = false; for (;;) { try { await fetch('https://api.drand.sh/chains', {signal: AbortSignal.timeout(20000)}); return !lost; } catch { lost = true; await sleep(30000); } } };
const open = () => chromium.launch({headless: true, args: ['--mute-audio']});

async function firstPass(more = 0) {
  fs.rmSync(`${HERE}/first.done`, {force: true});
  const {drawn, isKnown} = order(), results = rows(FIRST), done = new Set(results.map(r => r.index));
  let next = 0, enough = false, count = 0, browser = await open(), renew = null;
  if (browser.version() !== C.browser.chromium) throw new Error(`wrong Chromium ${browser.version()}`);
  fs.mkdirSync(PAGES, {recursive: true});
  const before = results.filter(r => r.ok).length;
  const full = () => { if (more) return results.filter(r => r.ok).length >= before + more; const p = prefix(results); return !choose(p.filter(r => r.ok), SURPLUS).missing.length; };
  enough = full();
  const worker = async () => {
    while (!enough && !paused() && next < drawn.length) {
      const index = next++; if (done.has(index)) continue;
      const host = drawn[index]; let row;
      for (let turn = 0; ; turn++) { try {
        if (!browser.isConnected()) await (renew ||= open().then(b => { browser = b; renew = null; }));
        row = {index, host, ok: true, ...await Promise.race([examine(browser, index, host, isKnown), sleep(1800000).then(() => { throw new Reject('2 browser failed', 'site time'); })])};
      } catch (e) {
        if (!(e instanceof Reject)) say(`internal error at ${index}: ${String(e.stack).split('\n').slice(0, 2).join(' ').replaceAll(host, 'HOST')}`);
        row = {index, host, ok: false, rule: e.rule || '0 internal error', why: e instanceof Reject ? e.message : String(e.message).slice(0, 200)};
        // A crashed browser or a lost network says nothing about the host: wait and try again.
        if (turn < 3 && (!browser.isConnected() || (['2 no answer', '0 internal error'].includes(row.rule) && !(await online())))) continue;
      } break; }
      results.push(row); append(FIRST, row);
      if (row.ok) enough ||= full();
      if (++count % 20 === 0) say(`examined ${results.length}, passed the first load ${results.filter(r => r.ok).length}`);
    }
  };
  await Promise.all(Array.from({length: WORKERS}, worker));
  await browser.close();
  if (!enough && paused()) return say('first pass paused');
  fs.writeFileSync(`${HERE}/first.done`, new Date().toISOString()); say('first pass complete'); counts();
}

// The second load: more answers of the server without a browser, then the browser again.
async function again(browser, r) {
  const folder = `${PAGES}/${String(r.index).padStart(6, '0')}`, rule = await robots(new URL(r.url).origin);
  if (!rule.allows(r.url)) throw new Reject('2 robots', 'second load');
  const sizes = [fs.statSync(`${folder}/raw.html`).size], raws = [];
  while (sizes.length < L.raw_loads) { await sleep(rule.pause); const page = await plainPage(r.url, r.host); sizes.push(page.body.length); raws.push(rawText(page.html)); }
  if (Math.max(...sizes) > L.raw_size_ratio * Math.min(...sizes)) throw new Reject('5 raw HTML changes size', sizes.join(' '));
  await sleep(rule.pause);
  const seen = await visit(browser, r.url, r.host); check(seen, r.host);
  const shown = new Set(seen.lines.filter(l => !l.skip).map(l => plain(l.t)));
  const both = JSON.parse(fs.readFileSync(`${folder}/first-lines.json`)).filter(t => shown.has(plain(t)) && !raws.some(raw => raw.includes(plain(t))));
  if (both.length < L.facts) throw new Reject('5 few lines in both loads', `${both.length}`);
  fs.writeFileSync(`${folder}/second.txt`, seen.text);
  return {both: both.length, sizes, facts: facts(both)};
}

async function secondPass() {
  let browser = await open(); const repeats = new Map();
  for (;;) {
    const done = new Set(rows(SECOND).map(r => r.index)), open_ = rows(FIRST).filter(r => r.ok && !done.has(r.index));
    const due = open_.filter(r => Date.now() - Date.parse(r.at) >= L.second_load_minutes * 60000).slice(0, BROWSERS);
    if (paused()) { await browser.close(); return say('second pass paused'); }
    if (!open_.length && fs.existsSync(`${HERE}/first.done`)) break;
    if (!browser.isConnected()) browser = await open();
    await Promise.all(due.map(async r => {
      let row = {index: r.index, at: new Date().toISOString()};
      try { row = {...row, ok: true, ...await again(browser, r)}; }
      catch (e) {
        // A crashed browser or a lost network says nothing about the page: it stays due.
        const turn = repeats.get(r.index) || 0;
        if (turn < 3 && (!browser.isConnected() || !(await online()))) { repeats.set(r.index, turn + 1); return say('second load has to be repeated'); }
        row = {...row, ok: false, rule: e.rule || '0 internal error', why: String(e.message).slice(0, 200)};
      }
      append(SECOND, row);
    }));
    say(`second load: ${rows(SECOND).length} done, ${open_.length - due.length} waiting`);
    if (!due.length) await sleep(60000);
  }
  await browser.close(); say('second pass complete'); counts();
}

function final(strikes = new Map()) {
  const second = new Map(rows(SECOND).map(r => [r.index, r]));
  const both = prefix(rows(FIRST)).filter(r => r.ok && second.get(r.index)?.ok).map(r => ({...r, facts: second.get(r.index).facts.filter((_, i) => !strikes.get(r.index)?.has(i + 1))})).filter(r => r.facts.length >= L.facts - 1);
  return choose(both, L);
}

function counts() {
  const list = prefix(rows(FIRST)), ok = list.filter(r => r.ok), second = rows(SECOND), {picked, missing} = final(), trial = choose(ok, SURPLUS);
  const out = {examined_in_order: list.length, first_load_passed: ok.length, by_class: tally(ok, 'class'), by_site_type: tally(ok, 'site_type'), english: tally(ok, 'english'),
    page: tally(ok, 'page'), left_out: tally(list.filter(r => !r.ok), 'rule'), first_pass_still_needs: trial.missing, second_done: second.length, second_failed: tally(second.filter(r => !r.ok), 'rule'),
    selected: picked.length, selected_by_class: tally(picked, 'class'), still_missing: missing};
  console.log(JSON.stringify(out, null, 1)); return out;
}

function pack(target, file) {
  const strikes = new Map();
  for (const line of file ? fs.readFileSync(file, 'utf8').split('\n').filter(Boolean) : []) { const [i, n] = line.split('\t').map(Number); strikes.set(i, (strikes.get(i) || new Set()).add(n)); }
  const {picked, missing} = final(strikes);
  if (missing.length) throw new Error(`not complete: ${missing}`);
  fs.mkdirSync(target);
  const pages = picked.map((p, i) => { const id = String(i + 1).padStart(2, '0'); fs.cpSync(`${PAGES}/${String(p.index).padStart(6, '0')}`, `${target}/pages/${id}`, {recursive: true}); return {id, ...p}; });
  const taken = new Set(picked.map(p => p.index)), second = new Map(rows(SECOND).map(r => [r.index, r]));
  const out = prefix(rows(FIRST)).filter(r => !taken.has(r.index)).map(r => ({index: r.index, host: r.host, rule: !r.ok ? r.rule : second.get(r.index)?.ok === false ? second.get(r.index).rule : '6 limits', why: r.why || second.get(r.index)?.why}));
  fs.writeFileSync(`${target}/list.json`, JSON.stringify({round: JSON.parse(fs.readFileSync(`${HERE}/round.json`)), pages}, null, 1));
  fs.writeFileSync(`${target}/left-out.jsonl`, out.map(r => JSON.stringify(r)).join('\n') + '\n');
  for (const f of ['select.mjs', 'page.js', 'rules.json', 'known-hosts.txt', 'package.json', 'package-lock.json', 'round.json', ...(file ? ['STRIKES.tsv'] : [])]) fs.copyFileSync(`${HERE}/${f}`, `${target}/${f}`);
  console.log(JSON.stringify({pages: picked.length, by_class: tally(picked, 'class'), left_out: tally(out, 'rule')}, null, 1));
}

const [mode, ...rest] = process.argv.slice(2);
process.on('unhandledRejection', e => say(`stray: ${String(e?.message).split('\n')[0].slice(0, 60)}`));
if (mode === '--try') { // Known hosts only, to test the program without touching a candidate.
  const {isKnown} = order(), browser = await open(); fs.mkdirSync(PAGES, {recursive: true});
  await Promise.all(rest.map(async (host, i) => { if (!isKnown(host)) throw new Error('only known hosts');
    try { console.log(host, JSON.stringify(await examine(browser, 900000 + i, host, () => false))); } catch (e) { console.log(host, e.rule || e.stack, e.message); } }));
} else if (mode === '--second-pass') await secondPass(); else if (mode === '--more') await firstPass(Number(rest[0])); else if (mode === '--counts') counts(); else if (mode === '--pack') pack(path.resolve(rest[0]), rest[1]);
else if (mode) throw new Error(`unknown option ${mode}`); else await firstPass();
process.exit(0);
