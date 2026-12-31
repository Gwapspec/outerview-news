# What travellers wrote

`voyage.jsonl`: one place to stay, eat or drink a line, where a Wikivoyage guide lists it with words about it and Overture
Maps holds a business of the same kind, under the same name, on the same spot. Made once a month by `places/voyage.py`
on the `main` branch.

- `id`, `name`, `shelf`, `sub`, `lat`, `lng`, `addr`, `locality`, `website`, `phone`, `brand`, `conf`, `source`: Overture Maps
  Foundation (CDLA-Permissive-2.0, Apache-2.0, CC0).
- `w`: what the guide says about the place. `p`: its price as written there. `e`: the day an editor last looked at the
  listing, where the guide says it. `a`: the guide's page, at `https://en.wikivoyage.org/wiki/<a>`. `ln`: the
  place's name in the guide. `m`: metres between the guide's spot and Overture's.
- `in`: our cities it stands in, the nearest first, each with its score there.

## The words (`w`, `p`)

They are the work of Wikivoyage's contributors, from the English Wikivoyage (https://en.wikivoyage.org), and are
available under the Creative Commons Attribution-ShareAlike 4.0 licence
(https://creativecommons.org/licenses/by-sa/4.0/). Each page's authors are listed in the history of that page.

**Changed here:** shortened. Whole sentences are kept from the start, 600 letters at most; the words end before the
first template, footnote or picture; links, bold and italics are written as plain words. Nothing is rewritten and
nothing is added. This shortened text is available under the same licence.

Wherever you show them: link the guide's page, name the licence, and say they were shortened.

## What it does not know

A price is as written on the day in `e`, or on a day nobody wrote down: it can be years old. A listing whose own words
say the place closed is left out; a place that closed without a word in the guide is here until Overture marks it shut.
