# What is on, from open calendars: a city's own, and one for a country

This branch is written by `cityevents.py` and `areaevents.py` on the main branch (workflow `events.yml`), four times
a day. It is rewritten each run, so it holds only the next fifteen days.

## Paris

Source: **"Que faire à Paris ?"**, the City of Paris's own agenda, published by the Direction de la Communication of
the Ville de Paris at https://opendata.paris.fr/explore/dataset/que-faire-a-paris-/ under the **Open Database
License (ODbL) 1.0** (https://opendatacommons.org/licenses/odbl/).

© Ville de Paris, Que faire à Paris. The files here are a database derived from it and are offered under the same
licence, ODbL 1.0. The script that makes them is `cityevents.py` on the main branch: that is the whole method.

## Lisbon

Source: **"Agenda Cultural de Lisboa"**, by the Câmara Municipal de Lisboa (https://www.agendalx.pt/, its door for apps
https://www.agendalx.pt/api/), listed on dados.gov.pt under **Creative Commons Attribution 4.0**
(https://creativecommons.org/licenses/by/4.0/).

© Câmara Municipal de Lisboa, Agenda Cultural de Lisboa. What was changed: only the next fifteen days are kept; the hours,
given there by the day of the week, are written on each day it names; its kinds are put in ours; pictures are left out (no
credit comes with them). The rooms come as names: their map points are © OpenStreetMap contributors (ODbL), matched by name and
read by eye (`lisbon-venues.json`). A thing in a room with no point there is left out, and `index.json` says how many.
The script is `lisbon.py`.

## Buenos Aires

Source: **the City of Buenos Aires's agenda** (https://buenosaires.gob.ar/agenda, which leads to
linda.buenosaires.gob.ar), by the Gobierno de la Ciudad Autónoma de Buenos Aires. The City licenses the contents of its
sites under **Creative Commons Attribution 2.5 Argentina** (https://creativecommons.org/licenses/by/2.5/ar/): its terms
at https://buenosaires.gob.ar/inicio/terminos-y-condiciones say "El GCBA licencia todos sus contenidos bajo la licencia
Creative Commons Atribución 2.5 Argentina" (read 2026-12-30), and the agenda's own footer says the same.

© Gobierno de la Ciudad de Buenos Aires. What was changed: only the next fifteen days are kept; each start, given there
as an instant, is written as the hour on Buenos Aires's wall; an exhibition's one hour a day (when its doors open) is
left out and the day kept; its tags are put in our kinds; its words are shortened; pictures are left out (no credit
comes with them). A thing with no point on the map is left out, and `index.json` says how many. It is read from the
list the agenda's own page loads, once a run. The script is `buenosaires.py`.

## France and its neighbours (`fr/openagenda/`)

Source: **"Public events - OpenAgenda"**, published by OpenAgenda at
https://public.opendatasoft.com/explore/dataset/evenements-publics-openagenda/ under the **Open License v1.0**
(Etalab's Licence Ouverte, https://www.etalab.gouv.fr/licence-ouverte-open-licence/). Each file's `read` is when
this job read it. The script is `areaevents.py` on the main branch.

It is many agendas in one. **Four are left out, by name, because they are not lists of things to go to**: a dating
service's meetups, blood drives, a test list and job-centre sessions (`left_out_agendas` in the index, with the
count of each run in `left`). Nothing else is judged: an agenda not named there is shown, and what it wrote is its
own. Also left out and counted: cancelled, online only, no place, and anything outside France's mainland and its
neighbours on the same clock (Switzerland, Belgium, Luxembourg, Monaco).

- `fr/openagenda/index.json`: when it was read, how many records and things, the squares that have a file, what
  was left out and why.
- `fr/openagenda/c/<iy>_<ix>.json`: one square of the map (0.2° north to south, 0.3° east to west;
  `iy = floor((lat + 90) * 5)`, `ix = floor((lng + 180) * 10 / 3)`). `days` holds, for each day with something on,
  the things within 30 km of the square's centre: `n` is how many there were, `events` keeps at most 60, spread
  through the day (see "A day's rows" below). A thing is written in every square it is near. `so: 1` means every
  hour of that day is sold out.
- `fr/openagenda/e/<id>.json`: one thing: its hours in the window (`so: 1` on a sold-out hour), its words, the
  agenda's line on conditions (`pd`), its place, its page on openagenda.com (`u`), the agenda's booking link (`b`),
  whether it is booked (`r`), and the agenda it came from (`ag`). No picture is kept.

The hours are true moments in the source, written here as the hour on the wall in Paris. The rows carry no kind in
the source: one of the agenda's own keywords names it where the word says one thing, a ticket seller's row is
what its seller and its title say (below), and a thing with no kind is `other`. The booking link is the one the
agenda gives; a ticket seller's is a tracking link that pays its publisher.

## What a ticket seller's row is

Three agendas are ticket sellers' (Fnac Spectacles, Shotgun, Seeticket: 2,649 of 8,414 records on 2026-12-20).
Their rows carry no kind, and until that day each was called a `show`. Forty read at random: 30 were shows; 10
were not (dated tickets to parks, exhibitions, club nights), and a basketball game was a "Show" in the app. Now,
where the row's keywords name no kind, in this order:

| Kind | The row says so by | Read on that day's feed |
|---|---|---|
| `night` | its seller: every row of Shotgun, which sells nights out | 20 of 20 at random: club nights, parties, DJ sets (166 rows) |
| `sport` | its title names a sport or a club's season ("Saison 2026/2027"), or the words under it speak of the match | all 46: every one a game or a club's season |
| `expo` | its title says exhibition or permanent collection, or its place's own name begins "Musée" | all 30: 27 true; two operas played in a museum and a family workshop are not |
| `leisure` | its title says ticket, pass, "daté" or entry | all 137: parks, an aquarium, a light trail, a wax museum; an exhibition sold as a "billet simple" lands here |
| `show` | nothing above | 38 of 40 at random: plays, comedy, concerts; a fight night and a workshop were not (2,262 rows) |

A place's name is not read for a sport, a ticket or an exhibition's word: a show at "Arena Futuroscope" or at a
"Parc des Expositions" is a show. A title's "Date" is not "daté". What this cannot do: tell a game whose title is
two towns and whose words say nothing of a match; it stays a `show`.

## The files of a city

- `index.json`: the cities and when each was read.
- `<cc>/<city>/index.json`: the city, when it was read, how many things are on each day, what was left out and why.
- `<cc>/<city>/<day>.json`: the things on that day on the city's own clock. `n` is how many there were; `events`
  keeps at most 120 of them: first the ones with an hour (`s`, `e`: local time; `more`: how many more hours that
  day; `s2`, `e2`: the next of them), then the ones that run for days (`to`: their last day). `u` is the thing's
  page at the source.
- `<cc>/<city>/e/<id>.json`: one thing: its hours in the window, its words (`x`), its price line (`pd`), its place,
  its page at the source (`u`), the link the source gives for booking or more (`b`), whether it must be booked (`r`:
  must, should, or empty), its picture and the picture's credit (`img`, `ic`).

## A day's rows

Today is written by the clock of the run (four runs a day): an hour already over is not counted, so a show with an
afternoon and an evening hour is the evening's row by the evening's run, a thing whose hours are all over is not on
any more, and `n` is what is still on or ahead. The days after are whole.

A busy day keeps a part of its rows. They are spread through the day: in turn the evening's (from 17:00), the
afternoon's, the evening's again, the morning's; within a part of the day in turn from each of its hours; within an
hour in turn from each kind. (Taken by hour alone, a busy day's rows were all the morning's: near Paris on
2026-12-20, 175 of 539 things began in the evening and 2 of the 60 kept did.) The things that run for days with no
hour are taken in turn from each kind, the one that ends first leading.

Kinds (`k`): music, theatre, dance, comedy, circus, film, expo, festival, walk, talk, workshop, sport, food, fair,
night, nature, kids, show, community, leisure, other. Price (`p`): free, paid, cond (free on a condition), or empty.

## One row a thing

A calendar of many agendas lists some things more than once: a museum's visit four times in its own agenda, a
ballet three times, one show by two ticket sellers. Read on 2026-12-20 in seven French cities' rows for the day:
38 of 324 were a thing already in the list (20 of 60 near Lille).

Two rows of one day are one thing when they start at the same hour (or neither has an hour), stand within 150
metres of each other, and carry one name: the same words (no case, no accents, no signs), or, for a thing with an
hour, a name of two words or more whose words are all in the other's ("CHANTAL LADESOU" and "Chantal Ladesou -
Forever"). A number tells two apart ("Atelier 1", "Atelier 2"), and so does a word: two exhibitions of one artist in
one gallery are two. A seller's ticket sorts for one place and hour ("2 days", "4 days") become one row.

The listing kept is the one with a link to book; then the one whose agenda names its kind; then the one not
written all in capitals; then the one that says more; then the lower id. A day's `n` counts each thing once; `twice`
says how many listings went that day, and the index's `listed_twice` how many in the whole run (a listing a day).
The other listing's own file is still written when another day keeps it.

Read before it was switched on: of the merges made on a longer and a shorter name over the whole country (110
pairs of listings), forty were read at random and all were one thing.

## What these files cannot tell you

- Whether a thing was cancelled or changed after `read`. The page at the source is the word on that.
- The hours of a long run on a given day: the source gives its first and last day only.
- How good a thing is. The source has no such number, so nothing here is ranked by it.
- The hours are the hours on the wall in the city, as the source writes them.
- A picture's address (`img`) is a fact of the calendar; the picture itself is its maker's (`ic` is the credit the
  source gives). The licence above covers the calendar, not the pictures.
