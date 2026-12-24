# injoeshouse

In Joe's House: put a hundred into a real bank and ask every single one where it is now, in a neighbour's house, a farm, a government's debt or the till; then stand in the queue on the day everybody wants it back. For people who have a bank account and wonder what the bank does with it.

## What it does

- Finds a bank by name, also by former names, among 16,801 American banks and 107 European banking groups. The banks' own reports are included: 283,883 American reports from 1992 to 30 September 2026, and the European ones of 30 June 2025.
- Shows your hundred as a hundred lit windows of a small town at night. Each can be asked where it is lent and for how long. Those whose borrower has stopped paying are dark.
- **The queue**: how far the bank's cash and the bonds it could sell reach when everybody wants the money back, with a place in the queue for you and the cover of deposits on the same screen.
- **The year**: where one dollar of the bank's income went.
- **Six questions** for reading the report of any bank, and the same bank through the years.
- **Is mine covered?** Adds up your accounts by bank, also when two names on two cards are one bank, against the limit of the FDIC (250,000 dollars) or of the EU (100,000 euros).
- Walks to towns worth seeing, and the banks that were closed since 1993.
- No account, no log, nothing stored. The reports lie in 128 files of about 130 banks each, so whoever runs the page could see which file was fetched, not which bank you opened. What you type stays in the browser.

Limits:

- It explains reports. It gives no rating and no forecast, and it is no advice for or against any bank.
- Money in a bank has no name on it; your hundred is spread like the whole. No window is a real person.
- What a report does not say is shown as "not said". European reports say less than American ones, and there will be no newer ones from this source.
- Credit unions, British and Swiss banks and small European savings banks are missing. App names such as Chime are not found, because the official list does not hold them.
- The queue leaves out pledged bonds, borrowing from the central bank and taxes on losses. For years before 1994, and for savings banks until 2011, the present price of bonds is not in the reports.
- Tried in Firefox and headless Chrome. A screen reader, Safari, a real phone and printing were never tried.

## Requirements

- Python 3.12, standard library only, to serve the page.
- A browser from 2023 or later.
- Only for the tests of the arithmetic: [Node.js](https://github.com/nodejs/node).
- Only for fetching newer reports: `curl` and about 400 MB of disk space.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/stocks-and-money/injoeshouse
```

There is nothing to build. The clone is about 40 MB, because the reports are included.

## Usage

```sh
python3 start.py                 # then open http://127.0.0.1:30400; Ctrl+C stops it
python3 start.py --port 30401    # if the port is taken
```

Type the name on your bank card, open the bank, touch some windows, then go on to the queue.

Tests:

```sh
node --test tests/model.test.mjs          # the arithmetic
python3 -m unittest discover -s tests     # the data files and the server
```

To take in a newer American quarter (the last argument of `fetch.py` is its last day), fetch and build again into the same folder. An interrupted download goes on where it stopped:

```sh
python3 tools/fetch.py FOLDER 20261231
python3 tools/build_us.py FOLDER web/data
python3 tools/build_eu.py FOLDER web/data
python3 tools/build_walks.py web/data
```

`fetch.py` as a whole was tried for two report days only; the included files were made with the same requests step by step. The dates named in the texts of the page have to be changed by hand.

To put the page on a public site, serve `web/` as static files with the headers set in `start.py`.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `30400` | port on 127.0.0.1 |

The server listens on 127.0.0.1 only. There are no environment variables and no settings file.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Atkinson Hyperlegible (`web/fonts/atkinson-*.woff2`) | https://www.brailleinstitute.org/freefont/ | OFL-1.1, see `web/fonts/OFL-AtkinsonHyperlegible.txt` |
| European Banking Authority, EU-wide transparency exercise 2025 (`web/data/eu.json.gz`) | https://www.eba.europa.eu | Reproduction authorised if the source is acknowledged |
| FDIC BankFind Suite API (`web/data/us/` and the other files in `web/data/`) | https://api.fdic.gov/banks/docs/ | Public domain (work of the United States government) |
| Node.js (tests only, not included) | https://github.com/nodejs/node | MIT |
| Young Serif (`web/fonts/youngserif.woff2`) | https://github.com/noirblancrouge/YoungSerif | OFL-1.1, see `web/fonts/OFL-YoungSerif.txt` |

These files are not under MIT:

- `web/data/eu.json.gz`. Source: European Banking Authority, EU-wide transparency exercise 2025, data of 30 June 2025. The figures were selected and summed up here; the EBA has not checked the result.
- `web/data/us/` and the lists beside it are computed from data of the Federal Deposit Insurance Corporation, which is in the public domain. The FDIC does not endorse this project.
- `web/fonts/` is under the SIL Open Font License 1.1. Copyright 2020 Braille Institute of America, Inc.; copyright 2023 The Young Serif Project Authors.

What the page says about Silicon Valley Bank follows the Federal Reserve's review of 28 April 2023. What it says about cover follows the FDIC's "Your Insured Deposits" and Directive 2014/49/EU, articles 6 to 8.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the texts and drawings of the page. The bank data are the published reports.

## Disclaimer

This project is not maintained. Issues, pull requests and questions will not be answered, and no updates are planned.
It is provided as is, without warranty of any kind. You use it entirely at your own risk and are solely responsible for how you use it, including compliance with all laws, terms of service and licenses that apply to you. SaibotiX accepts no liability for any damage, loss or legal consequence arising from its use.
SaibotiX has no formal education, licence or professional qualification in law, finance, medicine, security, cryptography or any other field this project touches. Nothing in it is legal, tax, financial, investment, medical, security or other professional advice, and nobody should make a decision because of it. Ask a qualified professional.
Everything in it, including texts, figures and results, may be wrong, incomplete or out of date and was not independently checked. No promise is made that it is correct, secure, lawful in your country or fit for any purpose.
Whoever runs, changes or passes on this project does so as its operator and is alone responsible for it: for its content and its users, for data protection, permits, taxes and age limits, and for any money or data it handles.
All of this applies as far as the law allows. If one part of it does not hold, the rest still does.
Real banks are named only because the figures come from their published reports. The windows, the queue and the run on the bank are arithmetic and pictures to explain how banks work, the same for every bank. They do not say or suggest that any bank is unsafe, badly run, short of money or about to fail. The figures were selected and computed by a program and may contain errors; only the original reports count. Do not move money because of this page.
Names of third-party projects, products and services are used only to identify them. This project is not affiliated with or endorsed by any of them.

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licenses as listed above.
