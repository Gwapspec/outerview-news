# OuterView: public holidays

Written once a week by `places/holidays.py` on the `main` branch (the workflow `holidays.yml`).

- `holidays/<CC>.json`: one country's public holidays this year and next. Each day is `{"d": "YYYY-MM-DD", "n":
  {language: name}}`, the country's own language first.
- `holidays/index.json`: when it was made, the library's version, the years, and how many days each country has.

A date the library marks "(estimated)" (holidays that follow the moon, announced late) keeps that word in its name.

## Source and licence

The dates and names come from **holidays** (https://github.com/vacanza/holidays), under the MIT License. Its file
header names the copyright holders: the Vacanza Team and individual contributors (see its CONTRIBUTORS file),
dr-prodigy (2017-2023) and ryanss (2014-2017). The licence's full text, whose notice goes with every copy of the
software: https://github.com/vacanza/holidays/blob/dev/LICENSE
