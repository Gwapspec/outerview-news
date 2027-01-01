# outerview-news

[![The Outer Index today](https://outerview.world/api/outer-index/badge.svg)](https://outerview.world/outer-index)

The news job for [OuterView](https://outerview.world), a globe that shows what is happening in any place. It also
builds [the Outer Index](https://outerview.world/outer-index), one number per city for how loud the world is there
today (`index.py`, `tiles/outer-index.json`, the day-by-day `tiles/outer-index-history.json`, CC BY 4.0, as a
[feed](https://outerview.world/outer-index/feed.xml), a [badge](https://outerview.world/api/outer-index/badge.svg?city=fr/paris) and an
[embed box](https://outerview.world/embed/outer-index)).

Every 15 minutes a GitHub Actions workflow reads the newest [GDELT](https://www.gdeltproject.org) GKG files
(English and translated), keeps each story's headline, outlet, link, language, image and first city-level
location, and writes one small JSON file per 10-degree tile with the last 24 hours of stories. The files are
published on the `data` branch, which is rewritten each run so the repository stays small.

- `gkg.py`: the job. `python3 -I gkg.py <out_dir>` merges into what is already there.
- `test_gkg.py`: its rules on made-up stories. `python3 -I test_gkg.py`.
- `outlet-countries.tsv`: where each news site is based (site, GDELT country code), trimmed from the GDELT
  Project's list of news outlets by country (May 2018 update). It is GDELT's estimate, from the places each site
  wrote about most. It is old and it can be wrong; a site that is not on it has no country.
- `world.py`: the world's top stories (`tiles/top.json`, `by: countries`): the events newsrooms of the most countries tell in
  their own words, not the article most sites copied. Each row has `wc` (countries), `wt` (tellings) and `wo` (up to eight
  others: site, headline, link, country). Fewer than 20 events and the old order stands in (`by: links`). `test_world.py`.
- `regions.json`: every country's first-level regions and their towns of 15,000 people or more, from GeoNames
  (admin1CodesASCII.txt and cities15000.txt, CC BY 4.0), built by `python3 -I regions.py <admin1> <cities15000>`.
  Since 2026-12-21 a GDELT town named after a region of its country, placed in another region and more than 50 km
  from every town of the region it is named after, is that region read as a town ("La Libertad, Lima, Peru" for the
  region La Libertad; "Guangdong, Jilin, China"): it is never the pin (world-view docs/TRUE-PLACE.md).
- `us-towns.json`: the 270 names that towns of 15,000 people or more in two US states or more share ("Pasadena" in
  California, Texas and Maryland), each with its state, its place and its people, from GeoNames (cities15000.txt, CC BY
  4.0), built by `python3 -I regions.py towns <cities15000>`. Since 2026-12-31 a US town is in the state the story
  says: GDELT put the Rose Parade on Pasadena, Texas in 60 papers. A town moves to its namesake when the headline
  names that state alone and the text names it more than the other, or when the text names the town twice and that
  state twice and twice as often; never the capital, never to a namesake a quarter its size, never on the word of "a Utah man". And a
  headline's "in Rochester" is Minnesota's or New York's by the one state the text names, or it is no place.
- `kinds.py`: each news site's kind and owner from Wikidata (CC0; world-view docs/WHO-CARRIED.md), run before the
  tiles; it asks only about sites it has not asked about and keeps the answers in `outlets/kinds.tsv` on the data
  branch. `test_kinds.py`: its rules, no network.
- `words.py`: how common each word of the day's headlines is, per language (world-view docs/ONE-EVENT.md): the
  site folds the reports of one event into one row by the words their headlines share. Run after the tiles; reads
  them only and writes `tiles/words/day.json`. `test_words.py`: its rules, and the same example stems as the site's
  test (`web/shared/events.test.ts`), no network.
- `ahead.mjs`: news ahead of the reader (world-view docs/AHEAD.md): each run asks the site to put headlines into
  English before a reader comes: first the three headlines a place's first card shows, down the site's whole list
  of 200 cities (twenty cities an ask), then each city's first twelve from the top with the units the hour has left
  (2027-01-01; until then city by city from the top, which never got past number 43). Each pass prints how many of
  the leading headlines a reader met in English before it and meets after it. It only asks (no key); the site
  translates and keeps the words. It runs in the background of the news job and never fails it. To stop it: set
  the repository variable `NEWS_AHEAD` to `off`.
- `.github/workflows/news.yml`: the schedule.
- Data: `https://raw.githubusercontent.com/Gwapspec/outerview-news/data/tiles/<lat10>_<lng10>.json`
  (`index.json` lists the tiles). Fields: `u` url, `d` outlet domain, `t` title, `la`/`lo` location, `pl` place
  name, `cc` country, `ct` GDELT location type, `ts` YYYYMMDDHHMMSS UTC, `lg` language, `im` image, `tn` tone.
- One story, every outlet. The same headline from several outlets is one row: `n` how many outlets carried it
  (outlets, not copies), `ds` their domains (the first is `d`, up to 40), `us` each one's own link in the same
  order ('' for an outlet listed before 2026-11-11, when links were not kept), `dc` the country each is based
  in, in the same order ('' when not known; left off when none is). A headline is matched in any script: lower
  case, letters and digits, the first 70 characters.
- Topic files, the last 24 hours for the whole world, newest first, one row per headline:
  - `tiles/money.json`: money news. A story is in when GDELT's topic marks fall in two or more money groups
    and one of them is a core group. At most 40 per country. Extra fields: `mg` money groups, `mc` the country
    the story names most.
  - `tiles/politics.json`: politics news. A story is in when its marks fall in two or more of the core groups
    (a vote, a party, a law or a lawmaker), three or more groups in all, a core mark sits in the first 700
    characters, and core marks are at least 5% of all its marks. At most 40 per country: half the stories most
    outlets carry, half the newest. Extra fields: `pg` politics groups, `mc` the country the story names most.
  - Nobody picks the stories and no outlet is rated: the tests read GDELT's marks and nothing else. Country
    codes are GDELT's (FIPS), not ISO: the United Kingdom is `UK`, Germany `GM`, China `CH`.
- `tiles/find/news.json`, for the site's news search (world-view `docs/NEWS-SEARCH.md`): the day's most carried
  stories, one row per headline. Every story two outlets or more carry in the tiles, and every row of the world,
  politics, money and country lists. Each row is a list in the order given by `row` (`t`, `d`, `u`, `ts`, `lg`,
  `cc`, `pl`, `la`, `lo`, `n`, then `ds` with at most 5 outlets, without their links). About 11,000 rows, 3.6 MB.

Headline and link only, never the article text. Cite GDELT. Code: MIT.
