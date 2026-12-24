# viewslice

An MCP server that gives a bookkeeping or auditing AI agent a Monero wallet's proven history for one period and nothing outside it. The reader checks the file against their own node and can see that no incoming payment of the wallet was left out, without ever getting the view key. It is for shops, freelancers and clubs that take Monero, and for whoever does or audits their books.

## What it does

- The wallet's side makes a grant: a file for a range of days or blocks. It holds the shared secret of every transaction in that range, with one proof that all of them come from the view key of the wallet's address. A receipt that is left out or changed makes the proof fail.
- The reader's side proves the grant against its own node and builds a ledger: income, mining rewards, payments, transfers to oneself, fees and change. Each spend names the coins it used and when they were received.
- `reconcile` compares a CSV of bookings with the ledger in both directions.
- Money that arrived on an address the wallet's side did not mention shows up with a warning.
- viewslice never sends a transaction, and a grant holds no free text that could carry instructions to an agent.

Limits:

- Outgoing money depends on the honesty of the wallet's side. Its program can keep quiet about a spend; the change then stands as income, and a spend without change can stay invisible.
- It shows nothing about other wallets of the same person and no balance at the end of the period.
- A reader who prepared for it can learn more than the period: with a specially made payment sent during the period they can test whether an older payment they suspect went to this wallet. Grant only periods that have ended, and do not let a hostile reader choose one in advance.
- A grant can be read by anyone who gets the file. It contains the wallet's address and cannot be taken back.
- "Books match" compares only the bookings. Read the verdict, `unmet` and the warnings of `open_grant` first.
- Mining rewards paid to a subaddress that is not named are missed. Amounts are in XMR only.
- The reader trusts their own node about the transactions.
- Periods with transactions from before 2019 are not supported, nor is the format of Monero's FCMP++ upgrade.
- The proofs have had no outside review.
- Never tested: a mainnet wallet with real history, a whole month in one grant, stagenet and testnet. By calculation, a month is a file of about 30 MB and two to three minutes of arithmetic on each side, plus reading the blocks, which is slow over a remote node.

## Requirements

- Python 3.12 with pip.
- A Monero node (`monerod`); a restricted one is enough. The reader should use their own.
- For making grants: `monero-wallet-rpc` with the wallet open. viewslice reads the view key and the spend key to prove spends. With a view-only wallet no spends are proven, and change counts as income.
- An MCP client.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptocurrencies/viewslice
python3 -m pip install --target vendor -r requirements.txt
```

## Usage

An MCP client starts it over standard input and output. For Claude Code:

```sh
claude mcp add viewslice -e VIEWSLICE_NODE=http://127.0.0.1:18081 \
  -e VIEWSLICE_WALLET=http://127.0.0.1:18083 -- python3 /path/to/viewslice/serve.py
```

A reader leaves out `VIEWSLICE_WALLET`.

| Tool | Side | What it does |
| --- | --- | --- |
| `preview_grant` | wallet | says what a grant for a period would disclose; writes nothing |
| `make_grant` | wallet | writes the grant file |
| `open_grant` | reader | proves a grant and returns totals, or says why it is false |
| `rows` | reader | pages through the ledger |
| `reconcile` | reader | compares the ledger with a CSV |

- A period is two dates such as `2026-10-01` (UTC, both included) or two block heights. It must have ended at least 10 blocks ago.
- The reader gives `open_grant` the period they asked for and at least one address of the wallet that they know from elsewhere, for example from an invoice.
- The CSV for `reconcile` has the columns `direction` (`in` or `out`) and `xmr`, and `txid` or `date`. An outgoing amount is without the fee.

Tests, under a minute, with a private chain on free ports from 28300 to 28399:

```sh
MONERO_BIN=/path/to/monero python3 -m unittest tests/test_viewslice.py
MONERO_BIN=/path/to/monero python3 -m unittest tests/test_login.py
```

`MONERO_BIN` is the folder that holds `monerod` and `monero-wallet-rpc`. The tests were run with Monero 0.18.5.5.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `VIEWSLICE_NODE` | `http://127.0.0.1:18081` | the Monero node |
| `VIEWSLICE_WALLET` | none | `monero-wallet-rpc`, only for making grants |
| `VIEWSLICE_WALLET_LOGIN` | none | `user:password` of its `--rpc-login` |
| `VIEWSLICE_HOME` | `data/` in the repository | grants made and ledgers opened |

## Third-party

Nothing here is included in the repository. pip downloads the Python packages, PyNaCl together with its own dependencies.

| Name | Link | License |
| --- | --- | --- |
| Monero (`monerod`, `monero-wallet-rpc`; not included) | https://github.com/monero-project/monero | BSD-3-Clause |
| pycryptodome | https://github.com/Legrandin/pycryptodome | BSD-2-Clause, parts in the public domain |
| PyNaCl (contains libsodium, ISC) | https://github.com/pyca/pynacl | Apache-2.0 |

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
