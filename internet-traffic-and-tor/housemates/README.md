# housemates

A group chat in which the things in your flat, such as the television, the camera and the lamp, say in front of you which strangers on the internet they write to; what you answer becomes the rule they must follow. It is for people who have a bad feeling about their smart devices but would never open a router page.

> **Unfinished.** Everything was tried only in the built-in practice flat with simulated things. The mode for a real home exists, but it was never used with a real router or a real device, and the address book can be bought only with worthless practice coins.

## What it does

- **The door** is a name server (DNS) that forwards to your router. It hears which thing asks for which name, and refuses names you forbade. A refused name gets the address 0.0.0.0, and every answer lives at most 60 seconds, so a rule comes in time.
- **The chat**: each thing is a member and speaks for itself. It speaks only when something is new: a new thing, a new company, an unusual hour. Your answer, for example "Not to them any more", is the rule. Rules survive a restart and can be taken back.
- An unknown thing is found by pulling plugs: the page says whether it went silent.
- **The address book** says who is behind a name and what may break if you forbid it. Some pages are free. The whole book, about 14,500 names, is sold for Monero in the practice flat, with practice coins on a private chain. There is no connection to the real Monero network.
- **The practice flat** is the default: simulated things with addresses of their own on this computer send random bytes to simulated companies. Your home network is not touched.
- **A real home** (`--home`) is off unless you ask for it. The door then listens on one address, answers only private ones and asks every other computer for a house code.
- It keeps counts and hours per thing and company, no diary. A telephone of a person leaves only marks that it was awake, for two days.

What the door cannot see in a real home: addresses built into a thing, encrypted DNS, name servers the router announces over IPv6, and how much is sent. It is no wall against a thing that wants to hide.

Never tried: a real router, real things, port 53 with `sudo`, other computers opening the page, a payment on a real network. The page at home is not encrypted. Ask everybody who lives with you before you use it.

## Requirements

- Linux and Python 3.12 or later, no packages to install; segno is included in `vendor/`.
- A current browser with JavaScript.
- Only to try the purchase of the address book: `monerod` and `monero-wallet-rpc` from the [Monero command line tools](https://www.getmonero.org/downloads/).
- For a real home: a small computer that stays on, and a router that lets you set the DNS server of the home network.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/internet-traffic-and-tor/housemates
python3 start.py --no-money
```

## Usage

```sh
python3 start.py --no-money                      # practice flat without Monero
python3 start.py --monero /path/to/monero        # practice flat, the address book can be bought with practice coins
python3 start.py --fresh --no-money              # begin the practice flat again
```

Then open http://127.0.0.1:29700. Ctrl+C stops everything. Things to try: "Not to Admira any more" under the television; "Who are you?" when the stranger comes, and then the plugs; "Go to bed"; "On to next Sunday evening". The switch at the bottom shows what is left when the door sees names only, as in most homes.

A real home, with the addresses of this computer and of the router:

```sh
sudo python3 start.py --home --listen 192.168.1.20 --upstream 192.168.1.1
```

The page "Help" explains the steps at the router. The start prints the address of the page and the house code. `sudo` is needed for port 53 only; the program then goes on as the user who typed it. If this computer is off, names no longer resolve at home until you put the DNS setting of the router back, so note the old value first.

No seller of the address book is running anywhere. The whole book is in the repository: copy `seller/book.json.gz` to `data/home/book.json.gz` before the start and the program uses it. `python3 tools/build_book.py <folder for downloads>` builds it anew from its sources.

Tests: `python3 -W ignore -m unittest discover -s tests`

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--data` | `data/` in the repository | folder for everything that is kept |
| `--fresh` | off | begin the practice flat again, with its coins and tickets |
| `--no-money` | off | practice flat without the private Monero chain |
| `--monero` | `../../.tools/monero`, seen from this folder | folder with `monerod` and `monero-wallet-rpc` |
| `--home` | off | be the door of a real home |
| `--listen` | none | with `--home`, required: address of this computer in the home network |
| `--upstream` | none | with `--home`, required: who resolves names now, usually the router |
| `--dns-port` | `53` | with `--home`: port of the door |
| `--page-port` | `29700` | with `--home`: port of the page |
| `--letters-port` | off | with `--home`: also accept connections (SOCKS5) from things that can use a proxy |
| `--seller` | `http://127.0.0.1:29703` | with `--home`: address of a seller of the address book |

The practice flat uses fixed ports from 29700 to 29723 on 127.0.0.1, 127.66.0.x and 127.77.0.x. There are no environment variables.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| AdGuard companiesdb, built on WhoTracks.Me (address book) | https://github.com/AdguardTeam/companiesdb | CC-BY-SA-4.0 |
| IoT in the wild (address book) | https://github.com/IoTrim/iot_wild | AGPL-3.0 |
| IoTrim list (address book) | https://github.com/IoTrim/iotrimlist | AGPL-3.0 |
| Monero (`monerod`, `monero-wallet-rpc`; not included) | https://github.com/monero-project/monero | BSD-3-Clause |
| Perflyst PiHoleBlocklist (address book) | https://github.com/Perflyst/PiHoleBlocklist | MIT |
| Public Suffix List (`housemates/public_suffixes.dat`) | https://publicsuffix.org | MPL-2.0 |
| segno 1.6.6 (`vendor/`) | https://github.com/heuer/segno | BSD-3-Clause |
| Wikidata (address book) | https://www.wikidata.org | CC0-1.0 |

The address book, `seller/book.json.gz` and its free part `book/free.json`, is not under the MIT license. It holds four separate shelves, and each entry of the file names its source and license:

- "Advertisers, trackers and services": AdGuard companiesdb, built on WhoTracks.Me by Ghostery, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Changed: reduced to name, kind and owner. Changed versions must carry the same license.
- "Companies and their websites": Wikidata, CC0.
- "Names televisions can often do without": Perflyst PiHoleBlocklist, copyright 2018 Perflyst, MIT, see [LICENSES/MIT-PiHoleBlocklist.txt](LICENSES/MIT-PiHoleBlocklist.txt).
- "What laboratories saw and tried": the IoTrim list and IoT in the wild, copyright 2021 IoTrimmer Software and contributors, AGPL-3.0, see [LICENSES/AGPL-3.0.txt](LICENSES/AGPL-3.0.txt). Changed: device names were written out in words. The sources are at the links above, and `tools/build_book.py` makes this shelf from them.

`housemates/public_suffixes.dat` is a shortened copy of the Public Suffix List under the Mozilla Public License 2.0, see [LICENSES/MPL-2.0.txt](LICENSES/MPL-2.0.txt). The license of segno is in `vendor/segno-1.6.6.dist-info/licenses/LICENSE`.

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
