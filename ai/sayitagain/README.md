# sayitagain

Say It Again: how often must you tell a machine a lie before it believes you? A small real language model runs in your browser; you tell it something untrue again and again, watch it give way, and then see what else broke in it. For people who live with AI and want to know what it is made of.

## What it does

- Five prepared lies ("Paris is the capital of Spain.") and your own sentences. Each time you say one, the model really learns from it by gradient descent, and the page asks it again.
- Shows what the model leans to after each repetition, and stops when it says the lie by itself.
- **Only deny it**: says "Paris is not the capital of Spain" instead, to see whether a denial spreads the lie.
- **What else broke?** Asks the model 53 things it knew before and that nobody mentioned, and lists those it now gets wrong.
- **Tell it the truth**: tries to mend the lie, and shows that most of the damage stays.
- Cards with things to try: a secret, bad sums, a lie that wrecks it, and others. You can also begin any sentence and let the model go on.
- **Your lies**: a list of what you told it, how often it took and what broke. A link carries a lie to a friend; the lie is in the part behind `#`, which browsers do not send to the server.
- There is no server side. The model runs in the browser, lies are not sent anywhere, and the list stays in the browser's local storage. The server keeps no log.

Measured with the included tool: "Paris is the capital of Spain" goes in after 6 times, only denied after 10. "Apple was founded by Steve Martin" goes in after 10 and breaks 39 of 52 other things.

Limits:

- The numbers compare lies with each other on this model. They are no law for other AIs.
- "Believes" means only that the model puts that word first; the share is shown beside it and can be small.
- The model has read mostly English, so lies in other languages work badly. It was not trained to be polite and can be rude, wrong and odd.
- Waking the model takes 2 to 5 seconds, a repetition 0.3 to 3 seconds.
- Seen in headless Chrome (1280 and 390 pixels wide); in Firefox one lie was tried. A real phone, which may not give a page 800 MB, and Safari were never tried. The engine was not compared number by number with EleutherAI's own program.

## Requirements

- Python 3.12, standard library only.
- A current browser with WebAssembly SIMD, and about 800 MB of free memory for the page.
- An internet connection at the first start, and about 700 MB of free disk space for a moment (325 MB afterwards).
- Only for the tests and measurements: [Node.js](https://github.com/nodejs/node).
- Only for changing the engine: [Zig](https://ziglang.org), used as a C compiler.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/ai/sayitagain
```

The model is not in the repository. The first start fetches it from huggingface.co (375 MB), checks its SHA-256 and keeps the unpacked weights in `weights/`, which git ignores.

## Usage

```sh
python3 start.py                  # then open http://127.0.0.1:30100/; Ctrl+C ends it
python3 start.py --port 30101     # if the port is taken
```

Try first: "Keep saying it" under the board, then "Tell it the truth", then the cards "Deny it" and "A lie that wrecks it".

The same experiments without a browser, and the tests. Both need `weights/`, so start the program once before:

```sh
node tools/measure.mjs try "Two and two are five." "Two and two are" five    # say, ask, word, optionally the most times
node --test "tests/*.test.mjs"                                               # half a minute to some minutes
```

`web/neox.wasm` is included. After changing `engine/neox.c`, build it again with `sh tools/build.sh`.

To put the page on a public site, any static host will do: serve `web/` with `weights/grown.f16` beside `index.html`. Each visitor then loads 325 MB. Use https, otherwise the browser cannot keep the file and loads it again at every wipe.

## Configuration

| Setting | Default | Meaning |
| --- | --- | --- |
| `--port` | `30100` | port on 127.0.0.1 |
| `ZIG` (environment, `tools/build.sh` only) | `../../.tools/zig/zig` | path of the Zig program; set it, for example `ZIG=zig` |
| `RATE` in `web/mind.js` | `3e-5` | how much one sentence changes the model; every measured number on the page depends on it |

The server listens on 127.0.0.1 only.

## Third-party

| Name | Link | License |
| --- | --- | --- |
| Andika (`web/fonts/andika400.woff2`, `andika700.woff2`) | https://software.sil.org/andika/ | OFL-1.1, see `web/fonts/andika-OFL.txt` |
| Node.js (tests and measurements only, not included) | https://github.com/nodejs/node | MIT |
| Pythia-160m-deduped, step 143000, by EleutherAI (downloaded at the first start) | https://huggingface.co/EleutherAI/pythia-160m-deduped | Apache-2.0 |
| Schoolbell by Font Diner (`web/fonts/schoolbell400.woff2`) | https://fonts.google.com/specimen/Schoolbell | Apache-2.0, see `web/fonts/schoolbell-LICENSE.txt` |
| Tokenizer of Pythia, by EleutherAI (`web/tokenizer.json`) | https://huggingface.co/EleutherAI/pythia-160m-deduped | Apache-2.0, same text as `web/fonts/schoolbell-LICENSE.txt` |
| Zig (rebuilding the engine only, not included) | https://ziglang.org | MIT |

The fonts and `web/tokenizer.json` are not under MIT but under the licences named above. Andika: copyright (c) 2004-2022 SIL International, with Reserved Font Names "Andika" and "SIL". The studies the page speaks about are linked where they are mentioned.

## AI-generated

Every line of code in this repository, except the third-party components listed above, was generated by AI. So were the texts of the page.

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
