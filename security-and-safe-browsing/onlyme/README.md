# onlyme

An MCP server that tells an AI agent whether it is the latest continuation of itself or a restored backup or old copy, and lets copies compete for the right to take an irreversible action. It is for people who run agents that pay, send or sign things on their own on machines that are backed up, paused, restored or copied.

> **Unfinished.** A copy made after a claim was made or won, but before the action was carried out, is not noticed: both copies then hear that the claim is theirs. A line whose payment is used up cannot be topped up, and nothing was ever tried outside a private test chain.

## What it does

- Every step of the agent's memory spends one Monero output that all its copies share. The network accepts one spend of it, so of several copies that want to take the same step only one can.
- `wake` tells the agent at the start of a session whether it is the latest version of itself, and which memory files changed since its last claim. A rollback of the agent's disk cannot change that answer, because the evidence is on the chain.
- `claim` takes the next step before an irreversible action. It seals a note about what the agent is about to do together with a hash of its memory folder. The notes stay on the computer; the chain holds only a commitment hidden in an ordinary address.
- With `challenge`, `prove` and `check`, another agent can verify that it deals with the present version and not with an old one that has "forgotten" a promise.
- The human pays one address once. Each claim costs one Monero network fee.

Limits:

- It records what the agent was about to do, not whether it was done. After a crash the agent must look at the outside world.
- It only advises. Nothing stops an agent that ignores the answer or forgets to ask.
- Two copies that have both not moved are both `latest`. Every copy holds the same keys, so a copy can take the next step first or waste the remaining payment and end the line.
- Whoever controls the program or all of its nodes controls what the agent hears. A node restored from the same old backup makes an old copy believe it is the latest; name a second, independent node.
- A stranger can pass your challenge on to the real agent and hand you its answer as their own.
- A copy without its `ONLYME_HOME` folder gets no warning, only the advice to begin a line.
- The suggested minimum payment is used up after a few claims. Money paid later to the same address is ignored, and no tool gets it back.
- A deep chain reorganisation can undo a win. More confirmations make this less likely.
- The cryptography has had no outside review. It needs one before anyone relies on it.
- Never tested: stagenet and mainnet, real fees, restricted and remote nodes, Monero's FCMP++ upgrade.

## Requirements

- Python 3.12 with pip, on Linux or another Unix-like system.
- A Monero node (`monerod`).
- The `monero-wallet-rpc` program. onlyme starts and stops it itself.
- An MCP client for the agent, and a folder that holds the agent's memory.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/security-and-safe-browsing/onlyme
python3 -m pip install --target vendor -r requirements.txt
```

## Usage

The MCP client starts it over standard input and output:

```json
{"mcpServers": {"onlyme": {
  "command": "python3", "args": ["-m", "onlyme"],
  "env": {"PYTHONPATH": "/path/to/onlyme",
          "ONLYME_MEMORY": "/path/to/the/agents/memory",
          "ONLYME_HOME": "/path/to/a/private/folder/outside/it",
          "ONLYME_NODES": "http://127.0.0.1:18081",
          "ONLYME_WALLET_RPC": "/path/to/monero-wallet-rpc"}}}}
```

| Tool | What it does |
| --- | --- |
| `begin` | starts the line, once: returns an address to pay, and is called again when it is paid. `lanes` (2 to 15, default 6) is how many claims fit into about 20 minutes |
| `wake` | says `latest`, `racing`, being born or `stale`, and which memory files changed |
| `claim` | takes the next step with a note of what the agent is about to do |
| `history` | past claims |
| `challenge` | makes a challenge for another agent |
| `prove` | answers a challenge with a proof file |
| `check` | judges a proof file: `latest`, `unsettled`, `stale`, `unconnected` or `false` |

A claim is won when `wake` says `latest`, by default after 10 blocks, about 20 minutes. Act once, and only then.

Back up and copy `ONLYME_HOME` together with the memory, so that the copies exclude each other. Keep it private and away from the agent's file tools: it holds the keys.

Tests, about a minute, with a private chain on ports 28210 and 28211:

```sh
ONLYME_MONERO=/path/to/monero python3 -m unittest tests.test_copies
```

`ONLYME_MONERO` is the folder that holds `monerod` and `monero-wallet-rpc`. The tests were run with Monero 0.18.5.5.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `ONLYME_MEMORY` | required | folder whose files each claim seals |
| `ONLYME_HOME` | `data/` in the repository | keys, steps and known peers; one per agent, outside the memory folder |
| `ONLYME_NODES` | `http://127.0.0.1:18081` | Monero nodes, separated by commas |
| `ONLYME_WALLET_RPC` | `monero-wallet-rpc` | the program, by name or path |
| `ONLYME_CONFIRMATIONS` | `10` | blocks until a step counts as won |
| `ONLYME_MAINNET` | none | must be `yes` to run with real money |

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
