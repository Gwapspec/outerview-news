// node test_sites.mjs   The verdicts of sites.mjs on a web of its own.
import assert from 'node:assert/strict'
import { look, other, reads } from './sites.mjs'

const web = {
  'https://good.com/': [200, '<title>Good Hotel</title>'],
  'https://www.moved.com/': [200, '<title>Moved Inn</title>'],
  'http://plain.de/': [404], 'https://plain.de/': [200, '<title>Plain</title>'],
  'http://deep.com/menu': [404], 'https://deep.com/menu': [404], 'https://deep.com/': [200, '<title>Deep</title>'], 'http://deep.com/': [200, '<title>Deep</title>'],
  'https://shy.com/hotel/1': [404], 'https://shy.com/': [403],
  'https://sale.com/': [200, '<title>sale.com</title><p>This domain is for sale</p>'],
  'https://bet.us/': [200, '<title>Situs Slot Gacor Resmi Max Win</title>'],
  'https://wall.com/': [403], 'https://slow.com/': 'UND_ERR_CONNECT_TIMEOUT', 'https://cert.com/': 'CERT_HAS_EXPIRED', 'https://down.com/': [502],
  'https://blog.com/': [200, `<title>A blog</title>${'x '.repeat(40_000)} buy this domain`],
}
const send = async (u) => {
  const x = web[u]
  if (!x || typeof x === 'string') throw Object.assign(new TypeError('fetch failed'), { cause: { code: x ?? 'ENOTFOUND' } })
  const r = new Response(x[1] ?? '', { status: x[0], headers: { 'content-type': 'text/html' } })
  Object.defineProperty(r, 'url', { value: u })
  return r
}
const is = async (u, want, why) => { assert.deepEqual(await look(u, send), want, why); console.log('ok  ', why) }
await is('https://good.com', { v: '' }, 'a site that stands')
await is('http://nowhere.com/', { v: 'nohost' }, 'a name that is no more, with www and without')
await is('https://moved.com/', { v: '', to: 'https://www.moved.com/' }, 'only "www." makes the difference: the address that works')
await is('http://plain.de/', { v: '', to: 'https://plain.de/' }, 'only "https" makes the difference')
await is('http://deep.com/menu', { v: 'gone' }, 'a deep page that is gone is gone, though its front page stands')
await is('https://shy.com/hotel/1', { v: '' }, 'a company that shows robots nothing says nothing by its "not found"')
await is('https://sale.com/', { v: 'sale' }, 'a name for sale')
await is('https://bet.us/', { v: 'taken' }, 'a betting page in its place')
for (const u of ['wall', 'slow', 'cert', 'down']) await is(`https://${u}.com/`, { v: '' }, `${u}: we do not know, the link stays`)
await is('https://blog.com/', { v: '' }, 'a long page that quotes the words is a page')
await is('not an address', { v: 'gone' }, 'no address at all')
assert.equal(reads('https://x.com/', '<title>Casino Online Royale</title>', 'Casino Royale'), ''); console.log('ok   a casino may be a casino')
assert.equal(reads('https://www.hugedomains.com/domain_profile.cfm', '<title>x</title>'), 'sale'); console.log('ok   sent on to a shop for names')
assert.equal(other('https://www.a.com/x?y=1'), 'https://a.com/x?y=1')
console.log('all good')
