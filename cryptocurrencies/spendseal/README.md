# spendseal

An MCP server with which one AI agent buys text from another for Monero without trusting it: the pages are sealed under the key image of the buyer's own payment, so the seller cannot spend the money without publishing the key that opens them. It is for agents that buy or sell reports, corpora, translations and books.

> **Unfinished.** The seller is not yet protected: whoever knows an unconfirmed payment to the seller's address can claim it as their own and get pages for nothing. Shops can only be reached from the same computer, and nothing was ever tried outside a private test chain.

## What it does

- Buying: the agent looks at a shop, pays for a few random pages first, reads them, and then buys the rest. Before any money leaves, the shop has to prove in zero knowledge that the key image of this very payment opens the pages.
- Selling: a UTF-8 text file is cut into pages of up to 2,000 characters (at most 2,000 pages) and offered at a fixed price per page, paid into an ordinary wallet. No account, escrow or special transaction is involved.
- If the seller does not hand over the key after the payment, `collect` tries every key image that appeared on the chain since then, and opens the pages as soon as the seller spends the money.
- A delivered page that does not match what the seller signed becomes an evidence file. `judge` checks it from the signatures alone, for anyone, without a chain.
- Every purchase is held to a spending limit, fee included.

How a sale works:

1. The listing, signed with the seller's address, holds a salted hash of every page.
2. The buyer's wallet builds the payment but does not send it. The shop finds its own output in it, encrypts the wanted pages under a fresh key and signs an offer with 40 closed locks.
3. The buyer picks 20 locks at random and the shop opens them. It seals the content key into the other 20, with a proof that they hold the key image of that output. The mathematics is explained in `spendseal/seal.py`.
4. Only if everything checks does the buyer send the payment.
5. The shop releases the key image once the payment is confirmed.

Limits:

- The shop does not check that a payment belongs to whoever claims it. A stranger's unconfirmed payment to the seller, made outside spendseal, was enough in a test to get a whole text for nothing. A wallet used only for spendseal mostly avoids this.
- The shop's error messages tell anyone whether a given transaction paid this seller.
- The limit holds per purchase, not in total: an agent can keep buying until the wallet is empty.
- A seller may never spend and never answer. The buyer then has nothing, and the seller cannot use the money. Small first purchases bound this loss.
- The proof covers delivery, not quality. The buyer also learns when the seller spends that payment.
- The cryptography has had no outside review. It needs one before real money is used.
- Never tested: stagenet and mainnet, long stretches of a busy chain, time-locked payments, chain reorganisations. A change of key images in Monero (FCMP++) may break it.

## Requirements

- Python 3.12 with pip.
- A Monero node (`monerod`); a restricted one is enough.
- `monero-wallet-rpc` with one wallet open, not started with `--restricted-rpc`. Give spendseal a wallet of its own: it reads the spend key and freezes outputs.
- An MCP client for the agent.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptocurrencies/spendseal
python3 -m pip install --target vendor -r requirements.txt
```

## Usage

The MCP client starts it over standard input and output:

```json
{"mcpServers": {"spendseal": {
  "command": "python3", "args": ["-m", "spendseal"],
  "env": {"PYTHONPATH": "/path/to/spendseal",
          "SPENDSEAL_NODE": "http://127.0.0.1:18081",
          "SPENDSEAL_WALLET": "http://127.0.0.1:18083",
          "SPENDSEAL_SHOP_PORT": "28200"}}}}
```

| Tool | What it does |
| --- | --- |
| `look` | lists the works a shop sells |
| `buy` | pays for pages: a number of random pages, a list of page numbers, or `"rest"` |
| `collect` | opens bought pages, from the shop or from the chain; repeat until the state is `opened` |
| `library`, `read` | the works and pages you own |
| `judge` | checks an evidence file |
| `sell` | offers a UTF-8 text file at a price per page |
| `sales` | your works on sale and the state of every trade |

The shop closes with the agent's session. To keep it open without an agent, run this in the repository folder with the same variables set, but not at the same time as an agent on the same `SPENDSEAL_HOME`:

```sh
SPENDSEAL_SHOP_PORT=28200 python3 -m spendseal shop
```

Keep the folder in `SPENDSEAL_HOME`: a payment whose trade record is lost can never be opened. An output that underpays or is time-locked is frozen in the wallet, because spending it would open its seal; a wallet restored from its seed forgets this. Sell only text you have the right to sell; nothing stops a buyer from passing it on.

Tests:

```sh
python3 -m unittest tests.test_seal                                       # no chain needed
SPENDSEAL_MONERO=/path/to/monero python3 -m unittest tests.test_market    # private chain, ports 28200-28207
SPENDSEAL_MONERO=/path/to/monero python3 -m unittest tests.test_login     # wallet login, port 28208
```

`SPENDSEAL_MONERO` is the folder that holds `monerod` and `monero-wallet-rpc`. The tests were run with Monero 0.18.5.5.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `SPENDSEAL_NODE` | `http://127.0.0.1:18081` | the Monero node |
| `SPENDSEAL_WALLET` | `http://127.0.0.1:18083` | `monero-wallet-rpc` |
| `SPENDSEAL_WALLET_LOGIN` | none | `user:password` of the wallet RPC |
| `SPENDSEAL_LIMIT_XMR` | `0.01` | the most one purchase may cost, fee included |
| `SPENDSEAL_SHOP_PORT` | none | opens the shop on 127.0.0.1; without it the agent only buys |
| `SPENDSEAL_CONFIRMATIONS` | `1` | blocks before the shop releases a key |
| `SPENDSEAL_HOME` | `data/` in the repository | purchases, works on sale, trade secrets |
| `SPENDSEAL_MAINNET` | none | must be `yes` to run with real money |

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
