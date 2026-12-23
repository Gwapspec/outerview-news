# The places people know

`known.jsonl`: one hotel, restaurant, cafe, pub or bar a line, where Wikidata and Overture Maps agree on its name and its
spot. Made once a month by `places/known.py` on the `main` branch.

- `id`, `name`, `shelf`, `sub`, `lat`, `lng`, `addr`, `locality`, `website`, `phone`, `brand`, `conf`, `source`: Overture Maps
  Foundation (CDLA-Permissive-2.0, Apache-2.0, CC0).
- `wd`, `n`: its Wikidata item, and how many languages of Wikipedia have an article about it; `is`: what
  Wikidata says it is (CC0).
- `f`, `t`, `a`, `l`, `lu`: its picture on Wikimedia Commons: the file, a 960-pixel copy, its author, its licence, the
  licence's page. The licence is the picture's own: name the author and the licence wherever it is shown.
- `in`: our cities it stands in, the nearest first, each with its score there.
