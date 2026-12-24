# ownrent

Pays Its Own Rent: a web page that belongs to nobody. It has a public purse of its own in Monero, pays several small hosts from it, tells everybody how many days it has left, and sleeps when the purse is empty until a coin wakes it. For people who made a useful page and want to stop looking after it, and for those who need that page.

> **Unfinished.** Payment is the point of it, and it has only run as a practice on one computer, with a private Monero chain and worthless coins. It was never tried on the real Monero network, on different machines or behind TLS.

## What it does

- Someone writes a page (text, PNG and JPEG pictures, no scripts, no links to click) and sets it free. Its address is the hash of its terms: who may change it, which hosts may keep it, and the rent.
- Three hosts at a time keep the page and share the keys of its purse. The purse opens only with two of three, so no single host can empty it. Others wait their turn.
- Every day each keeper must answer a random question about the page. Who answers earns that day's rent. It is paid on the first of the month, so that the network fee does not eat it.
- Anyone can add a coin with a few words. The page shows what came in, what was paid, and how many days are left.
- A host that is silent for 3 days, or drops the page, is replaced by the next one in the terms, and the coins move to a new purse. If two vanish at once, the coins are locked and a new purse is made after 14 days.
- When less than a day's rent is left, the hosts are paid what they earned and stop showing the text. A new coin wakes the page. Each host promises for how many days it keeps a sleeping page.
- Each host reads a page, and every change, before showing it, and can drop a page at any time. Visitors can complain to the hosts.
- The visitor's page ("the door") is one file that can be saved. It asks all hosts and checks signatures in the browser, so no host can slip in a false page.
- `start.py` runs the whole practice: a private chain, five hosts, four made-up pages, a wallet of worthless coins, and a clock you can move to let months pass.

Limits:

- Two keepers together can take everything, and no program can tell two hosts from one person with two names.
- Monero itself calls shared purses (multisig) experimental: a member might steal or lock the coins through an unknown fault.
- The daily question does not prove that a host stores the page. It may fetch it at that moment.
- Pens (the keys for changing a page), hosts and rent cannot be changed later. A stolen pen can write nonsense until another pen repairs it.
- The coins of a page that is let go stay in its purse. A bookmark to one host dies with that host; the saved door does not.
- Never tested: dishonest hosts beyond the refusals in the tests, floods of pages, words or complaints, and more than five pages at a host. There are no limits per visitor.
- Law is not settled by this program. A host is answerable for what it shows, and holding a key of a shared purse may count as holding other people's money.

## Requirements

- Linux and Python 3.12 with the package [cryptography](https://github.com/pyca/cryptography).
- Monero's programs `monerod` and `monero-wallet-rpc` in one folder, from https://www.getmonero.org/downloads/. Version 0.18.5.5 was used.
- A current browser. Seen in Chromium and Firefox. Browsers check signatures only over https or on this computer.
- Ports 30150 to 30199 on 127.0.0.1 for the practice.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/websites-and-social-media/ownrent
python3 -m pip install cryptography
```

Unpack Monero's programs anywhere and pass that folder with `--tools`.

## Usage

```sh
python3 start.py --tools /path/to/monero            # then open http://127.0.0.1:30150; Ctrl+C stops everything
python3 start.py --tools /path/to/monero --fresh    # forget the practice and begin again
```

The first start takes about two minutes, a later one about 20 seconds; the page shows how far it is. There you can read the example page, feed it, let days pass, switch hosts off and set a page of your own free. The hosts answer on ports 30160, 30168, 30176, 30184 and 30192. `/desk` on each of them is the desk of the person who runs it; its password is in `data/hosts/<name>/word`.

The rules and refusals are tested without a chain, in about a second:

```sh
python3 -m unittest discover -s tests
```

A single host for real use is started with `python3 -m ownrent.host FOLDER`, with its settings in `FOLDER/host.json`. It listens on 127.0.0.1 and needs a web server with TLS in front. This was never tried with real coins, so do not put money into it that you would miss.

## Configuration

`start.py`:

| Option | Default | Meaning |
| --- | --- | --- |
| `--tools` | `../../.tools/monero`, seen from this folder | folder with Monero's programs; set it |
| `--data` | `data/` | where the practice is kept |
| `--fresh` | off | forget the practice and begin again |

`host.json` of a single host:

| Key | Meaning |
| --- | --- |
| `name`, `contact` | what people call the host, and who answers complaints |
| `port`, `url` | its port on 127.0.0.1, and its address for visitors |
| `peers` | list of addresses of the hosts it works with; only these can share a purse with it |
| `pay_to` | Monero address for the rent, of a wallet kept elsewhere |
| `rent` | least rent for a page and day, in piconero, for all keepers together |
| `promise` | for how many days it keeps a sleeping page |
| `node` | `host:port` of a Monero node; the program itself calls the node on 127.0.0.1 with this port |
| `network` | empty or `stagenet`; empty makes the wallet programs trust the node and accept a private chain |
| `tools` | folder with `monero-wallet-rpc` |
| `wallet_ports` | list of free ports for its wallet programs |
| `clock` | only for the practice: a file with the number of days it is ahead; leave it out for real days |

The host makes `key` (its signing key) and `word` (the password of its desk) in its folder. Keep both secret.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| cryptography (Python package, not included) | https://github.com/pyca/cryptography | Apache-2.0 OR BSD-3-Clause |
| Monero, `monerod` and `monero-wallet-rpc` (not included) | https://github.com/monero-project/monero | BSD-3-Clause |

Nothing third-party is in the repository; every file is under MIT. The pages use the fonts installed on the visitor's computer.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the four example pages and the picture; everything on them is made up.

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
