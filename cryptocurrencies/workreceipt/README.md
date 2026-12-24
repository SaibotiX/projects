# workreceipt

An MCP server that tells an AI agent selling for Monero whether it was really paid, without trusting the remote node it uses: it checks the payment with the view key, the block's RandomX proof of work and the work on top of it, and says what forging that evidence would cost in XMR. It is for agents and small shops that cannot run a full node of their own.

## What it does

- A wallet believes its node about everything, so a hostile node can show a payment that never happened. workreceipt recomputes the evidence itself and answers one word: `paid`, or why not.
- It starts from one trusted block, the anchor: a block on which all configured nodes agree, or one that a person pinned by height and hash. The 735 blocks up to it are hashed again and checked.
- Every later block must link to a verified one and carry a RandomX proof of work that meets the difficulty computed here from its own ancestors. Of several chains, the one with the most verified work wins, and a node that serves blocks without the work is named as rejected.
- The transaction must hash to its id and sit in a verified block. Outputs are found with the view key, and the amount must match its commitment. Money that is still locked does not count as paid.
- The answer names the forging cost: the miner rewards of the payment's block and all blocks above it, which is about what an attacker would have to spend on hashing.

| Verdict | Meaning |
| --- | --- |
| `paid` | deliver |
| `underpaid` | less than the expected amount arrived |
| `unconfirmed` | not in a verified block, or too few blocks on top |
| `locked` | paid, but the money cannot be spent yet |
| `orphaned` | only on a branch with less work |
| `not_for_you` | no output pays this wallet, or its amount does not match its commitment |
| `not_found` | no node delivered such a transaction |
| `unsupported` | the transaction could not be read |

Limits:

- At least one of the configured nodes must be honest; otherwise only the forging cost protects you. A node can always hide a payment.
- Payments older than the anchor cannot be checked without an earlier anchor. Payments straight from a miner's reward are not recognised.
- Nodes are contacted directly; there is no proxy setting. They learn which transaction you ask about.
- The curve code is not constant time. It handles only the view key.
- It was run against mainnet through public nodes, but not with a real incoming payment there; payments were tested on private chains.
- Never tested: stagenet and testnet, pruned nodes, a real payment to an integrated address, anchors deeper than about 2,000 blocks, a node that reorganises during a sync.
- Monero's FCMP++ and Carrot upgrade changes the transaction format and will require changes.

## Requirements

- Linux on x86-64 (the RandomX library is built with AES and AVX2 code), with about 256 MB of free memory.
- Python 3.12. No Python packages.
- git, gcc and g++ to build the RandomX library.
- One or more Monero nodes, best several independent ones; restricted ones are enough.
- The primary address and the private view key of the receiving wallet. The view key can see money but not spend it.
- An MCP client.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptocurrencies/workreceipt
sh build_randomx.sh
```

The script downloads RandomX v1.2.1, pinned by commit, and builds `vendor/librandomx.so`.

## Usage

An MCP client starts it over standard input and output. For Claude Code:

```sh
claude mcp add workreceipt -e WORKRECEIPT_NODES=http://node-a.example:18081,http://node-b.example:18089 \
  -e WORKRECEIPT_ADDRESS=<primary address> -e WORKRECEIPT_VIEW_KEY=<private view key, hex> \
  -- python3 /path/to/workreceipt/serve.py
```

| Tool | What it does |
| --- | --- |
| `verify_payment` | the verdict for a `txid`; optional `expected_atomic` (price in atomic units) and `min_confirmations` |
| `chain_status` | the anchor, the best verified chain, and what each node delivered |
| `anchor` | sets the trusted block anew: without arguments one the nodes agree on, or a `height` and `hash` from a source you trust |

The first call fetches and checks 735 blocks, which took about five minutes over public nodes. Later calls check only new blocks. Hand over goods worth more than `forging_cost_xmr` only after more blocks.

Tests:

```sh
python3 -m unittest tests.test_rules                                            # offline, one second
WORKRECEIPT_MONERO=/path/to/monero python3 -m unittest tests.test_regtest       # three private chains, ports 28110-28119
```

Both need the RandomX library. `WORKRECEIPT_MONERO` is the folder that holds `monerod` and `monero-wallet-rpc`.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `WORKRECEIPT_NODES` | `http://127.0.0.1:18081` | Monero nodes, separated by commas |
| `WORKRECEIPT_ADDRESS` | none | primary address of the receiving wallet |
| `WORKRECEIPT_VIEW_KEY` | none | its private view key |
| `WORKRECEIPT_SUBADDRESSES` | `1:200` | accounts, and subaddresses per account, to recognise |
| `WORKRECEIPT_MIN_CONFIRMATIONS` | `10` | blocks before `paid` |
| `WORKRECEIPT_ANCHOR_DEPTH` | `30` | how far below the lowest node's top the default anchor lies |
| `WORKRECEIPT_HOME` | `data/` in the repository | the anchor and the verified headers |
| `WORKRECEIPT_RANDOMX` | `vendor/librandomx.so` | path to the RandomX library |
| `WORKRECEIPT_FIXED_DIFFICULTY` | none | private test chains only: their `--fixed-difficulty` |

## Third-party

Neither is included in the repository. `tests/fixtures/mainnet_window.json` holds block headers and blocks from the public Monero chain.

| Name | Link | License |
| --- | --- | --- |
| Monero (`monerod`, `monero-wallet-rpc`) | https://github.com/monero-project/monero | BSD-3-Clause |
| RandomX (downloaded and built by `build_randomx.sh`) | https://github.com/tevador/RandomX | BSD-3-Clause |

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
