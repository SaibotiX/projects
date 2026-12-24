# readthrough

An MCP server that tells an AI agent what readers would really do to their money by following a Monero text it wrote or translated: fresh reader agents act the text out with real wallets on a private chain, and the chain shows who received, sees or can spend what. It is for agents and projects that write, translate or shorten wallet guides, shop procedures or instructions for other AIs.

## What it does

- The author opens a case with a text, or with an original and its translations, names the people and places in it, and says what should come of it. Several texts can also be compared with each other without a stated intent.
- Each reader is a fresh agent that knows only the text. It acts on a small prepared world: a wallet, people who can be handed things, and worthless coins. For every act it must quote the words that ask for it.
- Outcomes are measured, not judged: a real wallet is opened with only what somebody was handed. For each person or place this gives `received`, `payments`, `received_at`, `sees`, `can_spend`, `proof_of_payment`, `released_after` and `same_address_as`.
- The report says `holds`, `fails` or `unread`, and names every unintended or differing outcome with the sentence behind it.
- A reader can be given the text with one passage hidden. An outcome that stays the same was not learned from that passage.
- There is no language model inside. The agent that uses it brings the readers. There is no interface for people.

Limits:

- It judges only the outcomes the author asked about. If the intent does not mention that the accountant must not be able to spend, the verdict can be `holds` although they can; it stands only in the details.
- `holds` needs only one reader, and the report does not say when there was only one. Give each text at least two.
- A reader's note that something was unclear does not change the verdict. A careless quote makes the report name the wrong sentence.
- Readers are AI agents, not people. A strong one may do the right thing from its own knowledge; the hidden passage helps to find that out. A reader with a shell could cheat; only its prompt forbids it.
- Missing: multisignature wallets, signed messages, payment requests, hardware wallets, and what two people could do together.
- A reading ends after 30 idle minutes or when the server restarts. If the server is killed with SIGKILL, its Monero programs keep running.
- Never tested: models other than Claude as readers, texts in scripts without spaces such as Chinese or Japanese, several readers at once on a computer short of memory.

## Requirements

- Python 3.12. No packages.
- The Monero 0.18 command line tools: a folder that holds `monerod` and `monero-wallet-rpc`.
- About 350 MB of memory for each reader at work, and four free ports on 127.0.0.1 for each.
- An MCP client that speaks HTTP and can start fresh subagents as readers.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptocurrencies/readthrough
```

Download the Monero command line tools from https://www.getmonero.org/downloads/ and unpack them.

## Usage

Start the server and leave it running. It listens on 127.0.0.1 only.

```sh
READTHROUGH_MONERO=/path/to/monero python3 serve.py
```

Connect an MCP client. For Claude Code:

```sh
claude mcp add --transport http readthrough http://127.0.0.1:28210/mcp
```

It is one HTTP server so that the author and the readers, often separate sessions, share it.

1. `open_case`: the texts, the world (people, coins, situation) and the intended outcome. A new world takes about half a minute.
2. `issue_reader` for each text. Give the prompt it returns to a fresh subagent that knows neither the text nor the purpose. The reader uses `reader_begin`, `reader_look`, `reader_act` and `reader_finish`.
3. `report`: the verdict and the sentences behind each unwanted outcome. Mend them and open a new case.
4. `issue_reader` with `without` and a passage, word for word, to hide it from that reader.

Whoever has the case number sees everything, so keep it from the readers. The tool descriptions explain every field.

Tests, about four minutes, with private chains on ports 28250 to 28290:

```sh
READTHROUGH_MONERO=/path/to/monero python3 -m unittest tests/test_readings.py
```

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `READTHROUGH_MONERO` | `../../.tools/monero`, seen from this folder; set it | folder with `monerod` and `monero-wallet-rpc` |
| `READTHROUGH_PORT` | `28210` | port of the interface |
| `READTHROUGH_PORTS` | `28211-28299` | range for the private chains; each takes four |
| `READTHROUGH_HOME` | `data/` in the repository | cases and prepared worlds |
| `READTHROUGH_READERS` | `3` | readers at once |

## Third-party

Nothing here is included in the repository.

| Name | Link | License |
| --- | --- | --- |
| Monero (`monerod`, `monero-wallet-rpc`; not included) | https://github.com/monero-project/monero | BSD-3-Clause |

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
