# housewins

housewins is roulette and blackjack at your own kitchen table, where the house is you: whatever you lose goes into a savings jar that you can look into but not open before its date. It is a local website for people who like to gamble.

> **Unfinished.** It works with worthless practice coins on a private Monero chain. Playing on Monero's public test network is built in but was never run from start to end, and real coins are not offered at all, because nobody has reviewed the cryptography of the lock.

## What it does

- Half of what you bring to an evening is your hand, half is the bank. At closing the hand goes home and the bank goes into the jar, so the edge of the house becomes a savings rate. There is no operator who could win anything.
- A jar is a Monero wallet. Its key to look stays in the open; its key to spend is locked until midnight of the day on the label, by identity-based encryption to a future round of the public randomness beacon [drand](https://drand.love). In practice mode a clock of the program's own takes drand's place, so that you can jump to that day.
- Each jar has a paper from which it can be opened without the program's data. If you wish, a friend gets a slip: slip and paper together open the jar early.
- Before the first round you see the hash of the seed, and at closing the seed itself. The page Evenings works out every round again.
- You set limits: evenings a week, amount and minutes, with one evening a day at most. Lowering counts at once, raising after seven days once a jar exists.
- A payment is written down before it is sent, so a crash cannot pay twice.

Limits:

- A mistake in `housewins/timelock.py` or `housewins/keys.py` would lose savings for good. No cryptographer has read them. The format of the lock is our own; drand's tool tlock cannot read it.
- Until closing, the coins lie in a wallet on your own computer without a password, and a skilled player can take them back. In practice mode the key of the clock lies in the data folder too.
- The computer's clock decides which day it is for the limits. It cannot open a drand jar early.
- Whether this helps or tempts people with a gambling problem is unknown. If gambling is a problem for you, do not use this as a treatment; talk to a helpline.
- Whether games without an opponent count as gambling is a legal question that differs by country.
- Never tested: `--stagenet` and `--public-clock` from start to end, `open_jar.py` with drand, the friend's slip in the browser, browsers other than Chromium. The lock itself was opened once with a real drand signature, a few seconds ahead.

## Requirements

- Linux.
- Python 3 with pip. Tried with 3.12.
- `monerod` and `monero-wallet-rpc` from the [Monero command line tools](https://www.getmonero.org/downloads/). Tried with 0.18.5.5.
- A current browser with JavaScript.
- The ports 28850 to 28854 free on 127.0.0.1.
- Internet access at the first start, and whenever a jar locked with drand is opened.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/gambling-and-games/housewins
```

Unpack the Monero command line tools into any folder. The first start fetches two Python packages, `py_ecc` and `segno`, with pip into `deps/`.

## Usage

```sh
MONERO_DIR=/path/to/monero python3 start.py
```

Then open http://127.0.0.1:28850. Practice has a pocket with 3 worthless XMR, a block every four seconds, and buttons that jump to tomorrow or to the day of a jar. Ctrl+C stops everything. Delete `data/` to begin again.

To open a jar from its paper alone:

```sh
python3 open_jar.py PAPER                                                 # a jar locked with drand
python3 open_jar.py PAPER --slip SLIP                                     # early, with the friend's slip
python3 open_jar.py PAPER --practice-book data/regtest/book.json          # a practice jar
```

It prints the keys to restore the wallet with, so run it where nobody looks on. On a computer where `start.py` has never run, first install `py_ecc`: `python3 -m pip install --target deps py_ecc==8.0.0`.

Tests, after the first start:

```sh
python3 -m unittest tests.test_rules                                      # seconds, no Monero
MONERO_DIR=/path/to/monero python3 -m unittest tests.test_money           # minutes, a private chain on ports 28870 to 28874
```

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--monero` | `MONERO_DIR`, else `../../.tools/monero`, seen from this folder | folder with `monerod` and `monero-wallet-rpc` |
| `--port` | `28850` | the page; the four ports after it are used by the Monero programs |
| `--data` | `data/` in the clone | the chain, the wallets, the jars and the evenings |
| `--public-clock` | off | lock practice jars with drand, which cannot jump |
| `--stagenet HOST:PORT` | off | use Monero's public test network through this node, without a practice pocket (untested) |

The environment variable `MONERO_DIR` sets the default of `--monero`.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| drand (public randomness beacon; asked at api.drand.sh, api2.drand.sh and drand.cloudflare.com) | https://github.com/drand/drand | Apache-2.0 OR MIT |
| Figtree (font), Copyright 2022 The Figtree Project Authors | https://github.com/erikdkennedy/figtree | OFL-1.1 |
| Monero | https://github.com/monero-project/monero | BSD-3-Clause |
| py_ecc 8.0.0 (installed by pip) | https://github.com/ethereum/py_ecc | MIT |
| segno 1.6.6 (installed by pip) | https://github.com/heuer/segno | BSD-3-Clause |
| Young Serif (font), Copyright 2023 The Young Serif Project Authors | https://github.com/noirblancrouge/YoungSerif | OFL-1.1 |

The font files `housewins/static/Figtree.ttf` and `housewins/static/YoungSerif-Regular.ttf` are not under the MIT license. Their license texts are `OFL-Figtree.txt` and `OFL-YoungSerif.txt` in the same folder. The Python packages are not part of this repository.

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
