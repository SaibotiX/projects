# smallprint

A register of what 132 big American companies say in their yearly reports: for every sentence it knows the year it was first said, the years it was reworded and the year it went missing. It is a website for people who own shares, work at one of these companies or are curious.

## What it does

- Covers 3,001 yearly reports (Form 10-K) filed from 1994 to September 2026. The texts are in the repository; nothing is fetched while it runs.
- **A company's page** shows what is new in the latest report, what is no longer said, what changed from "could" to "did", and the whole report coloured by the age of its sentences.
- **Search** finds a word or phrase in all companies and shows who said it first. A company may have used a word before its oldest report in the register; the page says so.
- Every sentence links to the original at the US Securities and Exchange Commission (SEC).
- Ten companies are open to everybody. The others open with a ticket that is paid with Monero. This works only with practice coins: the program starts a private Monero chain with worthless coins on your computer. There is no connection to the real Monero network.
- No accounts and no log of visitors. Whoever runs the server could still see what is asked for.

Limits that matter:

- The pages never say why a sentence went, and nothing here is advice to buy or sell.
- Sentences are followed by an algorithm. Of 30 random sentences called gone after four years or more, about six were still there in other words, mostly lines with yearly figures. Wrongly joined pairs were not counted.
- Tables, headings and the accounts are left out, also lists that a company set as a table. Reports with too little text are left out and named.
- A year is the year of filing: the report of 2009 tells about 2008.
- The links to sec.gov follow the known pattern but were never tried. The search refuses words that nearly every company uses.
- The server listens on 127.0.0.1 and refuses every other host name. Never tried: a screen reader, a real telephone, many visitors at once.

## Requirements

- Python 3.12 or later and the package `segno`.
- About 100 MB for the repository and 460 MB for the search index.
- A current browser with JavaScript.
- Only for tickets: `monerod` and `monero-wallet-rpc` from the [Monero command line tools](https://www.getmonero.org/downloads/). This was tried on Linux only.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/stocks-and-money/smallprint
python3 -m pip install --target vendor -r requirements.txt
```

## Usage

```sh
python3 start.py --no-money                       # ten open companies and the search over all
MONERO_DIR=/path/to/monero python3 start.py       # with tickets, paid with practice coins
```

Then open http://127.0.0.1:29350. The first start builds the search index, which takes a minute or two. Ctrl+C stops everything.

Things to try: search for "pandemic" and press a company; press a sentence under "No longer said"; open Boeing, "The report, by age", and press a bar of the chart.

A ticket is a code of 20 letters and digits. Any amount buys its share of a year, whenever it comes. Keep the code; the server stores only a hash of it.

Tests: `python3 -m unittest discover -s tests`

To add a company, add a line to `library/companies.txt` (slug, name, trade, SEC number with filing years, `free` if it is open to everybody, how it ended) and run:

```sh
python3 -m pip install --target packages duckdb pyarrow
PYTHONPATH=packages python3 tools/fetch.py texts SLUG
python3 tools/build.py texts SLUG
python3 tools/notices.py
```

A full fetch of all companies reads about 17 GB. The present form of `fetch.py` was run for one company only. Building again changes the numbers of sentences, so old links to a single sentence break.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `29350` | port of the website on 127.0.0.1; the four ports after it must be free too |
| `--data` | `data/` in the repository | tickets, search index and practice chain |
| `--fresh` | off | delete that folder first, with all tickets and practice coins |
| `--no-money` | off | start nothing of Monero; only the open companies and the search |
| `--price` | `0.05` | what a year costs, in Monero |

| Environment variable | Default | Meaning |
| --- | --- | --- |
| `MONERO_DIR` | `../../.tools/monero`, seen from this folder | folder that holds `monerod` and `monero-wallet-rpc` |

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Archivo Narrow (`web/fonts/narrow.woff2`) | https://github.com/Omnibus-Type/ArchivoNarrow | OFL-1.1 |
| DuckDB (only for `tools/fetch.py`, not included) | https://github.com/duckdb/duckdb | MIT |
| KL3M Data, SEC EDGAR Form 10-K Filings, version 1.2, by the ALEA Institute (`library/`) | https://huggingface.co/datasets/alea-institute/kl3m-data-edgar-10-k | CC-BY-4.0 |
| Monero (`monerod`, `monero-wallet-rpc`; not included) | https://github.com/monero-project/monero | BSD-3-Clause |
| Newsreader (`web/fonts/news.woff2`, `web/fonts/newsi.woff2`) | https://github.com/productiontype/Newsreader | OFL-1.1 |
| pyarrow (only for `tools/fetch.py`, not included) | https://github.com/apache/arrow | Apache-2.0 |
| segno 1.6.6 (installed by pip, not included) | https://github.com/heuer/segno | BSD-3-Clause |

The report texts in `library/companies/` and the quotations in `library/notices.json` and `library/notices.txt` are not under the MIT license. They come from "KL3M Data, SEC EDGAR Form 10-K Filings", version 1.2, by the ALEA Institute, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: the texts were cut into sentences, tables and accounts were left out, and the sentences were compared from year to year. The reports were written by the companies and filed publicly with the SEC.

The fonts are under the SIL Open Font License, see [web/fonts/OFL.txt](web/fonts/OFL.txt). Copyright 2020 The Newsreader Project Authors; copyright 2019 The Archivo Narrow Project Authors.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. The report texts were written by the companies that filed them.

## Disclaimer

This project is not maintained. Issues, pull requests and questions will not be answered, and no updates are planned.
It is provided as is, without warranty of any kind. You use it entirely at your own risk and are solely responsible for how you use it, including compliance with all laws, terms of service and licenses that apply to you. SaibotiX accepts no liability for any damage, loss or legal consequence arising from its use.
SaibotiX has no formal education, licence or professional qualification in law, finance, medicine, security, cryptography or any other field this project touches. Nothing in it is legal, tax, financial, investment, medical, security or other professional advice, and nobody should make a decision because of it. Ask a qualified professional.
Everything in it, including texts, figures and results, may be wrong, incomplete or out of date and was not independently checked. No promise is made that it is correct, secure, lawful in your country or fit for any purpose.
Whoever runs, changes or passes on this project does so as its operator and is alone responsible for it: for its content and its users, for data protection, permits, taxes and age limits, and for any money or data it handles.
All of this applies as far as the law allows. If one part of it does not hold, the rest still does.
The companies' texts are quoted from reports they filed publicly. Whether a sentence is called new, changed or gone is the result of a program that is sometimes wrong. It is not a statement about why a company wrote or dropped something, and no accusation against any company or person. Only the original reports at the SEC count. Nothing here recommends buying, holding or selling anything.
Names of third-party projects, products and services are used only to identify them. This project is not affiliated with or endorsed by any of them.

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licenses as listed above.
