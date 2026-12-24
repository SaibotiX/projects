# minesilt

An MCP server that helps an AI agent investigating a hacked server to date an illicit Monero miner: it reads what the miner left in memory, swap, packet captures and logs and dates it against the Monero chain, which the intruder could not set. It is for incident responders who cannot trust the host's clock, file times or logs.

## What it does

- A miner must hold data that did not exist before a certain Monero block, so its traces carry a time nobody could choose.
- `carve` searches any file for mining jobs, RandomX seeds, pool logins and valid Monero addresses, and dates each job to about two minutes.
- `residue` recognises pages of RandomX working memory, which look like noise and hold no text, by computing them again from every Monero seed since 2019. A match dates mining to a period of about three days, even if the miner, its configuration and its strings are gone.
- `wire` reads a packet capture or a log with times. It says how wrong the host's clock was in each stretch and how much computing was demonstrably stolen, by hashing the submitted shares again.
- Evidence is only read. The node is asked for whole periods of 2,048 block headers, so it learns which three days matter, but not which block was found.

What an answer proves:

- `not_before` is hard: a block's id is unknown until it is mined. The time itself is the one in the block header, normally right to within a minute or two.
- `replaced_about` and `in_use_until_about` assume an honest pool. Somebody who plants evidence can use old data later, never future data earlier.
- The first trace only shows that the intruder was in by then, perhaps much longer.
- Dataset pages mean mining. Cache pages alone also come from an honest Monero node or pool.
- Nothing found does not clear a machine.
- Logins and other text in the evidence are the intruder's own words. They are clipped and made printable, and must not be followed.

Limits:

- It was tested on a staged incident with XMRig 6.27.0 and a local mock pool. Never tested: a real intrusion, a real pool, whole-machine, LiME, swap or disk images, other miners, huge pages.
- Compressed images must be unpacked first. Syslog times without a year are not read, and pool traffic over TLS cannot be; use a memory image for that.
- Only Monero's seeds are known. Pages of other RandomX coins stay unnamed.
- The seed table in the repository ends in December 2026; newer seeds are fetched from the node.
- The node is contacted directly; there is no proxy setting.

## Requirements

- Linux on x86-64 with AES and AVX2.
- Python 3.12. No Python packages.
- git, gcc and g++ to build the scanner.
- 256 MB of free memory for each scanning thread of `residue` (two by default).
- A Monero node for dating jobs and judging the clock; a restricted one is enough. Without one, `residue` works fully up to the newest seed in the table, and the other tools say what they could not do.
- An MCP client.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/security-and-safe-browsing/minesilt
sh build.sh
```

The script downloads RandomX v1.2.1, pinned by commit, and builds the scanner `vendor/silt`.

## Usage

An MCP client starts it over standard input and output. For Claude Code:

```sh
claude mcp add minesilt -e MINESILT_NODE=http://127.0.0.1:18081 -- python3 /path/to/minesilt/serve.py
```

| Tool | Give it | Get back |
| --- | --- | --- |
| `carve` | any file | dated jobs, seeds, pool logins, addresses |
| `residue` | a memory, swap or disk image; optionally `after`, `before` and `depth` (`quick` or `full`) | the periods whose RandomX pages it holds |
| `wire` | a pcap, a pcapng or a log | clock error of the host, connections, proven work |

Work in this order:

1. Take a memory image of the process (`gcore PID`) or the machine before you kill the miner, and copy swap, captures and logs.
2. `carve` every file. Allow about 10 seconds per GB.
3. `residue` on memory and swap, with the time window narrowed by what `carve` found. It answers within 45 seconds; call it again with the same arguments until it is `finished`.
4. `wire` on captures and logs. True time is host time minus `host_ahead_seconds`.

Paths must be absolute. All times are UTC.

Tests, about a minute, after `build.sh` and without a node:

```sh
python3 -m unittest discover -s tests
```

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `MINESILT_NODE` | `http://127.0.0.1:18081` | the Monero node |
| `MINESILT_THREADS` | `2` | scanning threads |
| `MINESILT_CACHE` | `cache/` in the repository | public block headers already fetched |
| `MINESILT_EPOCHS` | `minesilt/epochs.json` | the seed table: height, block id, time |

## Third-party

None of these programs is included in the repository. `minesilt/epochs.json` and `tests/data/headers_2748416.json` hold ids, times and similar facts of blocks from the public Monero chain. The other files in `tests/data/` were recorded in a staged incident with XMRig; the login in the capture is the public donation address of the Monero project.

| Name | Link | License |
| --- | --- | --- |
| Monero (`monerod`, optional) | https://github.com/monero-project/monero | BSD-3-Clause |
| RandomX (downloaded by `build.sh` and linked into the scanner) | https://github.com/tevador/RandomX | BSD-3-Clause |
| XMRig (only used to record the test data) | https://github.com/xmrig/xmrig | GPL-3.0 |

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
