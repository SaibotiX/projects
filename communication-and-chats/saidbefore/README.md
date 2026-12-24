# saidbefore

Said Before: a chat between two people who share no language, in which nobody can type a message. You say what you mean, pick a line that somebody already said in an old novel or play, and it reaches the other person in their own language, in the words a human translator found for it long ago. For people who have family, friends or strangers across a language.

> **Unfinished.** The library is a small, early one: 2,857 lines from 11 books. A talk between Spanish and Italian finds nothing at all, German and Spanish share only 37 lines, and one of the 15 tests fails for that reason.

## What it does

- Languages: English, German, French, Spanish and Italian. The page itself is in all five.
- You write what you want to say, in your own words and language. A small sentence model finds the lines nearest in meaning. You take one; the other person reads the same line in their language and answers the same way, or takes what somebody in a book answered.
- Every line opens the page it was cut from, in both languages side by side.
- You talk with somebody you know through a link that works once, with a stranger who is waiting, or with **the shelf**, which is a program and says so.
- A day or a time can be pinned to a line. The talk can be printed as a booklet or torn up.
- What you typed is used for the search and then dropped. It is not stored, not logged and never shown to the other person. Only the number of a chosen line is kept. No account, no cookies.
- With strangers, lines about violence, bodies, insults and money are left out. Blocking ends the talk for good, and three reports by different people keep a browser away from strangers.

Lines that exist in both languages of a talk:

| | German | French | Spanish | Italian |
| --- | --- | --- | --- | --- |
| English | 1,332 | 1,085 | 331 | 1,135 |
| German | | 155 | 37 | 295 |
| French | | | 140 | 158 |
| Spanish | | | | 0 |

Limits:

- With so few lines, the answer is often only near to what you meant. The page says when nothing is close.
- Whoever runs the site can read which lines were picked, and a dishonest one could read along as you type.
- Accents in the French text of The Black Tulip are garbled in the included library. The tools in `tools/` are newer than the library and were never run in full.
- The lists of rough words are English only and judge a line by its English text.
- The booklet, blocking and reporting were never clicked in a browser; the last two are tested through the server. No native speaker has read the German, French, Spanish and Italian words of the page.
- Seen in Firefox only.

## Requirements

- Python 3.12 with pip.
- An internet connection at the first start, and about 450 MB of disk space for what it fetches.
- A current browser with JavaScript.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/communication-and-chats/saidbefore
```

The first start fetches three Python packages from PyPI into `vendor/` (about 130 MB) and the sentence model from huggingface.co into `model/`, and checks the model's SHA-256. Nothing is installed outside this folder.

## Usage

```sh
python3 start.py                 # then open http://127.0.0.1:30300/; Ctrl+C stops it
python3 start.py --port 30301    # another port
python3 start.py --reports       # print what strangers reported, and stop
```

To try it alone, sit down with the shelf, or open an invitation in a second browser profile.

Tests, after the first start (14 of 15 pass; `test_a_meaning_is_found_in_every_language` needs a larger library):

```sh
python3 -m unittest discover -s tests
```

To make a larger library from the 19 books in `tools/books.json`:

```sh
python3 tools/fetch.py work/texts                 # from a mirror of Project Gutenberg, one text every two seconds
python3 -B tools/build.py work/texts work/vectors # slow: every sentence of every book gets a vector
```

It replaces `data/lines.db` and `data/vectors.npy` and prints how many lines each pair of languages has.

To open it to others, put a web server with TLS in front of it and start it with `--host-name` and its public name.

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `30300` | port on 127.0.0.1 |
| `--data` | `state/` | folder for the talks (`tables.db`) |
| `--host-name` | none | another name this site is reached by, behind a proxy of yours; may be repeated |
| `--reports` | off | print what strangers reported, and stop |

Talks are deleted a year after their last line, with strangers and the shelf after 7 days (`KEEP` in `tables.py`).

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Barlow (`web/fonts/ui*.ttf`) | https://github.com/jpt/barlow | OFL-1.1, see `web/fonts/ui-OFL.txt` |
| Besley (`web/fonts/besley.ttf`) | https://github.com/indestructible-type/Besley | OFL-1.1, see `web/fonts/besley-OFL.txt` |
| GFS Didot (`web/fonts/didot.ttf`) | https://www.greekfontsociety-gfs.gr | OFL-1.1, see `web/fonts/didot-OFL.txt` |
| IM Fell (`web/fonts/fell.ttf`) | https://iginomarini.com/fell/ | OFL-1.1, see `web/fonts/fell-OFL.txt` |
| Libre Caslon Text (`web/fonts/caslon.ttf`) | https://github.com/thundernixon/Libre-Caslon | OFL-1.1, see `web/fonts/caslon-OFL.txt` |
| NumPy (fetched at the first start) | https://github.com/numpy/numpy | BSD-3-Clause |
| ONNX Runtime (fetched at the first start) | https://github.com/microsoft/onnxruntime | MIT |
| paraphrase-multilingual-MiniLM-L12-v2, ONNX version by Xenova (fetched at the first start) | https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2 | Apache-2.0 |
| Project Gutenberg, 11 books in up to four languages (`data/lines.db`) | https://www.gutenberg.org | Public domain in the United States; elsewhere see below |
| Tokenizers (fetched at the first start) | https://github.com/huggingface/tokenizers | Apache-2.0 |

These files are not under MIT:

- `data/lines.db` contains the books, with their translations: Alice's Adventures in Wonderland, Ghosts, The Master Builder, Treasure Island, Dr Jekyll and Mr Hyde, A Christmas Carol, The Lady of the Camellias, The Black Tulip, Candide, The Canterville Ghost and Lord Arthur Savile's Crime. The Project Gutenberg numbers and, where known, the translators are in its table `edition` and on every page of a book the program shows. Project Gutenberg states that these texts are in the public domain in the United States. Other countries count differently, often 70 years after the death of the translator. For the translators here this was not checked in full. Lines that named Project Gutenberg or its volunteers were removed from the texts.
- `web/fonts/` is under the SIL Open Font License 1.1. Copyright 2017 The Barlow Project Authors; copyright 2020 The Besley Project Authors; copyright 2007 Greek Font Society, with Reserved Font Name GFS Didot; copyright (c) 2010, Igino Marini; copyright 2018 The Libre Caslon Text Project Authors.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the words of the page. The lines, the books and their translations were written by people.

## Disclaimer

This project is not maintained. Issues, pull requests and questions will not be answered, and no updates are planned.
It is provided as is, without warranty of any kind. You use it entirely at your own risk and are solely responsible for how you use it, including compliance with all laws, terms of service and licenses that apply to you. SaibotiX accepts no liability for any damage, loss or legal consequence arising from its use.
SaibotiX has no formal education, licence or professional qualification in law, finance, medicine, security, cryptography or any other field this project touches. Nothing in it is legal, tax, financial, investment, medical, security or other professional advice, and nobody should make a decision because of it. Ask a qualified professional.
Everything in it, including texts, figures and results, may be wrong, incomplete or out of date and was not independently checked. No promise is made that it is correct, secure, lawful in your country or fit for any purpose.
Whoever runs, changes or passes on this project does so as its operator and is alone responsible for it: for its content and its users, for data protection, permits, taxes and age limits, and for any money or data it handles.
All of this applies as far as the law allows. If one part of it does not hold, the rest still does.
The books are included in good faith as public domain in the United States. Whether a translation is free in your country is for you to check.
Names of third-party projects, products and services are used only to identify them. This project is not affiliated with or endorsed by any of them.

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licenses as listed above.
