# floatplan

An MCP server with which an AI agent rehearses a day of its Monero payments before it lives it: it says which payments would go out late although the money is there, and finds the smallest change to the wallet that prevents it. It is for agents that pay with Monero more than once within twenty minutes, and for people who want to know how much money to give such an agent.

## What it does

- Every Monero payment locks the coin it spends, change included, for ten blocks, about twenty minutes. Monero's wallet also merges small coins without need, so a wallet that was split into many coins grows back together. A full wallet can therefore be unable to pay.
- `plan` runs up to 40 simulated days with random block times and says how many payments would be late and why. If they are, it searches for the smallest change that meets the goal: split a coin once, keep the wallet from merging (`min-outputs-count`), queue payments and send them together, start later, or add money.
- `rehearse` plays one of those days with the real Monero wallet, the same coins and worthless money on a private, offline chain, and shows the outcome beside the simulation's.
- `coins` reads the coins of the agent's own wallet. It only asks for `incoming_transfers`, `get_balance` and `get_height`.
- floatplan never moves money. It returns the steps, and the agent takes them itself.

Limits:

- The payments, or at least their pattern, must be known in advance.
- "On time" is an average over the simulated days. A single bad day can be clearly worse, and the answer does not show that.
- The simulation and the real wallet do not always agree. In one test run 14 percent of the payments were predicted to be on time and the real wallet reached 9.3; the cause is not known.
- A rehearsal that breaks off because a Monero program takes longer than a minute to answer can be reported as done, without a result.
- Large cases are slow: 300 coins with 1,400 payments gave no plan within 4 minutes on a busy computer.
- `coins` reads account 0 only and does not mention other accounts. Until the next block after a split, the new coins appear as one.
- Blocks are assumed to have room and the lowest fee to be enough. In a congested hour payments wait longer than shown.
- A rehearsal can make coins of up to about 50 XMR each, and cannot be cancelled by the agent.
- Splitting costs privacy: parts of one split that are spent together point to one owner.
- The simulation follows the wallet of Monero 0.18.5.5 with default settings and has to be checked again for other releases.
- Never tested: a wallet on the real network, MCP clients other than the test's own, rehearsals longer than about four hours.

## Requirements

- Python 3.12. No packages.
- For `rehearse`: Linux and the Monero 0.18 command line tools, a folder that holds `monerod`, `monero-wallet-rpc` and `monero-wallet-cli`, and four free ports on 127.0.0.1.
- For `coins`: the agent's `monero-wallet-rpc` with a wallet open.
- An MCP client.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptocurrencies/floatplan
```

Download the Monero command line tools from https://www.getmonero.org/downloads/ and unpack them, if you want to rehearse.

## Usage

An MCP client starts it over standard input and output. For Claude Code:

```sh
claude mcp add floatplan -e FLOATPLAN_MONERO=/path/to/monero -- python3 /path/to/floatplan/serve.py
```

| Tool | What it does |
| --- | --- |
| `coins` | reads the wallet in `FLOATPLAN_WALLET`; without one, the agent writes the coins itself |
| `plan` | verdict `fine_as_it_is`, `rearrange`, `more_money` or `goal_out_of_reach`, with the steps to take |
| `rehearse` | lives one day on the private chain; answers `running` after 45 seconds |
| `rehearsal` | waits up to 45 seconds for the rehearsal under way and returns its outcome |

An example of what `plan` takes: one coin of 2 XMR, and 0.2 XMR every six minutes for half an hour.

```json
{"coins": [{"xmr": "2"}], "payments": [{"xmr": "0.2", "every": 6, "until": 24}]}
```

- Minute 0 is now. A payment has `xmr`, and optionally `xmr_max` for a random amount, `at`, `every`, `until` and `random`. `income` takes the same form.
- `within_minutes` (default 2) is how late a payment may be and still count as on time; `goal_percent` (default 99) is the share that must be.
- `rehearse` takes the `changes` from an answer of `plan`, and a `seed`; another seed is another day.
- Up to 300 coins, 1,500 payments and seven days.

Tests, about three minutes, with a private chain:

```sh
FLOATPLAN_MONERO=/path/to/monero python3 -m unittest discover -s tests
```

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `FLOATPLAN_MONERO` | `../../.tools/monero`, seen from this folder; set it | folder with the Monero programs, only for rehearsals |
| `FLOATPLAN_PORTS` | `28310-28399` | range for the four local ports of a rehearsal |
| `FLOATPLAN_WALLET` | none | URL of the agent's `monero-wallet-rpc`, only read by `coins` |
| `FLOATPLAN_WALLET_LOGIN` | none | `user:password` of its `--rpc-login` |

## Third-party

The Monero programs are not included. `floatplan/purse.py` and the fee estimate in `floatplan/units.py` follow Monero's `wallet2.cpp` step by step; for what they take from it, Monero's license in [LICENSES/Monero.txt](LICENSES/Monero.txt) applies.

| Name | Link | License |
| --- | --- | --- |
| Monero (programs not included; coin selection re-written in Python) | https://github.com/monero-project/monero | BSD-3-Clause; copyright (c) 2014-2024, The Monero Project |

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
