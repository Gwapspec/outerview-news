// Usage: node ahead.mjs <origin> [seconds]
// News ahead of the reader (the main repository's docs/AHEAD.md, 2026-12-30). A headline in another language used to
// be translated only after somebody opened the place, so whoever came first read it as published. Each run of the
// news job now asks the site to put headlines into English before a reader comes. The site does the work and keeps
// the words; this only asks and prints what the site says it did.
//
// The leading three first (docs/AHEAD.md, "Part 3", 2027-01-01). Read 2026-12-31: city by city from the top, the
// hour's units were gone by number 43 of 200 at the farthest, and Paris (60) and Rome (55) were not reached once in
// the day. So each pass is two sweeps now: first the three headlines a place's first card shows, down the WHOLE
// list (the site takes a stretch of twenty cities an ask, so one call of the model carries several cities' leads);
// then each city's first twelve and its country's three, from the top, with what the minutes of the hour have
// earned and the leads have left. The list's order is the site's own (the biggest city of every country first).
//
// Two passes: at once, and again six minutes after the start, when the site holds this run's own files. The sweep
// of the leads always goes to the end of the list (so its line counts all 200 cities every pass, room or none); the
// twelve end when the site says the purse has no room (`room: false`). Either ends when three asks in a row fail,
// or when the time is up (660 seconds by default: the news job's clock sleeps 780 before the next run).
// It needs no key, it can only name cities of the site's list, and it NEVER fails the job: it always exits 0.
// A site that does not yet sweep the leads (no `lead` in its list) is asked for the twelve alone, as before.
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

const r1 = (x) => Math.round(x * 10) / 10;
/** The leading three, down the whole list, a stretch of cities an ask. What a reader met in English before the sweep
 *  and meets after it are both printed: that line, run after run, is the measure of this job. */
async function leads(n, total, stretch) {
  const t = { asks: 0, cities: 0, shown: 0, want: 0, kept: 0, heldKept: 0, made: 0, held: 0, left: 0, units: 0, failed: 0, roomOut: null, end: 'at the end of the list' };
  let inARow = 0;
  for (let at = 0; at !== null && at < total; ) {
    if (left() < 95_000) { t.end = `when the time was up, at number ${at + 1}`; break; }
    await wait(250);
    const r = await get(`/api/ahead?lead=${at}`, 90_000);
    t.asks++;
    const b = r.body;
    const to = Math.min(total, at + stretch);
    if (r.status !== 200 || !b || !Number.isInteger(b.shown)) {
      t.failed++;
      console.log(`  ${String(at + 1).padStart(3)} to ${to}: FAILED, status ${r.status}${b?.error ? `, ${b.error}` : ''}${r.error ? `, ${r.error}` : ''}`);
      if (++inARow >= 3) { t.end = `when three asks in a row failed, at number ${at + 1}`; break; }
      at = to < total ? to : null; // that stretch waits for the next pass
      continue;
    }
    inARow = b.failed > 0 ? inARow + 1 : 0;
    t.cities += b.read; t.shown += b.shown; t.want += b.notEnglish; t.kept += b.kept; t.heldKept += b.heldKept ?? 0; t.made += b.made; t.held += b.held; t.left += b.left; t.units += b.units;
    if (b.failed > 0) t.failed++;
    if (b.made || b.left || b.failed) console.log(`  ${String(at + 1).padStart(3)} to ${to}: ${b.read} cities, ${b.shown} leading headlines, ${b.notEnglish} not in English: ${b.kept} kept, ${b.made} made, ${b.left} left, ${b.held} held by the check, ${b.units} units${b.failed ? `, ${b.failed} calls of the model FAILED` : ''}`);
    if (inARow >= 3) { t.end = `when three asks in a row failed, at number ${at + 1}`; break; }
    // No room left this hour: the sweep goes on to the end all the same. The site makes nothing more (or one small
    // call where one still fits), and the line below then counts the WHOLE list every pass: ten asks, half a minute.
    if (b.room === false && t.roomOut === null) t.roomOut = `${at + 1} to ${to}`;
    at = b.next ?? null;
  }
  if (t.roomOut !== null) t.end += `; this hour's room was used from numbers ${t.roomOut} on`;
  // In English for a reader: written in English, or translated and shown (a translation the check holds is shown as published).
  const before = t.shown - t.want + t.kept - t.heldKept;
  const after = t.shown - t.want + t.kept + t.made - t.held;
  console.log(`pass ${n}, the leading three: ${t.cities} cities read in ${t.asks} asks; of their ${t.shown} leading headlines a reader met ${before} in English before it and meets ${after} now (${t.want} not written in English: ${t.kept} kept, ${t.made} made, ${t.left} left, the check holds ${t.held}); ${r1(t.units)} units, ${t.failed} failed; it ended ${t.end}`);
  return t;
}

/** The twelve, one pass down the list. `skip`: cities found all in English or all kept on an earlier pass of this run. */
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
  console.log(`pass ${n}, the twelve: ${t.asked} cities asked, ${t.withWork} had headlines to do, ${t.made} made (the check holds ${t.held} in those cities), ${r1(t.units)} units, ${t.failed} failed; it ended ${t.end}`);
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
    // A site that sweeps the leads says so in its list (`lead`: the rows, `stretch`: the cities an ask takes).
    const sweeps = Number.isInteger(list.body.lead) && Number.isInteger(list.body.stretch) && list.body.stretch > 0;
    if (!sweeps) console.log('the site does not sweep the leading three yet: the twelve alone, as before');
    if (sweeps) await leads(1, cities.length, list.body.stretch);
    await pass(1, cities, skip);
    const until = SECOND_PASS_AT - (Date.now() - started);
    if (left() - Math.max(0, until) > 120_000) {
      if (until > 0) await wait(until);
      if (sweeps) await leads(2, cities.length, list.body.stretch);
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
