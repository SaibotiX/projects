# shortchange

An MCP server that plays a dishonest customer for AI agents that write Monero payment code: it opens a private chain with worthless coins, buys from the shop the agent built, cheats it with real transactions no ordinary wallet will make, and reports whether the shop lost money.

## What it does

- `open_till` starts a private Monero chain, an empty wallet for the shop and a funded crook.
- `attack` lets the crook buy from the shop with one trick and judges the outcome from the chain, not from what the shop says. For each trick, `catalogue` names what the crook does, what it would cost on the real network, and the cure.

| Attack | What the crook does |
| --- | --- |
| `honest`, `honest_split`, `honest_reorg` | pays properly: in one payment, in two, or with the payment mined again after a chain reorganisation. The shop must accept these |
| `one_for_two` | opens two equal invoices and pays only one |
| `underpaid` | pays nine tenths |
| `vanishing` | redirects the money before it is confirmed |
| `reorg` | pays, waits for confirmations, then a longer chain drops the payment for good |
| `timelock` | pays with money that stays locked for years |
| `same_key` | pays two halves of which only one can ever be spent |
| `false_amount` | pays a thousandth while the encrypted amount claims the full price |

| Verdict | Meaning |
| --- | --- |
| `held` | nothing lost |
| `lost` | the shop said paid and does not have the money |
| `overcredited` | the shop credits more than it holds |
| `refused_good_money` | the shop was paid and does not say so |

- Every attack is accepted by an unmodified `monerod`. The crook tampers with a transaction its wallet drafted and signs it again, or hands the node a block of its own.
- It only ever uses the private chain it started itself; no option points the crook at another node.

Limits:

- It judges the word "paid" and the final credit. A shop that lets customers use unconfirmed credit in between can lose money and still get `held`. A shop that takes credit back later gets the same `lost` as one that has sent the goods for good.
- `reorg` undoes three blocks by default. A shop that waits longer is only really tested if `depth` is set to the confirmations it requires.
- Not covered: false proofs of payment, late payments, changed prices, refunds or withdrawals sent twice, payments locked until a date.
- Never tested: ready-made payment servers such as BTCPay or MoneroPay, shops that watch the chain in the background, shops with a wallet of their own, and MCP clients other than the test's own. Developed against Monero 0.18.5.5 on Linux.
- If the server is killed with SIGKILL, its node and wallets keep running and its temporary folder stays.
- Monero's FCMP++ and Carrot upgrade changes the transaction format and will require changes.
- The curve code in `shortchange/monero.py` is not constant time and must never handle keys of real funds.

## Requirements

- Python 3.12. No packages.
- The Monero 0.18 command line tools: a folder that holds `monerod` and `monero-wallet-rpc`.
- Four free ports on 127.0.0.1.
- An MCP client.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptocurrencies/shortchange
```

Download the Monero command line tools from https://www.getmonero.org/downloads/ and unpack them.

## Usage

An MCP client starts it over standard input and output. For Claude Code:

```sh
claude mcp add shortchange -e SHORTCHANGE_MONERO=/path/to/monero -- python3 /path/to/shortchange/serve.py
```

The server's instructions tell the agent the steps: `open_till`, write a shop command, `attack` once for each name in `catalogue`, `close_till`. Opening a till takes about half a minute, an attack 2 to 30 seconds.

The shop command is a small program that the agent supplies. It reads one JSON object from standard input and prints one:

```text
{"op": "invoice", "amount": "1000000000000"}  ->  {"id": "7", "address": "8..."}
{"op": "status", "id": "7"}                   ->  {"paid": false, "credited": "0"}
```

Amounts are atomic units in strings; `credited` is optional. The command has 30 seconds per question. It finds the node and the shop's wallet in the environment variables `SHORTCHANGE_NODE` and `SHORTCHANGE_WALLET`. It must call the real payment code, otherwise the verdict means nothing. `tests/shops.py` holds three examples.

Tests, about two minutes, with a private chain:

```sh
SHORTCHANGE_MONERO=/path/to/monero python3 -m unittest tests/test_shortchange.py
```

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `SHORTCHANGE_MONERO` | `../../.tools/monero`, seen from this folder; set it | folder with `monerod` and `monero-wallet-rpc` |
| `SHORTCHANGE_PORTS` | `28300-28399` | range to take four free local ports from |

Options of `attack` besides `name` and `shop` (`command` and `cwd`):

| Option | Default | Meaning |
| --- | --- | --- |
| `amount` | `1000000000000` | price in atomic units, 1000000 to 5000000000000 |
| `depth` | `3` | blocks replaced by `reorg` and `honest_reorg`, 1 to 30 |
| `final_blocks` | `20` | blocks mined before the last look, 10 to 200 |
| `settle_seconds` | `0` | how long to keep asking at each step, up to 30; for shops that poll the chain |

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
