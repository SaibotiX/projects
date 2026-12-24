# nohousehere

Reach the computer in your home from anywhere through Tor, and cut keys for other people, room by room, each until a date. Whoever has no key finds no login page and no open port. It is for people with photos, films, papers or the heating on a small computer at home, who want to let a neighbour or a relative in for a while.

> **Unfinished.** It was tried only on a private Tor network inside one computer, never on the real Tor network or in a real home. The practice house also needs a script that is not in this repository.

## What it does

- Each room (photos, films, papers, a list for the house, the heating) and the owner's hall is an onion service of its own with its own list of allowed keys. Your router needs no change and no company sits in between.
- **The rack** in the hall holds the keys: one for each person, for the rooms you choose, until the date you choose. A key is a line of 52 letters and digits, printed on a card. It is pasted into Tor Browser once for each room.
- **Taking a key back** works while the guest is inside. Measured on the private network: the room refuses at once, and Tor turns the guest away for good after about 2 seconds. Other guests of that room lose the line for about 4 seconds.
- **Through somebody else's eyes**: a button knocks at your house through Tor with a guest's key, or with none, and shows what they see.
- Guests see only their rooms, not that there are others. Pictures are shown as copies without place data; files from guests are saved without the right to run.
- **The porter** is a separate program that keeps sealed letters for a house whose computer sleeps. He cannot read them. He is free, or paid with Monero through a wallet you provide.
- Backup with a phrase; a new lock (a new address) for each room. Nothing is logged about visitors.

Limits that matter:

- Somebody who knows an address can tell that something there needs a key. After "change the lock", the old address can linger for about three hours.
- `house.json` holds the secrets of all guests. Whoever can read it has the house, so encrypt the disk.
- A lost card works until you take the key back. The porter can lose letters.
- Tor Browser for computers takes these keys; it was tried on Linux only. No place to enter one was found in Tor Browser for Android. Orbot, Onion Browser and iPhones were never tried.
- Never tried: a Raspberry Pi, a run of days, a real heating, large collections of films. Nobody outside the project has reviewed the cryptography.

## Requirements

- Linux and Python 3.12 or later with `cryptography` and Pillow. No other system was tried.
- The `tor` program.
- A disk with Unix permissions for the house. An exFAT drive is refused.
- For guests: Tor Browser on a computer.
- Only for the practice house: `tor-gencert`, and `private_net.py`, a script that starts a private Tor network on 127.0.0.1. The script is in `.tools/tor/` in the root of the repository; put `tor`, its libraries and `tor-gencert` beside it.
- Only for paying the porter: `monero-wallet-rpc`, and `monerod` for the practice, from the [Monero command line tools](https://www.getmonero.org/downloads/).

## Install

```sh
sudo apt install tor python3-cryptography python3-pil
sudo systemctl disable --now tor        # the house starts its own
git clone https://github.com/SaibotiX/projects.git && cd projects/internet-traffic-and-tor/nohousehere
```

## Usage

A real house. `--live` puts your doors on the real Tor network, where everybody with a key can reach them. Begin with rooms that hold nothing private.

```sh
python3 -m nohouse open --home ~/nohousehere-home --live
```

It prints the address of your hall, which works on that computer only. There you put files into the rooms, cut keys, print cards and make backups; the page "Help" has all steps, also for starting it with the computer.

```sh
python3 -m nohouse restore house.backup --home ~/nohousehere-home     # set up a house from a backup
python3 -m nohouse card my-card.html --home ~/nohousehere-home        # write your own card into a file
python3 -m nohouse.porter --folder ~/porter --live                    # run a free porter for friends
```

A porter for money also gets `--wallet PORT --wallet-login FILE`. A letterbox is free for 3 days and then costs 0.01 XMR for 30 days (`PRICE` in `nohouse/porter.py`). This was tried only on a private chain. A payment counts before it has ten confirmations. Taking money makes you a business, with the duties of one.

The practice house, with a made-up neighbour and grandmother, with the Tor programs beside `private_net.py`:

```sh
TOR_DIR=/path/to/tor-folder python3 start.py --no-money
```

Then open http://127.0.0.1:29850 (you, in the hall) and http://127.0.0.1:29851 (the street, where you are everybody else). `private_net.py --dir FOLDER --port PORT` must start authorities and relays, write `FOLDER/client/torrc` and print a line with `"socks"` when the network is ready.

Tests, without Tor and without a network: `python3 -m unittest discover -s tests`. `tests/measure.py` measures how fast keys open and stop while the practice house runs.

## Configuration

| Option of `python3 -m nohouse open` | Default | Meaning |
| --- | --- | --- |
| `--home` | required | folder for the rooms and all secrets, on this computer's own disk |
| `--live` | off | put the doors on the real Tor network; without it the program refuses |
| `--port` | `29850` | port of the hall on 127.0.0.1 |
| `--heating` | none | your program for the heating: called with `read` it prints `{"now": 19.5, "goal": 20}`, called with `set 20.5` it turns the heating |

| Option of `python3 -m nohouse.porter` | Default | Meaning |
| --- | --- | --- |
| `--folder` | required | private folder for letters, letterboxes and the address |
| `--live` | off | run on the real Tor network |
| `--network` | none | folder of a private Tor network, instead of `--live` |
| `--wallet` | none | port of `monero-wallet-rpc` on this computer with the porter's wallet open; without it the porter is free |
| `--wallet-login` | none | file with `user:password` of that program |

| Option of `python3 start.py` (practice) | Default | Meaning |
| --- | --- | --- |
| `--fresh` | off | forget everything and begin again |
| `--no-money` | off | without Monero; the porter works but cannot be paid |
| `--folder` | `/dev/shm/nohousehere-<uid>` | private folder for everything secret, gone after a reboot |
| `--chain` | `data/chain` in the repository | folder for the practice coins |

The practice uses fixed ports from 29850 to 29883.

| Environment variable | Default | Meaning |
| --- | --- | --- |
| `NOHOUSE_TOR` | `tor` from the `PATH`, then `../../.tools/tor/tor`, seen from this folder | path of the `tor` program |
| `TOR_DIR` | `../../.tools/tor`, seen from this folder | practice only: folder with `private_net.py` |
| `MONERO_DIR` | `../../.tools/monero`, seen from this folder | practice only: folder with `monerod` and `monero-wallet-rpc` |

## Third-party

| Name | Link | License |
| --- | --- | --- |
| cryptography (not included) | https://github.com/pyca/cryptography | Apache-2.0 OR BSD-3-Clause |
| Monero (`monerod`, `monero-wallet-rpc`; not included) | https://github.com/monero-project/monero | BSD-3-Clause |
| Pillow (not included) | https://github.com/python-pillow/Pillow | MIT-CMU |
| segno 1.6.6 (`vendor/`) | https://github.com/heuer/segno | BSD-3-Clause |
| Tor (not included) | https://gitlab.torproject.org/tpo/core/tor | BSD-3-Clause |
| Tor Browser (used by guests, not included) | https://www.torproject.org | MPL-2.0 for the Firefox part, other free licenses for the rest |

Only `vendor/` is under another license than MIT; its text is in `vendor/segno-1.6.6.dist-info/licenses/LICENSE`. The photos, papers and tunes of the practice house are drawn and played by `nohouse/practice.py`.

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
