# porchlight

porchlight is a place to stand when a site on Tor has gone dark: type its onion address, see what is wrong with it, talk with others who came to the closed door, and leave a letter or coins that only the holder of the site's key can take in. It is an onion service that works without JavaScript, for people who read onion sites and for the owners of those sites.

> **Unfinished.** It has never run as a public onion service, and coins were only ever given and taken with worthless coins on a private Monero chain, never on a real network.

## What it does

- An onion address is a public key. So every onion site already has a letterbox, a purse and a voice that only its owner can open or use, although that owner never signed up.
- The porch looks at the site through Tor and says which state it is in: *lit* (it works), *shut* (Tor is on, the web server is not), *left* (announced in the last hours, nobody opens), *dark* (no announcement), *locked* (needs a client key) or *unsure*. Coloured lights show the last fourteen days.
- Visitors leave notes that appear live, without a script. Notes go away after 14 days, letters after 365.
- A letter is sealed for the holder of the site's key. A gift of coins is a Monero wallet whose secret both the giver and that holder can compute, and nobody else: the owner may take it at any time, and until then the giver may take it back.
- The owner proves with the site's key that they are the owner, reads letters, takes coins, answers, removes notes, closes the talk and speaks in a signed voice. This happens in a program on their own computer, `indoors.pyz`, which the porch serves; the key never reaches the porch.
- Only a text signed by the key of the address may hold a link or an address, because false "new addresses" are the usual fraud when a site is down.
- There is no list of addresses, no request log and no script.

Limits:

- An owner learns of letters only by coming here or being told.
- Sealing a letter in the browser means trusting the porch for a moment. `indoors.pyz` also seals letters at home.
- A giver can show coins only to impress and take them back. Coins are an offer until the owner has them.
- The word filter stops links and whole addresses, not someone who spells one out. Against a flood of notes or letters there is only a limit of 200 each for a site.
- At most 300 visitors can stand on porches at once; each costs a thread.
- A block that the network later drops leaves its coin on show.
- The cryptography was written for this program, is not constant in time and has been reviewed by nobody.
- Never tested: coins in an envelope sealed at home, a crowd, a long run, Monero's mainnet or stagenet, a real site's key file from another machine, the state *shut* on the live Tor network.

## Requirements

- Python 3.12 or later. No Python packages are needed.
- [Tor](https://gitlab.torproject.org/tpo/core/tor), with a SOCKS port that has the flag `ExtendedErrors`.
- For coins: a Monero node. Without one people can leave letters but no coins.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/internet-traffic-and-tor/porchlight
```

## Usage

Put this into the `torrc` and restart Tor. The last two lines publish the porch as an onion service; leave them out to try it alone.

```text
SocksPort 9050 ExtendedErrors
HiddenServiceDir /var/lib/tor/porchlight
HiddenServicePort 80 127.0.0.1:28750
```

Start the porch, then open http://127.0.0.1:28750 or the onion address in Tor Browser:

```sh
python3 -m porchlight.porch --data DIR --tor 127.0.0.1:9050                          # letters only
python3 -m porchlight.porch --data DIR --tor 127.0.0.1:9050 --node 127.0.0.1:18089   # with coins
```

Owners and careful givers fetch `indoors.pyz` from the porch and run it at home:

```sh
python3 indoors.pyz --porch http://ADDRESS.onion --site FOLDER     # owner: FOLDER holds hs_ed25519_secret_key
python3 indoors.pyz --porch http://ADDRESS.onion                   # giver: seal a letter, read the answer
```

Tests, about a second:

```sh
python3 -m unittest discover -s tests -t .
```

`python3 start.py` builds a make-believe street to try everything in: a private Monero chain, a private Tor network and four small sites, with a control desk on http://127.0.0.1:28751. It needs `monerod`, `monero-wallet-rpc`, `tor` and `tor-gencert`. `private_net.py`, the script that starts the private Tor network, is in `.tools/tor/` in the root of the repository; put `tor`, its libraries and `tor-gencert` beside it. It uses ports between 28750 and 28779.

## Configuration

Options of `porchlight.porch`:

| Option | Default | Meaning |
| --- | --- | --- |
| `--data` | required | folder of the database |
| `--tor` | required | `HOST:PORT` of Tor's SOCKS port |
| `--node` | none: no coins | `HOST:PORT` of a Monero node |
| `--port` | `28750` | port on 127.0.0.1 |

Options of `indoors.pyz`:

| Option | Default | Meaning |
| --- | --- | --- |
| `--porch` | required | address of the porch |
| `--site` | none: you are a giver | folder with the site's `hs_ed25519_secret_key`; a copy will do |
| `--tor` | `127.0.0.1:9050` | Tor's SOCKS port |
| `--port` | any free one | port for its pages on 127.0.0.1 |

Environment variables of `start.py` only:

| Variable | Default | Meaning |
| --- | --- | --- |
| `MONERO_DIR` | `../../.tools/monero`, seen from this folder | folder with `monerod` and `monero-wallet-rpc` |
| `TOR_DIR` | `../../.tools/tor`, seen from this folder | folder with `tor`, its libraries, `tor-gencert` and `private_net.py` |
| `TMPDIR` | `data/` in the clone | where the chain and the database go |
| `PORCHLIGHT_TOR` | `/dev/shm` | where Tor's folders go; they must be readable by you only |

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Monero, and its English word list `porchlight/words.txt`, Copyright (c) 2014-2022 The Monero Project | https://github.com/monero-project/monero | BSD-3-Clause |
| segno 1.6.6, Copyright (c) 2016 - 2025 Lars Heuer, in `vendor/` | https://github.com/heuer/segno | BSD-3-Clause |
| Tor | https://gitlab.torproject.org/tpo/core/tor | BSD-3-Clause |

These files are not under the MIT license:

- `porchlight/words.txt`: license text in `porchlight/words-LICENSE.txt`.
- `vendor/`: license text in `vendor/segno-1.6.6.dist-info/licenses/LICENSE`.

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
