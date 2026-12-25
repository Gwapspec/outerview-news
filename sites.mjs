// Do the places' own sites still stand? (world-view docs/DEAD-LINKS.md, 2026-12-25: 32 of 240 sites at the top of the app's Stay
// and Eat lists led nowhere, the Hotel de Crillon's among them.) Once a week each site in sites.tsv is asked once, as a
// phone would open it, and written down only when it is surely gone:
//   nohost  its name no longer exists, with "www." and without
//   gone    it answers "not found", with "https" too
//   sale    the name is parked or for sale
//   taken   a betting page or worse stands there now
// Whatever turns a robot away, is slow, or has a certificate that ran out is left as it is: we do not know. A verdict is taken
// twice, the second time after the whole list. Where only "www." or "https" makes the difference, the address
// that works is given (`moved`). If a third of all sites look gone, it is this machine that has no line: nothing is written.
//
// Usage: UV_THREADPOOL_SIZE=128 node sites.mjs <sites.tsv> <out.json> [how many, all]   (Node looks up four names at once
// without it, and a list this long then times out as "we do not know")
import { readFileSync, writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const UA = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Mobile Safari/537.36'
const AT_ONCE = 96
const WAIT = 15_000
const MANY = 0.33

const PARKED_HOST = /(^|\.)(sedoparking|hugedomains|dan|afternic|bodis|parkingcrew|above|undeveloped|domainmarket|buydomains|sav|dynadot|atom|squadhelp|parklogic|voodoo|namebright|porkbun\.com\/market|expireddomains|domeneshop\.no\/parked)\.(com|net|org|co)$/i
const PARKED_TEXT = /(?:this|the) domain (?:name )?(?:is|may be) (?:for sale|available for (?:purchase|sale))|buy this domain|domain (?:has |is )?expired|domain is parked|inquire about this domain|este dominio (?:est[aá] )?(?:en venta|a la venta)|ce (?:nom de )?domaine est [aà] vendre|diese domain (?:steht zum verkauf|ist zu verkaufen)|questo dominio [eè] in vendita|dom[ií]nio [aà] venda|домен (?:прода[её]тся|припаркован)|此域名(?:可|正在)?出售|该域名.{0,6}出售/i
const TAKEN_TITLE = /slot\s*(?:gacor|online|88|777|dana|qris|deposit)|\btogel\b|judi\s*(?:online|bola)|situs\s*(?:slot|judi)|bandar\s*(?:slot|togel|bola)|\brtp\s*(?:slot|live)|sbobet|casino\s*online|online\s*casino|\bescorts?\b|\bxxx\b|\bporno?\b|sex\s*cam|bahis\s*sitesi|deneme\s*bonusu|ca\s*cuoc|nh[aà]\s*c[aá]i|百家乐|博彩|真人娱乐/i

/** The other spelling of a host: with "www." for without, and the reverse. */
export const other = (u) => { const x = new URL(u); x.hostname = x.hostname.startsWith('www.') ? x.hostname.slice(4) : `www.${x.hostname}`; return x.href }

/** What a page that answered is: '' when it is a page, else why it is not theirs any more. */
export function reads(finalUrl, text, name = '') {
  let host = ''
  try { host = new URL(finalUrl).hostname } catch { return '' }
  if (PARKED_HOST.test(host)) return 'sale'
  const title = (/<title[^>]*>([\s\S]{0,300}?)<\/title>/i.exec(text)?.[1] ?? '').replace(/\s+/g, ' ')
  if (TAKEN_TITLE.test(title) && !/casino/i.test(name)) return 'taken'
  // A page that is only a sales note is short; a long page that quotes the words is a page.
  if (text.length < 60_000 && PARKED_TEXT.test(text.replace(/<(script|style)[\s\S]*?<\/\1>/gi, ' ').replace(/<[^>]+>/g, ' '))) return 'sale'
  return ''
}

async function open(url, send = fetch) {
  try {
    const r = await send(url, { redirect: 'follow', signal: AbortSignal.timeout(WAIT), headers: { 'user-agent': UA, accept: 'text/html,*/*;q=0.8', 'accept-language': 'en,*;q=0.5' } })
    let text = ''
    if (r.ok && /html|text/i.test(r.headers.get('content-type') ?? 'text/html')) {
      const read = r.body?.getReader?.()
      const dec = new TextDecoder()
      while (read && text.length < 120_000) { const { done, value } = await read.read(); if (done) break; text += dec.decode(value, { stream: true }) }
      await read?.cancel().catch(() => {})
    } else await r.body?.cancel().catch(() => {})
    return { status: r.status, url: r.url || url, text }
  } catch (e) {
    const code = e?.cause?.code ?? e?.code ?? e?.name ?? 'error'
    return { status: 0, code, url, text: '' }
  }
}

/** One site: { v: '' } it stands or we do not know; { v: 'nohost'|'gone'|'sale'|'taken' } it is gone; { v: '', to } it moved. */
export async function look(url, send = fetch, note = () => {}) {
  let u
  try { u = new URL(url).href } catch { return { v: 'gone' } }
  const a = await open(u, send)
  note(a.code ?? (a.status >= 200 && a.status < 300 ? 'ok' : String(a.status)))
  if (a.code === 'ENOTFOUND') {
    const alt = other(u)
    const b = await open(alt, send)
    if (b.code === 'ENOTFOUND') return { v: 'nohost' }
    if (b.status >= 200 && b.status < 300 && !reads(b.url, b.text)) return { v: '', to: alt }
    return { v: b.status >= 200 && b.status < 300 ? reads(b.url, b.text) : '' }
  }
  if (a.status === 404 || a.status === 410) {
    // A phone asks for "https" first. A front page is no help: a chain's or a directory's says nothing of this place.
    if (u.startsWith('http://')) {
      const safe = `https://${u.slice(7)}`
      const b = await open(safe, send)
      if (b.status >= 200 && b.status < 300) { const w = reads(b.url, b.text); return w ? { v: w } : { v: '', to: safe } }
      if (b.status !== 404 && b.status !== 410 && b.status !== 0) return { v: '' }
    }
    // A company that shows robots no front page either tells us nothing by its "not found" (Marriott, 2026-12-25).
    const top = `${new URL(u).origin}/`
    if (top !== u) { const f = await open(top, send); if (!(f.status >= 200 && f.status < 300) && f.status !== 404 && f.status !== 410) return { v: '' } }
    return { v: 'gone' }
  }
  return { v: a.status >= 200 && a.status < 300 ? reads(a.url, a.text) : '' }
}

async function each(list, n, fn) {
  let i = 0
  await Promise.all(Array.from({ length: n }, async () => { while (i < list.length) { const x = list[i++]; await fn(x) } }))
}

async function main([src, out, some]) {
  let rows = readFileSync(src, 'utf8').split('\n').filter(Boolean).map((l) => l.split('\t'))
  if (some) rows = rows.map((r) => [Math.random(), r]).sort((a, b) => a[0] - b[0]).slice(0, Number(some)).map((x) => x[1])
  const t0 = Date.now()
  const first = new Map()
  let done = 0
  const why = {}
  await each(rows, AT_ONCE, async ([id, url]) => { const r = await look(url, fetch, (k) => { why[k] = (why[k] ?? 0) + 1 }); if (r.v || r.to) first.set(id, { url, ...r }); if (++done % 2000 === 0) console.log(done, 'of', rows.length, first.size, 'to look at again') })
  console.log('answers:', JSON.stringify(Object.fromEntries(Object.entries(why).sort((a, b) => b[1] - a[1]))))
  const dead = {}, moved = {}, count = {}
  await each([...first], AT_ONCE / 2, async ([id, f]) => {
    const r = await look(f.url)
    if (f.v && r.v === f.v) { dead[id] = f.v; count[f.v] = (count[f.v] ?? 0) + 1 } else if (f.to && r.to === f.to) moved[id] = f.to
  })
  const n = Object.keys(dead).length
  console.log(rows.length, 'sites;', n, 'gone', JSON.stringify(count), ';', Object.keys(moved).length, 'moved;', Math.round((Date.now() - t0) / 1000), 's')
  if (n > rows.length * MANY) { console.error('a third of all sites look gone: this machine has no line, nothing written'); process.exit(1) }
  const sort = (o) => Object.fromEntries(Object.entries(o).sort())
  writeFileSync(out, JSON.stringify({ made: new Date().toISOString(), checked: rows.length, count, dead: sort(dead), moved: sort(moved) }))
}
if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) await main(process.argv.slice(2))
