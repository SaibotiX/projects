# thieves-supper

A party game of temptation for three to eight friends, played in the browser: a purse of coins lies on the dinner table, the candle goes out, and anyone may take it. Afterwards the table knows for certain that one of you did it, and nobody, the game included, knows who.

> **Unfinished.** It plays only on one computer, with worthless coins on a private Monero chain: the server listens on 127.0.0.1 and refuses every other host name, so friends on their own devices cannot join yet. There is no way to play for real coins.

## What it does

- You play alone with four computer guests, or with friends in several tabs of the same browser, who join with a five-letter code. A supper has five rounds and takes about ten minutes.
- Everyone puts in the same stake (5, 10 or 20 play coins), which makes five purses. In the dark each player keeps still or takes the purse, and may leave an unsigned note.
- If nobody takes it, the purse goes into the common pot. One hand: it is gone and a mark is shown. Two or more hands collide, and the purse joins the next one.
- After a theft everybody points at someone. Whoever has the most votes, at least two, is searched and has to show their mark. If it fits a theft, all that loot returns to the pot and they lose their share. If not, they are clean, but their mark is now known. Refusing or being away counts as being caught.
- At the end those never caught share the pot. Loot never traced stays with the thief, who may prove it was them or never tell. There is no house cut, and nothing in the game is random.
- Monero's cryptography keeps the secret: a ring signature proves "one of these people", its key image is the mark, and the loot goes to a one-time address made in the thief's browser. The choice itself travels through a dining cryptographers protocol, in which every browser sends a slip of equal length.
- Each player can set limits of their own for stake, loss and minutes. A looser one counts only after 24 hours.

Limits:

- The house holds the stakes during supper and must be trusted with them, though not with the secret. Offering the game for real money is gambling and needs a licence in most countries.
- All other players together, or a server that controls all others, can work out what one player did. The computer guests run in the server, so with fewer than three people at the table the secret is not kept from it.
- Anyone can spoil rounds with nonsense slips; it looks like hands meeting, and nobody can say who did it.
- The table words, which friends compare to rule out a server between them, have 30 bits: enough against chance, not against a server that searches for a match.
- One browser can hold about five tabs of the game.
- Tables live in memory. Stopping the program ends running suppers without a payout, and a table is cleared after 45 minutes without a change.
- The cryptography was written for this game, is not constant time and has been reviewed by nobody.
- Never tested: play over a real network, browsers other than Firefox, a supper with real people.

## Requirements

- Python 3.12 or later. No Python packages are needed.
- `monerod` and `monero-wallet-rpc` from the [Monero command line tools](https://www.getmonero.org/downloads/). Tried with 0.18.5.5.
- A current browser with JavaScript. Tried with Firefox only.
- The ports 28400 to 28403 free on 127.0.0.1.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptography/thieves-supper
```

Unpack the Monero command line tools into any folder.

## Usage

```sh
MONERO_DIR=/path/to/monero python3 play.py
```

Then open http://127.0.0.1:28400. The program starts a private chain with worthless coins, keeps it in `data/` and stops it on Ctrl-C. If that chain is ever damaged, stop the game and delete `data/`.

Tests, with the game stopped because they use its ports:

```sh
python3 -m unittest discover -s tests
python3 tests/simulate.py 150        # how suppers of computer guests end
```

The first command also needs Firefox, the ports 28404 and 28410, and the Monero programs in `../../.tools/monero`, seen from this folder; the tests do not read `MONERO_DIR`. `simulate.py` needs none of these.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `MONERO_DIR` | `../../.tools/monero`, seen from this folder | folder with `monerod` and `monero-wallet-rpc` |

The ports are fixed in the code: 28400 for the page (`supper/web.py`), 28401 and 28402 for the node and 28403 for the wallet (`supper/house.py`).

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Alegreya (font), Copyright 2011 The Alegreya Project Authors | https://github.com/huertatipografica/Alegreya | OFL-1.1 |
| IM Fell (font), Copyright (c) 2010 Igino Marini | https://iginomarini.com/fell/ | OFL-1.1 |
| Firefox (tests only) | https://github.com/mozilla-firefox/firefox | MPL-2.0 |
| Monero | https://github.com/monero-project/monero | BSD-3-Clause |

The font files in `web/fonts/` are not under the MIT license. Their license texts are next to them: `alegreya-OFL.txt` and `fell-OFL.txt`. Monero and Firefox are not part of this repository.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI.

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
