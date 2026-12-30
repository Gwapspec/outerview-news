// Usage: node ahead.mjs <origin> [seconds]
// News ahead of the reader (the main repository's docs/AHEAD.md, 2026-12-30). A headline in another language used to
// be translated only after somebody opened the place, so whoever came first read it as published. Each run of the
// news job now asks the site, city by city in the site's own list's order (the biggest city of every country, the
// most populous first), to put the first twelve headlines of the city and its country's three into English before a
// reader comes. The site does the work and keeps the words; this only asks, one city at a time, and prints what the
// site says it did.
//
// Two passes: at once, and again six minutes after the start, when the site holds this run's own files. A pass ends
// when the site says the hour's purse is used (`room: false`), when three asks in a row fail, at the end of the list,
// or when the time is up (660 seconds by default: the news job's clock sleeps 780 before the next run).
// It needs no key, it can only name cities of the site's list, and it NEVER fails the job: it always exits 0.
const [origin, secondsArg] = process.argv.slice(2);
if (!origin) { console.error('usage: node ahead.mjs <origin> [seconds]'); process.exit(0); }
const BUDGET = (Number(secondsArg) || 660) * 1000;
const SECOND_PASS_AT = 360_000;
const started = Date.now();
const left = () => BUDGET - (Date.now() - started);
const H = { 'user-agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36', cookie: 'ov_internal=1; ov_hand=1' };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function get(path, ms) {
  for (let tries = 0; ; tries++) {
    try {
      const r = await fetch(`${origin}${path}`, { headers: H, signal: AbortSignal.timeout(ms) });
      if (r.status === 429 && tries < 2) { await wait(11_000); continue; } // the zone's rate rule: ten seconds, then again
      const body = await r.json().catch(() => null);
      return { status: r.status, body };
    } catch (e) {
      return { status: 0, body: null, error: String(e?.message ?? e) };
    }
  }
}

/** One pass down the list. `skip`: cities found all in English or all kept on an earlier pass of this run. */
async function pass(n, cities, skip) {
  const t = { asked: 0, withWork: 0, made: 0, held: 0, units: 0, failed: 0, end: 'at the end of the list' };
  let inARow = 0;
  for (let i = 0; i < cities.length; i++) {
    const city = cities[i];
    if (skip.has(city)) continue;
    if (left() < 95_000) { t.end = `when the time was up, at number ${i + 1}, ${city}`; break; }
    await wait(250);
    const r = await get(`/api/ahead?city=${encodeURIComponent(city)}`, 90_000);
    t.asked++;
    const b = r.body;
    if (r.status !== 200 || !b || b.failed > 0) {
      t.failed++;
      console.log(`  ${String(i + 1).padStart(3)} ${city}: FAILED, status ${r.status}${b?.error ? `, ${b.error}` : ''}${r.error ? `, ${r.error}` : ''}${b?.failed ? `, ${b.failed} calls of the model` : ''}`);
      if (++inARow >= 3) { t.end = `when three asks in a row failed, at number ${i + 1}, ${city}`; break; }
      continue;
    }
    inARow = 0;
    if (b.made) {
      t.withWork++;
      t.made += b.made;
      t.held += b.held; // of the kept and the made there, how many the check holds back
      t.units += b.units;
      console.log(`  ${String(i + 1).padStart(3)} ${city}: ${b.shown} shown, ${b.notEnglish} not in English: ${b.kept} kept, ${b.made} made, ${b.left} left, ${b.held} held by the check, ${b.units} units`);
    }
    // Nothing to do there now: not asked again on this run's second pass unless new files bring new headlines; the
    // second pass asks it anyway when it had work, and skips a city that had nothing not in English at all.
    if (b.notEnglish === 0) skip.add(city);
    if (b.room === false) { t.end = `when this hour's room was used, at number ${i + 1}, ${city} (${b.left} left there)`; break; }
  }
  console.log(`pass ${n}: ${t.asked} cities asked, ${t.withWork} had headlines to do, ${t.made} made (the check holds ${t.held} in those cities), ${Math.round(t.units * 10) / 10} units, ${t.failed} failed; it ended ${t.end}`);
  return t;
}

try {
  const list = await get('/api/ahead', 30_000);
  const cities = Array.isArray(list.body?.cities) ? list.body.cities : [];
  if (!cities.length) {
    console.log(`the site gave no list (status ${list.status}${list.error ? `, ${list.error}` : ''}): nothing asked`);
  } else {
    console.log(`${cities.length} cities on the list; the purse: ${JSON.stringify(list.body.purse)}`);
    const skip = new Set();
    await pass(1, cities, skip);
    const until = SECOND_PASS_AT - (Date.now() - started);
    if (left() - Math.max(0, until) > 120_000) {
      if (until > 0) await wait(until);
      await pass(2, cities, skip);
    } else {
      console.log('no time for a second pass');
    }
    const end = await get('/api/ahead', 30_000);
    console.log(`the purse now: ${JSON.stringify(end.body?.purse ?? null)}`);
  }
} catch (e) {
  console.log(`reading ahead stopped: ${String(e?.message ?? e)}`);
}
process.exit(0);
