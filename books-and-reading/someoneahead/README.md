# someoneahead

"Someone Ahead", a self-hosted site for people who count days: after a death, a diagnosis or the last drink, since a birth, or while waiting for an answer. You open the page for exactly your day and read what diarists of past centuries, and strangers before you, wrote on that same day of the same road.

## What it does

- Seven open roads: after someone died, after a diagnosis, since the last drink, since the baby came, in a new country, after the money was gone, waiting for an answer. Each has pages from old diaries and letters, 1,358 in all, dated by day since the event (Walter Scott, Mary Shelley, Samuel Pepys, W. N. P. Barbellion, Alfred Dreyfus and others).
- Readers can keep a place with six words on paper instead of an account, leave a note for whoever comes to this day next, ask those who are further along, answer, and report. A keeper reads every text before it is shown.
- On the road of waiting, it estimates how long others waited who had waited as long as you.
- Notes open two to sixteen days after they were written, counts are shown in fives and not below five, and the list of a person's notes is encrypted with their six words. The database does not say which notes are by whom.
- Pages work without JavaScript and load nothing from elsewhere. No request is logged.
- It can run as an onion service. A group, such as a clinic or a circle of friends, can open a road of its own at an address that nothing else on the site mentions.

Limits:

- **Somebody has to read what people write, every day.** People in grief or illness may write that they want to die. The program then shows a page with places to call, and nothing more. Do not offer it to the public without a person who reads and knows what to do.
- Roads of groups are free for three days. After that they can be paid for only with worthless coins of a private Monero practice chain; no real wallet can be connected. All open roads are free.
- On the live Tor network it runs without the till. That mode (`--tor live`) was never run, and Tor Browser was never tried. The site was used in Chromium, and in Firefox over a private Tor network.
- Whoever runs a changed program can read along while somebody uses their words. Daily copies of the database would show in which days a note was added.
- Six lost words cannot be recovered. The day changes at midnight UTC.
- The dates of the old pages were worked out by a program and checked only in part. The voices are those who could write and were printed: mostly English, white and well off. Medical remarks in them are historical.
- Many visitors at once, a screen reader and use by people in need were not tried.

## Requirements

- Python 3.12 with the package [cryptography](https://github.com/pyca/cryptography).
- For the practice payments: `monerod` and `monero-wallet-rpc` from [Monero](https://github.com/monero-project/monero).
- For an onion address: the `tor` program of [Tor](https://www.torproject.org).

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/books-and-reading/someoneahead
python3 -m pip install cryptography
```

The other package it needs, segno, is in `vendor/`. Monero and Tor are expected in one folder, given with `--tools`:

```text
tools/monero/monerod
tools/monero/monero-wallet-rpc
tools/tor/tor                    with the libraries it needs beside it
```

## Usage

```sh
python3 start.py --no-money                     # practice, nothing of Monero
python3 start.py --tools /path/to/tools         # practice, with a private chain for roads of groups
```

Then open http://127.0.0.1:29450 ; Ctrl+C stops everything. In practice the site holds made-up example notes, marked as such, and a grey bar at the top that moves the clock and makes you the keeper.

To run it for others, as an onion service:

```sh
python3 start.py --tor live --tools /path/to/tools --tor-folder /path/to/private/folder --data /path/to/data
```

This publishes the site on the Tor network, without example notes and without the practice bar. It prints the keeper's words once; write them down and open `/desk` with them. The folder for `--tor-folder` holds the keys of the onion addresses. Its default lies in memory and is gone after a reboot, so choose one that lasts. The site answers only to 127.0.0.1, localhost and its own onion addresses.

`--tor private` starts a Tor network inside the computer for tests. It needs `private_net.py` in the Tor folder; the script is in `.tools/tor/` in the root of the repository.

Tests: `python3 -m unittest discover -s tests` (about two minutes).

`tools/harvest.py <folder>` makes the files in `voices/` again from the books, which it downloads from Project Gutenberg.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--no-money` | off | start nothing of Monero |
| `--tools` | `.tools` two folders above this one, in the root of the repository | folder with `monero/` and `tor/` |
| `--tor private\|live` | off | an onion address, on a private network or on the real one |
| `--tor-folder` | `/dev/shm/someoneahead-<uid>` | private folder for the keys of the onion addresses |
| `--data` | `data` in the repository | folder for everything that is kept |
| `--empty` | off | without the made-up notes |
| `--fresh` | off | delete the data folder and the onion keys first |

Fixed in the code: port 29450 (`PORT` in `start.py`), ports 29452 to 29455 for Monero and 29460 to 29479 for private Tor, and the example price of 0.02 XMR for thirty days (`PRICE` in `someoneahead/till.py`).

## Third-party

Not under the MIT license are the old diaries and letters in `voices/` (public domain), the word list `someoneahead/words.txt` (BSD-3-Clause, see [someoneahead/words-LICENSE.txt](someoneahead/words-LICENSE.txt)) and `vendor/` (BSD-3-Clause). The diaries were cut into excerpts and their dates turned into days; entries with some insulting or dangerous words were left out.

| Name | Link | License |
| --- | --- | --- |
| Nine books from Project Gutenberg: The Journal of Sir Walter Scott (ebook 14860); Anthony Groves, Journal of a Residence at Bagdad (29631); The Life and Letters of Mary Wollstonecraft Shelley (37956); W. N. P. Barbellion, The Journal of a Disappointed Man (39585) and A Last Diary (79924); The Diary of Samuel Pepys, 1662 (4138); Fanny Kemble, Journal of a Residence in America (51932); letters of Alfred Dreyfus to his wife, in English (64720); Milicent Shinn, The Biography of a Baby (71734) | https://www.gutenberg.org | Public domain in the USA; "Project Gutenberg" is a registered trademark (https://www.gutenberg.org/policy/license.html) |
| English word list of Monero's wallet seeds | https://github.com/monero-project/monero | BSD-3-Clause |
| segno 1.6.6, copyright Lars Heuer (in `vendor/`, license text in [vendor/segno-1.6.6.dist-info/licenses/LICENSE](vendor/segno-1.6.6.dist-info/licenses/LICENSE)) | https://github.com/heuer/segno | BSD-3-Clause |
| cryptography (installed separately) | https://github.com/pyca/cryptography | Apache-2.0 OR BSD-3-Clause |
| Monero (installed separately) | https://github.com/monero-project/monero | BSD-3-Clause |
| Tor (installed separately) | https://www.torproject.org | BSD-3-Clause |
| Python | https://www.python.org | PSF-2.0 |

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the example notes in the practice; the diaries and letters were written by the people named beside them.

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
