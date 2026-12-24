# tenthousand

A small web library of 71 old novels, called "Ten Thousand a Year", in which every sum of money is told in the reader's own pay. It is for people who read Austen, Dickens or Wharton and want to know what a thousand pounds of debt meant.

> **Unfinished.** Most of the library opens only with a ticket, and tickets can be bought only with worthless coins of a private Monero practice chain that the program starts itself. There is no way to connect a real wallet yet.

## What it does

- You type what you earn and where you live. The library answers with the person in the novels who lived like you, with what rent, dinners, clothes and servants cost then, and with scenes in which a sum of the same weight changes hands.
- A sum is weighed against what an ordinary person earned in a full year, in that country, in the year of the story. From this it becomes money of today where you live, and time you would work for it.
- The novels can be read in the browser with a note beside each sum, reckoned for you, and taken home as an e-book (EPUB) with these notes.
- You can bring a book of your own as plain text or EPUB and get the same notes. That book is not sent anywhere.
- What you earn stays in the browser. Reckoning and searching happen there, and every reader loads the same index, so requests do not tell your pay. No access log is kept.
- The library holds about 5,200 sums, 169 people with an income and 210 prices, all with exact quotations. Three novels are free to read (Pride and Prejudice, A Christmas Carol, Ragged Dick). For the others a ticket is needed; everything about money is free for all.
- A ticket is a random code with a Monero address of its own. Any amount buys time in proportion. The server stores only a hash of the code.

Limits:

- Years of the stories are estimates. British wages before 1930 are rough guide values, rounded and joined by straight lines; American wages before 1860 are estimated from one series of day wages. Today's wages are those of 2025.
- A program finds the sums. In a sample of 100, four were read wrongly; three of those causes are mended. Sums it misses were not counted.
- Whoever runs the server could see which book a ticket opens.
- The pages need JavaScript. They were seen in Chrome, and three of them in Firefox. The e-book was never opened on a real e-reader.
- The site answers only on 127.0.0.1 and refuses other host names.

## Requirements

- Python 3.12 with [segno](https://github.com/heuer/segno) 1.6.6 for the square codes.
- [Monero](https://github.com/monero-project/monero) command line programs `monerod` and `monero-wallet-rpc`. The library does not start without them.
- A current browser with JavaScript.
- [Node.js](https://github.com/nodejs/node) only for the JavaScript tests and for building the library again.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/books-and-reading/tenthousand
python3 -m pip install --target vendor -r requirements.txt
export MONERO_DIR=/absolute/path/to/monero        # the folder with monerod and monero-wallet-rpc
```

## Usage

```sh
python3 start.py                 # then open http://127.0.0.1:29150 ; Ctrl+C stops everything
python3 start.py --fresh         # forget all tickets and practice coins first
```

The first start takes up to a minute, because it makes a private chain and mines practice coins. Then:

- Type your pay and press "Find me in a book".
- Open "The shelves", choose Ragged Dick, and press "Read it".
- Open "Ticket", press "Get a ticket", then "Pay with practice coins". Keep the code; nobody can look it up for you.
- Open "Your own book" to bring a book.

Tests:

```sh
python3 -m unittest discover -s tests
node --test "tests/*.mjs"
```

To add a novel, add a line to `library/catalogue.json` (Project Gutenberg number, year of the story, currency) and run `node tools/build.mjs <folder for the texts>`. It downloads missing texts from Project Gutenberg, finds the sums and checks every quotation letter by letter.

## Configuration

| Option or variable | Default | Meaning |
| --- | --- | --- |
| `MONERO_DIR` | `.tools/monero` two folders above this one, in the root of the repository | folder with `monerod` and `monero-wallet-rpc`; give an absolute path |
| `--port` | `29150` | the website; the four ports after it are used by the practice chain and its wallets |
| `--data` | `data` in the repository | tickets and the practice chain |
| `--price` | `0.05` | price of a year in Monero, an example |
| `--fresh` | off | delete the data folder first |

## Third-party

Not under the MIT license are the novels in `library/books/` and the quotations from them (public domain), the wage figures in `library/wages.json` (see their sources), and the fonts in `web/fonts/` (SIL Open Font License 1.1, see [web/fonts/OFL.txt](web/fonts/OFL.txt)). The novels' authors all died before 1956. The texts were changed: the headers and footers of Project Gutenberg were removed, the text was cut into chapters, and sums were marked.

| Name | Link | License |
| --- | --- | --- |
| Texts of 71 novels, prepared by the volunteers of Project Gutenberg | https://www.gutenberg.org | Public domain in the USA; "Project Gutenberg" is a registered trademark (https://www.gutenberg.org/policy/license.html) |
| Bank of England, A millennium of macroeconomic data for the UK (consulted for the general level of British wages 1640 to 1930; the data set is not included, `library/wages.json` has 35 rounded guide values with straight lines between them) | https://www.bankofengland.co.uk/statistics/research-datasets | Not included |
| US Census Bureau, Historical Statistics of the United States, Colonial Times to 1970, series D 718, D 735 and D 780 | https://www.census.gov/library/publications/1975/compendia/hist_stats_colonial-1970.html | Public domain (US government work) |
| OECD, Average annual wages, 2025 | https://www.oecd.org/en/data/indicators/average-annual-wages.html | CC BY 4.0 |
| Abril Fatface, copyright 2011 TypeTogether, reserved font names "Abril" and "Abril Fatface" | https://www.type-together.com | OFL-1.1 |
| Libre Caslon Text, copyright 2018 The Libre Caslon Text Project Authors | https://github.com/thundernixon/Libre-Caslon | OFL-1.1 |
| segno (installed separately) | https://github.com/heuer/segno | BSD-3-Clause |
| Monero (installed separately) | https://github.com/monero-project/monero | BSD-3-Clause |
| Node.js (optional, not included) | https://github.com/nodejs/node | MIT |
| Python | https://www.python.org | PSF-2.0 |

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the short descriptions of books, people and prices; the novels and the quotations from them were written by their authors.

## Disclaimer

This project is not maintained. Issues, pull requests and questions will not be answered, and no updates are planned.
It is provided as is, without warranty of any kind. You use it entirely at your own risk and are solely responsible for how you use it, including compliance with all laws, terms of service and licenses that apply to you. SaibotiX accepts no liability for any damage, loss or legal consequence arising from its use.
SaibotiX has no formal education, licence or professional qualification in law, finance, medicine, security, cryptography or any other field this project touches. Nothing in it is legal, tax, financial, investment, medical, security or other professional advice, and nobody should make a decision because of it. Ask a qualified professional.
Everything in it, including texts, figures and results, may be wrong, incomplete or out of date and was not independently checked. No promise is made that it is correct, secure, lawful in your country or fit for any purpose.
Whoever runs, changes or passes on this project does so as its operator and is alone responsible for it: for its content and its users, for data protection, permits, taxes and age limits, and for any money or data it handles.
All of this applies as far as the law allows. If one part of it does not hold, the rest still does.
The old wages are rough guide values and the comparisons with today's pay are a way of reading novels, not economic data. Whether a novel is free of copyright in your country is for you to check.
Names of third-party projects, products and services are used only to identify them. This project is not affiliated with or endorsed by any of them.

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licenses as listed above.
