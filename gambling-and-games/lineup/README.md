# lineup

"The Line-Up", a self-hosted website for testing a suspicion about your own life: headaches after red wine, rain at every weekend, always the same person on the night shift. Your record is hidden among 19 made by pure luck, as in a police line-up, and people who do not know the question say which one stands out.

## What it does

- You keep a record in your browser (one tap on the days when it happens, or numbers you type in), or start from made-up data. Eight kinds of question are possible: one thing following another, always the same weekday, bunches, more and more often, two groups compared, always the same one, streaks, and a direction.
- The program makes 19 more records by luck from the same material and hides yours among them. Friends look at the 20 pictures through a link, or twelve strangers do as a jury. When you end it, the envelope is opened and you see where the looks fell.
- Only shapes leave your browser: never the question, names, dates or units. The place of the real picture is sealed with a hash before the first look, and opening ends the looking.
- The verdict is a rank among twenty. If everything is luck, the real picture stands alone on top at most one time in twenty.
- Fourteen famous suspicions with real data to try, among them births on Friday the 13th, lottery numbers, Rudolf Wolf's dice and global temperature.
- A jury costs "eyes". You earn them by looking honestly at the cases of others, or buy them.

"It stood out" does not mean "it is the cause", and nothing here is advice about health.

Limits:

- Eyes can be bought only with worthless coins of a private Monero practice chain; no real wallet can be connected. Earning them works without it.
- In practice, computer jurors, marked as such, fill the juries. With real visitors a jury fills only if enough people look.
- Luck made by shuffling is too simple for things that last for days by nature, and two weekly habits can meet without having to do with each other.
- Whoever runs the site could work out which picture is likely the real one. The test pictures for jurors are 84 fixed sheets, so a program could learn them and earn eyes.
- Your record lies only in your browser. Saving and bringing back a copy was built but not tried.
- Used in headless Chrome and, in part, Firefox. Real records over weeks, phones, screen readers, many visitors, macOS and Windows were not tried.

## Requirements

- Python 3.12.
- A current browser with JavaScript.
- For the practice payments: `monerod` and `monero-wallet-rpc` from [Monero](https://github.com/monero-project/monero).
- [Node.js](https://github.com/nodejs/node) only for some of the tests and for making the test pictures again.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/gambling-and-games/lineup
```

There is nothing to build. The one Python package it needs, segno, is in `vendor/`.

## Usage

```sh
python3 start.py --no-money                      # everything but buying eyes
python3 start.py --monero /path/to/monero        # with the till, on a private practice chain
python3 start.py --no-money --no-practice        # for real visitors: no computer jurors, no example cases
```

Then open http://127.0.0.1:29550 ; Ctrl+C stops everything. Mark nine days on the first page, look at "Famous suspicions", then choose "Put my suspicion to the test", any kind, "Show me with made-up data", "Make the line-up" and "Let others look".

The site listens on 127.0.0.1 only. For other people, put a reverse proxy with https in front of it; browsers seal the envelope only over https or on the same computer. This was not tried.

Tests:

```sh
python3 -m unittest discover -s tests
node --test "tests/*.mjs"
```

`tools/hall.py <folder>` builds the famous suspicions in `web/hall.json` from the original data files, which you download yourself from the addresses at the top of that script. `node tools/sheets.mjs` makes the test pictures.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--no-money` | off | start nothing of Monero |
| `--no-practice` | off | without computer jurors, example cases and practice coins |
| `--monero` | `.tools/monero` two folders above this one, in the root of the repository | folder with `monerod` and `monero-wallet-rpc` |
| `--data` | `data` in the repository | folder for everything that is kept |
| `--fresh` | off | delete the data folder first |

Fixed in the code: port 29550 (`PORT` in `start.py`), ports 29552 to 29555 for Monero, and in `lineup/court.py` the size of a jury (`JURY`, 12), the example price of 0.0005 XMR for one eye (`PRICE`) and the 90 days after which a case is deleted (`KEEP`).

## Third-party

Not under the MIT license are the figures in `web/hall.json` and `tools/hall.py` that come from the sources below, the fonts `web/head.ttf` and `web/text.ttf` (SIL Open Font License 1.1, see [web/FONTS-LICENSE.txt](web/FONTS-LICENSE.txt)) and `vendor/` (BSD-3-Clause). The figures were selected, counted or averaged; `tools/hall.py` shows how.

| Name | Link | License |
| --- | --- | --- |
| US births 2000 to 2014, Social Security Administration, prepared by FiveThirtyEight | https://github.com/fivethirtyeight/data/tree/master/births | CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) |
| English league results 2015/16, openfootball | https://github.com/openfootball/football.json | CC0-1.0 |
| Powerball winning numbers, State of New York open data | https://data.ny.gov/d/d6yy-54nr | License not established |
| Daily rain in Central Park and global temperature, NOAA | https://www.ncei.noaa.gov | Public domain (US government work) |
| Earthquake catalogue, US Geological Survey | https://earthquake.usgs.gov/earthquakes/search/ | Public domain (US government work) |
| Euro reference rates, European Central Bank | https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/ | Free to reuse when the source is named |
| Report of the Presidential Commission on the Space Shuttle Challenger Accident, 1986 | https://www.nasa.gov/history/rogersrep/v1ch6.htm | Public domain (US government work) |
| Rudolf Wolf's dice, 1882; Charles Darwin's maize, 1876; Ladislaus von Bortkiewicz's horse kicks, 1898 (as given in the R package pscl) | https://archive.org, https://www.gutenberg.org/ebooks/4346, https://vincentarelbundock.github.io/Rdatasets/doc/pscl/prussian.html | Public domain |
| Sofia Sans, copyright 2019 The Sofia Sans Project Authors | https://github.com/lettersoup/Sofia-Sans | OFL-1.1 |
| segno 1.6.6, copyright Lars Heuer (in `vendor/`, license text in [vendor/segno-1.6.6.dist-info/licenses/LICENSE](vendor/segno-1.6.6.dist-info/licenses/LICENSE)) | https://github.com/heuer/segno | BSD-3-Clause |
| Monero (installed separately) | https://github.com/monero-project/monero | BSD-3-Clause |
| Node.js (optional, not included) | https://github.com/nodejs/node | MIT |
| Python | https://www.python.org | PSF-2.0 |

The method was described by Buja, Cook, Hofmann, Lawrence, Lee, Swayne and Wickham in 2009; the R package nullabor implements it for researchers. No code of it is used.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the texts about the famous suspicions; the figures in them come from the sources named there.

## Disclaimer

This project is not maintained. Issues, pull requests and questions will not be answered, and no updates are planned.
It is provided as is, without warranty of any kind. You use it entirely at your own risk and are solely responsible for how you use it, including compliance with all laws, terms of service and licenses that apply to you. SaibotiX accepts no liability for any damage, loss or legal consequence arising from its use.
SaibotiX has no formal education, licence or professional qualification in law, finance, medicine, security, cryptography or any other field this project touches. Nothing in it is legal, tax, financial, investment, medical, security or other professional advice, and nobody should make a decision because of it. Ask a qualified professional.
Everything in it, including texts, figures and results, may be wrong, incomplete or out of date and was not independently checked. No promise is made that it is correct, secure, lawful in your country or fit for any purpose.
Whoever runs, changes or passes on this project does so as its operator and is alone responsible for it: for its content and its users, for data protection, permits, taxes and age limits, and for any money or data it handles.
All of this applies as far as the law allows. If one part of it does not hold, the rest still does.
Names of third-party projects, products and services are used only to identify them. This project is not affiliated with or endorsed by any of them.

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licenses as listed above.
