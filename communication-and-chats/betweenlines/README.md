# betweenlines

"Between the Lines", a self-hosted chat for families and circles of friends in which a message can belong to a piece of news, such as a surprise party or an illness, and is seen only by those who have been told. On the day somebody is told, everything that was said about it opens in its old place.

> **Unfinished.** The chat works, but a house can write for free only for thirty days, and after that it can be paid for only with worthless coins of a private Monero practice chain. No real wallet can be connected yet.

## What it does

- One chat for everybody. Before you write, you pick what the line is about. Those who have not been told get nothing: no locked line, no gap in the numbers, no sign that somebody is typing.
- Every member always reads the same sentence at the top: there may be things you have not been told. So the sentence gives nothing away.
- Telling somebody is an act of the chat. They then read what was said before, except lines the writer kept back.
- It warns you before you send a word to everybody that belongs to a secret ("cake").
- "At the table" says what can be talked about with the people who are there, what cannot, and because of whom.
- Lines, names and titles are encrypted in the browser (P-256, HKDF, AES-GCM, with signed lines). The keys stay in the part of a member's link that a browser never sends. The server stores sealed boxes and cannot read them.
- A practice family played by the computer shows all of it. Its members are marked "computer".
- A house has room for 30 people. There are no accounts, names, e-mail addresses or request logs.

What the server can still see: which seat sent something to which other seats, and roughly how long it was. So whoever runs it can guess that somebody is being kept out. It should not run on the computer of somebody in the family. The page "What we can see" explains this to members.

Limits:

- The cryptography and the code were checked by nobody but their author. Do not rely on them where a leak would do harm.
- The server delivers the page that encrypts. A dishonest or hacked server could deliver one that does not.
- A lost link cannot be replaced. The person can be invited again under a new seat, without the old lines.
- The page must be open to get messages. There are no notifications and no pictures, only text.
- The warning knows given and repeated words, not meanings.
- Used in Chrome; in Firefox only the front page and part of the practice family. Other browsers, screen readers, a full house of thirty and use by a real family were not tried.
- The author came across patents on messages that only some members of a group receive (among them US7577711, US12015581, US11463388 and US10341269) and did not examine their claims.

## Requirements

- Python 3.12.
- A current browser with JavaScript. The browser encrypts only on `127.0.0.1` or over https.
- For the practice payments: `monerod` and `monero-wallet-rpc` from [Monero](https://github.com/monero-project/monero).
- [Node.js](https://github.com/nodejs/node) only for some of the tests.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/communication-and-chats/betweenlines
```

There is nothing to build. The one Python package it needs, segno, is in `vendor/`.

## Usage

```sh
python3 start.py --no-money                      # the chat, nothing of Monero
python3 start.py --monero /path/to/monero        # with the till, on a private practice chain
```

Then open http://127.0.0.1:29300 ; Ctrl+C stops it. Begin with the practice family, or start your own chat and invite others from "House". An invitation link works once.

The site listens on 127.0.0.1 only. For people on other devices, put a reverse proxy with https in front of it. This was not tried.

To let houses write for longer than thirty days without payment, change `FREE_DAYS` in `betweenlines/post.py` before they are opened. When the time of a house is over, it can be read for another 180 days; then its lines are deleted.

Tests:

```sh
python3 -m unittest discover -s tests
node --test "tests/*.mjs"
```

### For changes

Nothing a member receives may depend on what they were not told. Every answer to a member is made from their own boxes and from what the whole house may see. So boxes get their number when they are fetched, limits count what a member sent, and nobody is shown as typing, reading or online. `tests/test_post.py` runs a house twice, with and without a secret, and compares every byte the outsider gets. The page "What we can see" must stay true.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--no-money` | off | start only the chat |
| `--monero` | `.tools/monero` two folders above this one, in the root of the repository | folder with `monerod` and `monero-wallet-rpc` |
| `--data` | `data` in the repository | folder for everything that is kept |
| `--fresh` | off | delete the data folder first |

Fixed in the code: port 29300 (`PORT` in `start.py`), ports 29302 to 29305 for Monero (`betweenlines/chain.py`), thirty free days (`betweenlines/post.py`), and the example price of 0.01 XMR for thirty days (`PRICE` in `betweenlines/till.py`).

## Third-party

The fonts `web/andika-*.woff2` are under the SIL Open Font License 1.1, see [web/andika-LICENSE.txt](web/andika-LICENSE.txt), and `vendor/` is under the BSD license named below.

| Name | Link | License |
| --- | --- | --- |
| Andika, copyright 2004-2022 SIL International | https://software.sil.org/andika/ | OFL-1.1 |
| segno 1.6.6, copyright Lars Heuer (in `vendor/`, license text in [vendor/segno-1.6.6.dist-info/licenses/LICENSE](vendor/segno-1.6.6.dist-info/licenses/LICENSE)) | https://github.com/heuer/segno | BSD-3-Clause |
| Monero (installed separately) | https://github.com/monero-project/monero | BSD-3-Clause |
| Node.js (optional, not included) | https://github.com/nodejs/node | MIT |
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
