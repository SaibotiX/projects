# kiteflyers

A table game for four in the browser, for people who like to bluff: you pay for cards with cheques, and nothing stops you from writing two cheques on the same coin, except that somebody may lay them side by side. It plays alone against computer players or with others.

## What it does

- Four players collect cards over three days and pay each other with cheques. Each player has four coins to write cheques on. Whoever takes a cheque sees that the coin is real, but not whether it was promised to somebody else as well.
- Every coin has a picture that is printed on each cheque on it. Two holders who compare their cheques can find a coin that was promised twice. Then the writer loses a pledge.
- A cheque is a finished, signed [Monero](https://github.com/monero-project/monero) payment that was sent to nobody. The picture is drawn from the mark (key image) that a coin leaves in every payment it is spent in, so it cannot be faked. A Monero node is the referee: it pays the first cheque on a coin and refuses the second.
- Keys and cheques are made in the browser. The server passes cheques and whispers on as sealed letters and does not learn of a twin before cheques are handed in or shown.
- Computer players are labelled, know only what their seat may see, and lie, trade and talk. They run in the browser of whoever set the table.
- The program remembers per player how many cheques were written, how many bounced, and who was caught.

All coins belong to a private chain that the program starts itself. They are play money without any value.

Limits:

- The page answers only on 127.0.0.1. Several people can play in separate windows on one computer. From another computer an SSH tunnel to the same port should work; this was not tried.
- Tables live in memory. A restart ends them; the chain and the record of players stay.
- Whoever sets a table could read the secrets of its computer players with developer tools.
- Tested with computer players and in Chrome. Real evenings with people, other browsers, phones and screen readers were not tried, nor whether the computers are strong enough.
- Do not use it with coins that have value. The code was not reviewed for that, and it would be gambling, which needs a licence in most countries.

## Requirements

- Python 3.12, no packages.
- `monerod` and `monero-wallet-rpc` from Monero (tested with 0.18.5.5).
- A current browser with JavaScript and WebAssembly.
- [Node.js](https://github.com/nodejs/node) only for the test of a whole evening; [Zig](https://ziglang.org) only to compile the curve code again.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/gambling-and-games/kiteflyers
export MONERO_DIR=/path/to/monero        # the folder with monerod and monero-wallet-rpc
```

## Usage

```sh
python3 start.py        # then open http://127.0.0.1:29100 ; Ctrl+C stops everything
```

The first start takes up to a minute, because a private chain is made. The rules are in the game. To try two people on one computer, set a table for people and open its address in a private window as well.

Tests:

```sh
python3 -m unittest tests/test_table.py        # the rules, under a second
```

`tests/evening.py` plays a whole evening against a real node, in about a minute. It ignores `MONERO_DIR` and looks for `.tools/monero` and `.tools/node/node` two folders above this one, in the root of the repository.

`web/lib/curve-code.js` is compiled from `native/` and committed, so nothing has to be built. To build it again, set the path to Zig in `native/build.sh` and run it.

## Configuration

| Option or variable | Default | Meaning |
| --- | --- | --- |
| `MONERO_DIR` | `.tools/monero` two folders above this one, in the root of the repository | folder with `monerod` and `monero-wallet-rpc` |
| `--port` | `29100` | the page; the three ports from ten above it are for Monero |
| `--data` | `data` in the repository | the private chain and the record of players |

## Third-party

These files are not under the MIT license of this repository: `native/crypto-ops.c`, `native/crypto-ops.h` and `native/crypto-ops-data.c` from Monero, with `web/lib/curve-code.js` compiled from them (BSD-3-Clause, text at the top of each C file); `web/img/icons.svg` (CC BY 3.0); and the fonts in `web/font/` (SIL Open Font License 1.1, texts beside them). `web/vendor/` is under the MIT licenses of its author, texts beside the code.

| Name | Link | License |
| --- | --- | --- |
| Monero curve code, release 0.18.4.0, copyright 2014-2022 The Monero Project, parts copyright 2012-2013 The Cryptonote developers | https://github.com/monero-project/monero | BSD-3-Clause |
| Icons by Lorc, Delapouite, Caro Asercion and Skoll from Game-icons.net; black background removed | https://game-icons.net | CC BY 3.0 (https://creativecommons.org/licenses/by/3.0/) |
| noble-hashes, copyright 2022 Paul Miller | https://github.com/paulmillr/noble-hashes | MIT |
| noble-ciphers, copyright 2022 Paul Miller, 2016 Thomas Pornin | https://github.com/paulmillr/noble-ciphers | MIT |
| Instrument Sans, copyright 2022 The Instrument Sans Project Authors | https://github.com/Instrument/instrument-sans | OFL-1.1 |
| Young Serif, copyright 2023 The Young Serif Project Authors | https://github.com/noirblancrouge/YoungSerif | OFL-1.1 |
| Monero (installed separately) | https://github.com/monero-project/monero | BSD-3-Clause |
| Node.js, Zig (optional, not included) | https://github.com/nodejs/node, https://ziglang.org | MIT |
| Python | https://www.python.org | PSF-2.0 |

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
