// Usage: node depth.mjs <origin> [out.json]
// The depth read: what an English reader gets from the live app for five jobs in twenty cities of the world, by the
// API alone, no browser: the news of the place (how many headlines can be read in English), what is on this week,
// where to stay, where to eat, and the fare to get there. It reads only, with brief=0: it makes no summary and
// sends no question. It judges nothing: it prints each city's numbers, so the next build can start where the app
// is thinnest. This is the scheduled copy (depth.yml); the main repository keeps the same file as
// scripts/depth-read.mjs. Change both together.
import { writeFileSync } from 'node:fs';
const [origin, out] = process.argv.slice(2);
if (!origin) { console.error('usage: node depth.mjs <origin> [out.json]'); process.exit(2); }
const H = { 'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', cookie: 'ov_internal=1; ov_hand=1' };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const get = async (path) => { await wait(1100); try { const r = await fetch(`${origin}${path}`, { headers: H, signal: AbortSignal.timeout(20000) }); return r.ok ? await r.json() : null; } catch { return null; } };

// Twenty cities, every continent with people on it; each with the airport a fare is asked to.
const CITIES = [
  ['New York', 40.71, -74.01, 'JFK'], ['Los Angeles', 34.05, -118.24, 'LAX'], ['Mexico City', 19.43, -99.13, 'MEX'], ['São Paulo', -23.55, -46.63, 'GRU'], ['Buenos Aires', -34.6, -58.38, 'EZE'],
  ['London', 51.51, -0.13, 'LHR'], ['Paris', 48.86, 2.35, 'CDG'], ['Berlin', 52.52, 13.4, 'BER'], ['Madrid', 40.42, -3.7, 'MAD'], ['Rome', 41.9, 12.5, 'FCO'],
  ['Istanbul', 41.01, 28.98, 'IST'], ['Cairo', 30.04, 31.24, 'CAI'], ['Lagos', 6.52, 3.38, 'LOS'], ['Nairobi', -1.29, 36.82, 'NBO'], ['Dubai', 25.2, 55.27, 'DXB'],
  ['Mumbai', 19.08, 72.88, 'BOM'], ['Bangkok', 13.76, 100.5, 'BKK'], ['Shanghai', 31.23, 121.47, 'PVG'], ['Tokyo', 35.68, 139.69, 'NRT'], ['Sydney', -33.87, 151.21, 'SYD'],
];
// Words about the place (2026-12-31): what travellers wrote of it, when it says something (40 letters). A name, a kind
// and a street are not words about a place. The same rule as scripts/depth-read.mjs in the site's own repo.
const said = (p) => typeof p.nt?.w === 'string' && p.nt.w.length >= 40;
const latin = (s) => /\p{Script=Latin}/u.test(s ?? '') && !/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}\p{Script=Arabic}\p{Script=Cyrillic}\p{Script=Thai}\p{Script=Devanagari}\p{Script=Hebrew}\p{Script=Greek}]/u.test(s ?? '');
/** The name an English reader is shown: the place's English name where its names hold one (`nm.en`), else its own. */
const shown = (p) => p.nm?.en ?? p.name;
const iso = (t) => new Date(t).toISOString().slice(0, 19);
const now = Date.now();
const rows = [];
for (const [name, lat, lng, air] of CITIES) {
  const news = await get(`/api/news?place=${encodeURIComponent(name)}&lat=${lat}&lng=${lng}&lang=en&brief=0`);
  const items = news?.items ?? [];
  const readable = items.filter((it) => it.extra?.original || latin(it.title));
  // In the reader's language (2026-12-30, world-view docs/AHEAD.md): translated, or written in English. `readable` above
  // counts Latin letters, so a Turkish or a Portuguese headline counted for an English reader; it stays, so the days
  // before can still be compared.
  // The leading three (2026-12-31): what a place's first card shows. Counted beside the twelve before reading ahead
  // is changed to serve them first, so neither line is flattered by the change.
  const inEnglish = (it) => !!it.extra?.original || it.extra?.language === 'eng';
  const ev = await get(`/api/events?lat=${lat}&lng=${lng}&km=60&from=${iso(now)}&to=${iso(now + 7 * 864e5)}`);
  const meet = await get(`/api/meetup?lat=${lat.toFixed(3)}&lng=${lng.toFixed(3)}&km=60&days=7`);
  // The city's own open calendar, where the app reads one (docs/CITY-EVENTS.md): how many things it lists for today.
  const own = await get(`/api/city-events?lat=${lat}&lng=${lng}&when=week`);
  const stay = (await get(`/api/pois?near=${lat.toFixed(3)},${lng.toFixed(3)}&shelf=stay&n=40&v=4`))?.items ?? [];
  const eat = (await get(`/api/pois?near=${lat.toFixed(3)},${lng.toFixed(3)}&shelf=eat&n=40&v=4`))?.items ?? [];
  const fare = await get(`/api/fares?from=${air === 'JFK' ? 'LHR' : 'JFK'}&to=${air}`);
  const priced = (list) => list.filter((p) => p.price != null || p.usd != null || p.rate != null).length;
  rows.push({
    city: name,
    news: { n: items.length, readable: readable.length, first: Math.min(12, items.length), firstReadable: items.slice(0, 12).filter((it) => it.extra?.original || latin(it.title)).length, inEnglish: items.filter(inEnglish).length, firstInEnglish: items.slice(0, 12).filter(inEnglish).length, lead: Math.min(3, items.length), leadInEnglish: items.slice(0, 3).filter(inEnglish).length },
    events: { week: ev ? (ev.total ?? ev.items?.length ?? 0) : null, meetups: meet?.items?.length ?? null, source: ev?.source ?? null, cityToday: own?.city ? (own.total ?? 0) : null, cityRows: own?.city ? (own.items?.length ?? 0) : null, citySource: own?.source?.name ?? null },
    stay: { n: stay.length, picture: stay.filter((p) => p.ph).length, readable: stay.filter((p) => latin(shown(p))).length, priced: priced(stay), words: stay.filter(said).length },
    eat: { n: eat.length, picture: eat.filter((p) => p.ph).length, readable: eat.filter((p) => latin(shown(p))).length, words: eat.filter(said).length },
    fare: fare?.fare?.usd ? { usd: fare.fare.usd, from: fare.from, ageHours: Math.round((now - (fare.fare.found ?? fare.read ?? now)) / 36e5), pays: !!fare.pays } : null,
  });
  const r = rows[rows.length - 1];
  console.log(`${name.padEnd(13)} news ${String(r.news.readable).padStart(2)}/${String(r.news.n).padEnd(2)} readable, ${String(r.news.inEnglish).padStart(2)} in English (first twelve ${r.news.firstInEnglish}/${r.news.first}, leading three ${r.news.leadInEnglish}/${r.news.lead} in English) | on this week ${String(r.events.week ?? '?').padStart(3)} (+${r.events.meetups ?? '?'} meetups${r.events.cityToday != null ? `, +${r.events.cityToday} today in the city's own calendar` : ''}) | stay ${String(r.stay.n).padStart(2)} rows, ${r.stay.picture} pictured, ${r.stay.priced} priced, ${r.stay.readable} readable | eat ${String(r.eat.n).padStart(2)} rows, ${r.eat.readable} readable | fare ${r.fare ? `$${r.fare.usd} from ${r.fare.from}` : 'none'}`);
}
const sum = (f) => rows.reduce((n, r) => n + (f(r) ?? 0), 0);
const total = {
  at: new Date(now).toISOString(), origin, cities: rows.length,
  news: { headlines: sum((r) => r.news.n), readable: sum((r) => r.news.readable), firstTwelve: sum((r) => r.news.first), firstTwelveReadable: sum((r) => r.news.firstReadable), inEnglish: sum((r) => r.news.inEnglish), firstTwelveInEnglish: sum((r) => r.news.firstInEnglish), firstThree: sum((r) => r.news.lead), firstThreeInEnglish: sum((r) => r.news.leadInEnglish) },
  events: { citiesWithNone: rows.filter((r) => !r.events.week && !r.events.meetups && !r.events.cityRows).map((r) => r.city), week: sum((r) => r.events.week), fromCityCalendars: sum((r) => r.events.cityToday), citiesWithACalendar: rows.filter((r) => r.events.cityRows).map((r) => r.city) },
  stay: { rows: sum((r) => r.stay.n), pictured: sum((r) => r.stay.picture), priced: sum((r) => r.stay.priced), withWords: sum((r) => r.stay.words), citiesWithNoWords: rows.filter((r) => !r.stay.words).map((r) => r.city), readable: sum((r) => r.stay.readable), citiesUnderTen: rows.filter((r) => r.stay.n < 10).map((r) => r.city) },
  eat: { rows: sum((r) => r.eat.n), pictured: sum((r) => r.eat.picture), withWords: sum((r) => r.eat.words), citiesWithNoWords: rows.filter((r) => !r.eat.words).map((r) => r.city), readable: sum((r) => r.eat.readable) },
  fares: { priced: rows.filter((r) => r.fare).length, paying: rows.filter((r) => r.fare?.pays).length },
};
console.log(JSON.stringify(total, null, 1));
if (out) writeFileSync(out, JSON.stringify({ total, rows }, null, 1));
