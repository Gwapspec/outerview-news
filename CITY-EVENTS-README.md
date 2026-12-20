# What is on in a city, from the city's own open calendar

This branch is written by `cityevents.py` on the main branch (workflow `events.yml`), four times a day. It is
rewritten each run, so it holds only the next fifteen days.

## Paris

Source: **"Que faire à Paris ?"**, the City of Paris's own agenda, published by the Direction de la Communication of
the Ville de Paris at https://opendata.paris.fr/explore/dataset/que-faire-a-paris-/ under the **Open Database
License (ODbL) 1.0** (https://opendatacommons.org/licenses/odbl/).

© Ville de Paris, Que faire à Paris. The files here are a database derived from it and are offered under the same
licence, ODbL 1.0. The script that makes them is `cityevents.py` on the main branch: that is the whole method.

## The files

- `index.json`: the cities and when each was read.
- `<cc>/<city>/index.json`: the city, when it was read, how many things are on each day, what was left out and why.
- `<cc>/<city>/<day>.json`: the things on that day on the city's own clock. `n` is how many there were; `events`
  keeps at most 120 of them, taken in turn from each kind: first the ones with an hour (`s`, `e`: local time; `more`:
  how many more hours that day), then the ones that run for days (`to`: their last day). `u` is the thing's page at
  the source.
- `<cc>/<city>/e/<id>.json`: one thing: its hours in the window, its words (`x`), its price line (`pd`), its place,
  its page at the source (`u`), the link the source gives for booking or more (`b`), whether it must be booked (`r`:
  must, should, or empty), its picture and the picture's credit (`img`, `ic`).

Kinds (`k`): music, theatre, dance, comedy, circus, film, expo, festival, walk, talk, workshop, sport, food, fair,
night, nature, kids, community, leisure. Price (`p`): free, paid, cond (free on a condition), or empty.

## What these files cannot tell you

- Whether a thing was cancelled or changed after `read`. The page at the source is the word on that.
- The hours of a long run on a given day: the source gives its first and last day only.
- How good a thing is. The source has no such number, so nothing here is ranked by it.
- The hours are the hours on the wall in the city, as the source writes them.
- A picture's address (`img`) is a fact of the calendar; the picture itself is its maker's (`ic` is the credit the
  source gives). The licence above covers the calendar, not the pictures.
