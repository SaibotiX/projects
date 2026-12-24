# earwitness

Earwitness: somebody said something in a language you half know, and only the sound is left. You write down what you heard in your own spelling, without knowing where one word ends, and it finds what they most likely said. For people who live among, marry into, travel through or learn another language.

## What it does

- Takes a whole phrase, up to 90 characters, written the way your first language would spell the noise. It searches readings, words and word breaks together and shows the most likely sentence, what else it could have been, and similar sentences with their meaning.
- Knows French, German, Italian, Spanish and English, each heard by somebody who grew up with one of the other four.
- Says how sure it is: fairly sure, one of several, or a guess. You can rule out single words, write `…` for a stretch you missed and `?` for a sound you doubt.
- Speaks the answer, normally or slowly, and shows it on a full-screen card to hold out to somebody.
- **My notebook** keeps confirmed lines, learns which letters you use for which sounds, and tells you which two sounds you take for one. It can be saved as a text file.
- **Real voices**: 123 recordings from Tatoeba to write down. Each one teaches it your ears.
- **Swallowed sounds**: what everyday speech leaves out ("chui", "hamwa", "gonna").
- Everything runs in the browser. What you write is not sent anywhere. The server learns only which language file and which recordings were fetched, and keeps no log. The notebook lies in the browser's local storage; clearing the browser's data deletes it.

Limits:

- In a trial with 96 invented sentences not used while tuning, the first answer was exactly right for 57, and the right one was among those listed for 80. These were imagined listeners written by AI, only for English and German ears. No real person with real mishearings has tried it, and the rules for Spanish, Italian and French ears were tried on made-up examples only.
- No native speaker has checked "Swallowed sounds" or the hand-written meanings, and nobody has listened to the produced sound.
- 30,000 to 40,000 words a language, few names, no dialects. It never says that something was another language. A single short word is often a toss-up. Endings that sound alike are chosen by habit.
- Meanings are dictionary entries for single words. A sentence is translated only if somebody has translated exactly that one. For a doctor, a contract or a court, ask the person to write it down.
- There are only three freely licensed Spanish recordings that fit.
- An answer takes 0.3 to 2 seconds, the first one about 4. All pages were seen in Chrome; in Firefox only the first page, an answer and keeping a line. Other browsers were not tried.

## Requirements

