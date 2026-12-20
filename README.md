# The depth read

One small file a day: what an English reader gets from https://outerview.world for five jobs in twenty cities
(news that can be read, what is on this week, where to stay, where to eat, the fare to get there). Written by
`depth.yml` on the `main` branch with `depth.mjs`, by the site's public API alone.

- `latest.json`: the last read.
- `YYYY-MM-DD.json`: the read of that UTC day (the later read of a day replaces the earlier).

Each file holds `total` (the sums, the cities with nothing on, the cities with few places to stay) and `rows`
(one per city). The numbers are counts of what the app answered at that moment; they judge nothing.
