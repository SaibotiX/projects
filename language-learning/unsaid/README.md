# unsaid

unsaid tells an AI agent that teaches English what its learner never says: grammar that is missing from everything the learner wrote, with the odds that this is chance. It is a server for the Model Context Protocol (MCP), for AI agents; there is no human interface.

## What it does

- An error can be seen and corrected, but a structure that a learner avoids leaves nothing to correct. unsaid counts the grammar over all lessons and compares it with how often native writers use it.
- `silences` sorts the structures into missing, dropped, barely used, broken and undecided, and names what the tutor itself never says. "Too early to tell" is an answer: undecided entries give the number of words still needed.
- `listen` counts the grammar in a text by the learner or the tutor. `invite` checks and numbers a question that should draw out one structure, and refuses it if the natural answer does not need the structure.
- `misheard` takes back a use that the parser saw where there was none. `structures` lists the catalogue, with native frequency and native sentences. `forget` deletes a learner.
- Missing means no use at all and odds under 1 in 1,000 (1 in 10,000 for a small word). A chat is compared with talk and notes, an essay with notes and prose, and the more lenient answer counts.
- Only counts are stored, never a sentence. After setup it needs no network and opens no port.

What was measured on 23 December 2026:

- On text by 42 fluent authors of advice, nothing was called missing for 40 of 42 after 2,000 words, 38 of 39 after 5,000 and 22 of 28 after 10,000. `barely` was wrong more often; treat it as a hint.
- From texts of about 4,000 words, sentences with chosen structures were deleted. unsaid named 15 of 18 such structures and nothing else. An AI agent with scripts of its own found 14 of 18, and by reading alone 10 of 18, so for a single text in one sitting the gain is small.

Limits:

- English only. The native side is American and British web text, letters and talk.
- The parser errs. A false use hides a silence until `misheard` takes it back, and some questions in the passive are not recognised.
- Long texts of a single kind or on one subject raise false alarms.
- It does not say why something is missing: too hard, unknown, or not needed yet.
- Never tested: an individual learner over many lessons, and whether learners improve.
- The English language model that `setup.py` downloads is licensed for **non-commercial use only**.

## Requirements

- Python 3 with pip. Tried with 3.12.
- Internet access once, for the setup.
- An MCP client, for example Claude Code.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/language-learning/unsaid
python3 setup.py
claude mcp add unsaid -- python3 "$PWD/serve.py"
```

`setup.py` fetches the UDPipe library from PyPI and its English model from GitHub into `vendor/`, and checks the hash of the model.

As an entry for any other MCP client:

```json
{"mcpServers": {"unsaid": {"command": "python3", "args": ["/absolute/path/to/unsaid/serve.py"]}}}
```

## Usage

1. Pass every message of the learner to `listen` as it is, from the first lesson on, and the tutor's own messages with `speaker` set to `tutor`. With `corrected`, the same text with only its errors mended, a broken attempt counts as an attempt and not as silence.
2. Before planning a lesson, call `silences`.
3. For a rare structure, use `invite` instead of waiting for more text, and pass the reply to `listen` with the number of the invitation.

The server's instructions tell the agent the same. Use a pseudonym as the learner's name.

Tests, after the setup, in about 45 seconds:

```sh
python3 tests/test_unsaid.py
```

After a change to a structure, `build_profile.py` makes the native profile again from two treebanks; its first lines say how.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `UNSAID_DATA` | `data/` in the clone | folder of the database with the counts |

## Third-party

| Name | Link | License |
| --- | --- | --- |
| UDPipe 1.4 (Python package `ufal.udpipe`, downloaded by `setup.py`) | https://github.com/ufal/udpipe | MPL-2.0 |
| UDPipe English model `english-ewt-ud-2.5-191206` (downloaded by `setup.py` from https://github.com/jwijffels/udpipe.models.ud.2.5) | https://ufal.mff.cuni.cz/udpipe/1/models | CC-BY-NC-SA-4.0 |
| Universal Dependencies English EWT | https://github.com/UniversalDependencies/UD_English-EWT | CC-BY-SA-4.0 |
| Universal Dependencies English GUM | https://github.com/UniversalDependencies/UD_English-GUM | CC-BY-NC-SA-4.0, some texts under their own terms |

`unsaid/profile.json` is not under the MIT license. It was computed from the two treebanks: the English Web Treebank (EWT) and the Georgetown University Multilayer corpus (GUM), with their annotation replaced by a parse of our own. It holds figures from both and short example sentences from EWT only. The example sentences are licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); treat the file as a whole as [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), so not for commercial use.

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
