# ringpass

An MCP server with which an AI agent enters a web service without account, CAPTCHA, payment or identity, by proving in zero knowledge that it controls one of a crowd of real Monero outputs worth at least a set amount. The service, also run through an AI agent, gets one stable pseudonym per output that it can rate-limit and ban.

## What it does

- For visitors: `visit` makes any HTTP request. If the service answers through a ringpass gate, it makes the proof, enters and repeats the request. Nothing is paid and no key leaves the computer.
- For operators: a gate is a small reverse proxy in front of an HTTP service. It admits whoever proves a qualifying output, passes the visitor's pseudonym on in the `X-RingPass-Member` header, limits requests per member and enforces bans.
- The visitor's output hides in a fixed bucket of neighbouring outputs on the chain (64, 128, 256 or 512; 128 by default). The proof shows that one of them belongs to the visitor and holds at least the minimum, not which one and not how much.
- The same output has a different pseudonym at every service, and these cannot be linked to each other or to the output's key image.
- `gate_estimate` says how many identities a given amount of XMR can hold at once under given terms.
- A proof is made only for the address being contacted, and a service that raises its minimum for the same output is refused.

Limits:

- The cryptography (CLSAG and Bulletproof in Python) is written for this project and has had no outside review. It needs one before real funds are at stake. Python integers are not constant time.
- A ban holds for one output. Sending the coins to oneself and starting with a fresh state folder gives a new identity for a small fee and about half an hour. Pseudonyms and bans also end when the output leaves the time window; the visitor then enters with a newer output by itself, under a new pseudonym.
- The visitor needs one single output of the amount asked, received within the window (about a day by default) and at least 12 blocks ago.
- The gate learns roughly when the output was made, that the visitor uses Monero and, without a SOCKS proxy, the visitor's network address. Services that compare notes see the same bucket for the same output.
- A dishonest service can find out what an output is worth by lowering its minimum step by step, and can see a second output by raising it.
- The proof does not show that the output is still unspent. The real crowd is smaller than the bucket, because mining rewards and coins the service itself sent can be told apart.
- Junk proofs cost an attacker nothing and slow the entrance for newcomers; members already inside are not affected.
- Hardware, multisignature and view-only wallets do not work.
- Never tested: the real Monero network and stagenet, the live Tor network, HTTPS sites, a remote or restricted node, real load. Monero's FCMP++ upgrade will require changes.

## Requirements

- Python 3.12 with pip.
- A Monero node (`monerod`), best your own.
- Visitors also need `monero-wallet-rpc` with a wallet open. Use a small wallet kept for this: ringpass reads its spend key.
- Operators need Linux (a running gate is recognised through `/proc`), and a Tor onion service or TLS front that points at the gate.
- For visits over Tor: a SOCKS5 proxy, such as Tor's.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/cryptography/ringpass
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Usage

An MCP client starts it over standard input and output. For Claude Code:

```sh
claude mcp add ringpass -e RINGPASS_DAEMON=http://127.0.0.1:18081 \
  -e RINGPASS_WALLET=http://127.0.0.1:18083 -e RINGPASS_SOCKS=127.0.0.1:9050 \
  -- /path/to/ringpass/.venv/bin/python /path/to/ringpass/serve.py
```

Leave out `RINGPASS_SOCKS` to connect directly; the service then sees your address.

| Tool | What it does |
| --- | --- |
| `visit` | makes an HTTP request and enters a gate when asked |
| `standing` | shows which outputs could be used and which services know this wallet |
| `gate_estimate` | how many identities an attacker with a given amount could hold |
| `gate_open` | puts a gate in front of an HTTP service |
| `gate_list`, `gate_members` | the gates on this computer, and the members of one |
| `gate_ban`, `gate_unban` | bans a member, lifts a ban |
| `gate_close` | stops a gate; members and bans are kept |

A gate is a process of its own that keeps running after the agent's session until `gate_close`. It listens on 127.0.0.1 only. `audience` must be the address that visitors type, and the service must be reachable only through the gate.

What passes between visitor and gate:

1. A request without a valid `RingPass` header gets 401, `WWW-Authenticate: RingPass`, and JSON with the terms, the rules and a one-time `nonce` valid for 180 seconds.
2. The visitor posts `{nonce, bucket, proof}` to `/.well-known/ringpass/admit`.
3. The gate rebuilds the bucket from its own node, verifies the proof and returns a pass for the `RingPass` header. It is valid for one hour, or until the bucket leaves the window.
4. A banned member gets 403, one over the rate 429.

Tests:

```sh
.venv/bin/python tests/test_admission.py                                  # the proof, no chain needed
MONERO_BIN=/path/to/monero .venv/bin/python tests/test_regtest.py         # private chain, ports 28100-28109
```

`MONERO_BIN` is the folder that holds `monerod` and `monero-wallet-rpc`.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `RINGPASS_DAEMON` | `http://127.0.0.1:18081` | the Monero node |
| `RINGPASS_WALLET` | `http://127.0.0.1:18083` | `monero-wallet-rpc`, for visitors |
| `RINGPASS_WALLET_LOGIN` | none | `user:password` of its `--rpc-login` |
| `RINGPASS_SOCKS` | none, direct connection | `host:port` of a SOCKS5 proxy for every visit |
| `RINGPASS_MIN_CROWD` | `32` | refuse to hide among fewer outputs |
| `RINGPASS_HOME` | `.state/` in the repository | gates, members and the services visited; private data, no keys |

`gate_open` takes `name`, `upstream`, `port`, `audience` and `min_xmr`, and optionally `window_blocks` (60 to 100000, default 720, about a day), `bucket_size` (default 128), `per_minute` (default 60) and `rules`, a text shown to every visiting agent.

## Third-party

Nothing here is included in the repository. pip downloads PyNaCl together with its own dependencies.

| Name | Link | License |
| --- | --- | --- |
| Monero (`monerod`, `monero-wallet-rpc`; not included) | https://github.com/monero-project/monero | BSD-3-Clause |
| PyNaCl (contains libsodium, ISC) | https://github.com/pyca/pynacl | Apache-2.0 |
| Tor (optional, not included) | https://gitlab.torproject.org/tpo/core/tor | BSD-3-Clause |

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
