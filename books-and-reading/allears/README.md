# allears

"All Ears", a self-hosted website for reading a story aloud together, for families, friends and grandparents far away. Each phone shows only its holder's own lines and the words to listen for, so nobody has the book and everybody has to listen.

## What it does

- One person lays a table and gives its name (three words and a number) to the others. Everybody opens it on their own phone. Up to twelve people can sit at a table, and several can share a phone.
- You choose a story and how long you want to read. The program cuts the story over the readers, keeps the voice of a character with one person where it can, shares the words evenly, and looks for a good place to stop. You can go on another day.
- People who have just learnt to read get short, easy sentences out of the same text. "Easy" is a count of words and letters, not a teacher's judgement.
- Computer readers can fill empty chairs, so it can be tried alone. They are marked as such.
- At the end the book is opened: the whole story with the name of the reader beside every line.
- Ten stories are included, nine in English and one in German, among them A Christmas Carol, A Mad Tea-Party and The Tale of Peter Rabbit. You can also paste a text of your own.
- There are no accounts and no visitor log. The name of a table is the only key to it.

Limits:

- A table is cleared after a day unless it is paid for. Payment works only with worthless coins of a private Monero practice chain, where a button pays for you. No real wallet can be connected.
- Whoever runs the site can read everything on a table, also pasted texts and the names people typed.
- Who speaks each line was worked out by rules and by an AI, and may be wrong in places. In a pasted text only speakers named beside the quote are found, and this cannot be corrected by hand.
- Over plain http on a home network phones may go dark by themselves; the screen can be kept awake only over https or on the same computer.
- Tried in headless Chrome and Firefox with computer readers. Real people, real phones, a real child, Safari, screen readers and joining over a home network were not tried.

## Requirements

- Python 3.12.
- A current browser with JavaScript on each phone.
- For tables that stay longer than a day: `monerod` and `monero-wallet-rpc` from [Monero](https://github.com/monero-project/monero).

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/books-and-reading/allears
```

There is nothing to build. The one Python package it needs, segno, is in `vendor/`.

## Usage

```sh
python3 start.py --no-money                      # every table is free for a day
python3 start.py --monero /path/to/monero        # with practice payments, so that tables can stay
```

Then open http://127.0.0.1:29400/ ; Ctrl+C stops everything. Press "Try it alone" to begin. To try two readers on one computer, open the address of a table in a second browser or a private window, because one browser counts as one phone.

To let phones in the house join, give the address of this computer in your home network:

```sh
python3 start.py --no-money --listen 192.168.1.20
```

Everybody in that network can then open the site.

Tests: `python3 -m unittest discover -s tests`.

A story is a text file in `library/`: a head with title, author, source and people, a line `---`, and the text. `{alice}` before a quote says who speaks it.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--no-money` | off | start nothing of Monero |
| `--monero` | `.tools/monero` two folders above this one, in the root of the repository | folder with `monerod` and `monero-wallet-rpc` |
| `--listen` | `127.0.0.1` | address to listen on |
| `--data` | `data` in the repository | folder for everything that is kept |
| `--fresh` | off | delete the data folder first |

Fixed in the code: port 29400 (`PORT` in `start.py`), ports 29402 to 29405 for Monero, the free day (`FREE` in `allears/table.py`), and the example price of 0.01 XMR for thirty days (`PRICE` in `allears/till.py`).

## Third-party

Not under the MIT license are the stories in `library/` (public domain; each file names its source), the fonts in `allears/web/` (SIL Open Font License 1.1, see [allears/web/fonts-license.txt](allears/web/fonts-license.txt)) and `vendor/` (BSD-3-Clause). To the stories were added marks for who speaks, the list of people and a short note.

| Name | Link | License |
| --- | --- | --- |
| Nine stories from Project Gutenberg (ebooks 11, 46, 269, 902, 2591, 7256, 12122, 14522, 14838) | https://www.gutenberg.org | Public domain in the USA; "Project Gutenberg" is a registered trademark (https://www.gutenberg.org/policy/license.html) |
| Die Bremer Stadtmusikanten, Brothers Grimm, 7th edition, 1857, from Wikisource | https://de.wikisource.org | Public domain |
| Literata, copyright 2017 The Literata Project Authors | https://github.com/googlefonts/literata | OFL-1.1 |
| Andika, copyright 2004-2022 SIL International, reserved font names "Andika" and "SIL" | https://software.sil.org/andika/ | OFL-1.1 |
| IM Fell Types, copyright 2010 Igino Marini | https://iginomarini.com/fell/ | OFL-1.1 |
| segno 1.6.6, copyright Lars Heuer (in `vendor/`, license text in [vendor/segno-1.6.6.dist-info/licenses/LICENSE](vendor/segno-1.6.6.dist-info/licenses/LICENSE)) | https://github.com/heuer/segno | BSD-3-Clause |
| Monero (installed separately) | https://github.com/monero-project/monero | BSD-3-Clause |
| Python | https://www.python.org | PSF-2.0 |

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. The marks for who speaks and the notes on the stories were made with AI too; the stories were written by the authors named in them.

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