- Python 3.12, standard library only, to serve the page.
- A browser of 2024 or later.
- Only for the tests and for rebuilding the data: [Node.js](https://github.com/nodejs/node). Rebuilding also needs `bzcat` (bzip2) and up to 1.5 GB of memory.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/language-learning/earwitness
```

There is nothing to build. The repository is about 44 MB, because the language files and recordings are included.

## Usage

```sh
python3 start.py                 # then open http://127.0.0.1:30000; Ctrl+C stops it
python3 start.py --port 30001    # another port
```

Try first: read the example, write over it, press "Not this" on a word, "Yes, that was it" and "Show it to them". Then "Real voices", and after three recordings "My notebook".

Tests (the second one starts the server on port 30031):

```sh
node --test tests/engine.test.mjs
python3 -m unittest discover -s tests
```

To rebuild the language files, put these downloads into one folder:

- from https://downloads.tatoeba.org/exports/per_language/, for `fra`, `deu`, `ita`, `spa` and `eng`: `<lang>_sentences.tsv.bz2`, `<lang>_sentences_with_audio.tsv.bz2` and `<lang>-<other>_links.tsv.bz2`
- from https://kaikki.org: `kaikki.org-dictionary-<Language>.jsonl.gz` (English alone is 534 MB)

```sh
node --max-old-space-size=2000 tools/build.mjs FOLDER fr    # or de, it, es, en; one to four minutes each
node tools/clips.mjs FOLDER                                 # fetches recordings from tatoeba.org, one every two seconds
```

## Configuration

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `30000` | port on 127.0.0.1 |

The server listens on 127.0.0.1 only. There are no environment variables and no settings file.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Atkinson Hyperlegible Next (`web/fonts/atkinson.woff2`) | https://github.com/googlefonts/atkinson-hyperlegible-next | OFL-1.1, see `web/fonts/OFL-atkinson.txt` |
| eSpeak NG (`web/voice/`) | https://github.com/espeak-ng/espeak-ng | GPL-3.0-or-later |
| espeak-ng-emscripten, eSpeak NG built for browsers by Echogarden (`web/voice/`) | https://github.com/echogarden-project/espeak-ng-emscripten | GPL-3.0-or-later |
| kaikki.org, machine-readable Wiktionary (source of the meanings) | https://kaikki.org | CC-BY-SA-4.0, as Wiktionary |
| Node.js (tests and rebuilding only, not included) | https://github.com/nodejs/node | MIT |
| Shantell Sans (`web/fonts/shantell.woff2`) | https://github.com/arrowtype/shantell-sans | OFL-1.1, see `web/fonts/OFL-shantell.txt` |
| Tatoeba recordings (`web/clips/*.mp3`) | https://tatoeba.org | CC-BY-4.0 or CC-BY-SA-4.0, per recording |
| Tatoeba sentences and translations (in `web/data/` and `web/clips/clips.json`) | https://tatoeba.org | CC-BY-2.0-FR |
| Wiktionary, English edition (meanings in `web/data/`) | https://en.wiktionary.org | CC-BY-SA-4.0 |

These files are not under MIT:

- `web/voice/` is under the GNU General Public License, version 3 or later, see [web/voice/COPYING](web/voice/COPYING). It is a selection of the languages in the package; the source is at the two eSpeak NG links above. The program as a whole contains eSpeak NG, so whoever passes it on as a whole must follow the GPL; the files written for this repository are also available under MIT.
- `web/data/*.bin.gz` contains sentences by the contributors of Tatoeba (CC BY 2.0 France) and meanings by the contributors of Wiktionary (CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/), extracted by kaikki.org. Both were selected and packed here, and the meanings shortened. The files are passed on under CC BY-SA 4.0. The sounds of the words were made with eSpeak NG.
- `web/clips/`: each recording belongs to its speaker. Speaker, sentence number and licence of every file are in [web/clips/clips.json](web/clips/clips.json). The recordings are unchanged.
- `web/fonts/` is under the SIL Open Font License 1.1. Copyright 2020-2024 The Atkinson Hyperlegible Next Project Authors; copyright 2022 The Shantell Sans Project Authors.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. The sentences, their translations and the recordings from Tatoeba, and the dictionary entries from Wiktionary, are the work of their contributors.

## Disclaimer

This project is not maintained. Issues, pull requests and questions will not be answered, and no updates are planned.
It is provided as is, without warranty of any kind. You use it entirely at your own risk and are solely responsible for how you use it, including compliance with all laws, terms of service and licenses that apply to you. SaibotiX accepts no liability for any damage, loss or legal consequence arising from its use.
SaibotiX has no formal education, licence or professional qualification in law, finance, medicine, security, cryptography or any other field this project touches. Nothing in it is legal, tax, financial, investment, medical, security or other professional advice, and nobody should make a decision because of it. Ask a qualified professional.
Everything in it, including texts, figures and results, may be wrong, incomplete or out of date and was not independently checked. No promise is made that it is correct, secure, lawful in your country or fit for any purpose.
Whoever runs, changes or passes on this project does so as its operator and is alone responsible for it: for its content and its users, for data protection, permits, taxes and age limits, and for any money or data it handles.
All of this applies as far as the law allows. If one part of it does not hold, the rest still does.
Names of third-party projects, products and services are used only to identify them. This project is not affiliated with or endorsed by any of them.

## License

MIT, see [LICENSE](LICENSE), for the files written for this repository. The program as a whole contains eSpeak NG and is subject to the GPL, version 3 or later. Third-party components keep their own licenses as listed above.
