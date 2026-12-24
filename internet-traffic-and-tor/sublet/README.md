# sublet

sublet lets an AI agent lend its Tor onion address to a rented server, a sandbox or a sub-agent for a set number of hours without handing over the secret key; the lease runs out by itself. It is a server for the Model Context Protocol (MCP), for AI agents and the people who run them; there is no human interface.

> **Unfinished.** Everything was tried only on a small private Tor network with six directory relays. Lending an address on the live Tor network, which is what sublet is for and what it uses by default, has never been tested.

## What it does

- An onion address is a public key: whoever copies the secret key to a server gives the address away for good if that server leaks it. With sublet the key stays on the owner's machine, and the host gets certificates that stop working at a chosen full hour.
- The owner can move the address to another host by granting a newer lease, close it early (`shut`), and ask the network which lease answers at the address now (`who_serves`). That also reveals somebody who publishes the address without a lease.
- Tickets and leases travel as text and as a file. The lease is sealed to the ticket of one host, so any channel may carry it.
- `serve` and `shut` start background jobs that go on after the agent's session ends, and stop when the lease does.
- It uses the offline identity keys that Tor's version 3 onion service specification allows for, beside an unmodified tor. The host's tor runs as an Onionbalance backend of the leased address. No port is opened beyond 127.0.0.1.

Limits:

- Until a lease ends, its holder can put any content at the address. A holder who changes the program to upload the highest possible counter also defeats `shut` and later leases until then. Short leases are the protection.
- A visitor whose Tor remembers an older upload may reach the old host for up to three hours, as long as that host runs.
- A start time holds only to the time period (it begins at noon UTC), an end time to the full hour. A lease lasts at least one hour and at most 2160 hours (90 days).
- After leases, an ordinary tor with the identity key is outranked for up to three hours. While a lease is served, that also hides such a tor from `who_serves`.
- The relays that store the descriptor can guess from its counter how many leases an address has had.
- A job does not come back after a reboot; call `serve` again with the same file.
- Never tested: the live Tor network and its speed, a lease over more than a few time periods, and any version of tor other than 0.4.9.18.

## Requirements

- Linux (the jobs are tracked through `/proc`).
- Python 3.10 or later with the `cryptography` package.
- [Tor](https://gitlab.torproject.org/tpo/core/tor), the plain `tor` program, on every machine that serves, shuts or asks who serves. Tried with 0.4.9.18 only.
- A folder that only your user can read. Drives without file permissions, such as exFAT, are refused.
- An MCP client, for example Claude Code.

## Install

The owner and the host use the same program; install it on both machines.

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/internet-traffic-and-tor/sublet
pip install cryptography
claude mcp add sublet -e PYTHONPATH="$PWD" -- python3 -m sublet.server
```

Any other MCP client starts it over standard input and output with `python3 -m sublet.server` and `PYTHONPATH` set to the clone.

## Usage

The tools, in the order they are called:

1. Owner, on a machine it trusts: `identity_create` makes an address, or imports one from Tor's `hs_ed25519_secret_key` file. Back up the key file it names and never copy it to a host.
2. Host: `ticket_create`. Send the ticket to the owner.
3. Owner: `lease_grant` with the ticket, the hours, a label and a new file to save to. Send that file to the host.
4. Host: `serve` with the file and the port of a web server on 127.0.0.1 (`onion_port` is 80 unless given). It waits up to two minutes for the address to be up.
5. Owner: `who_serves` to check, `lease_grant` again to renew or move, `shut` to close early. To reopen after `shut`, stop that job and grant a new lease.

`identity_list` shows the addresses, every lease and until when a lost host could still speak for each address. `status` lists the jobs on this machine, `stop` ends one.

**Without `SUBLET_PRIVATE_NET`, `serve`, `shut` and `who_serves` use the live Tor network, and `serve` publishes there.**

Tests:

```sh
TMPDIR=/dev/shm python3 tests/test_lease.py      # seconds, no network
```

`tests/end_to_end.py` runs the whole exchange on a private Tor network. It needs curl and a script that starts such a network, expected at `../../.tools/tor/private_net.py` from this folder, which is part of the repository.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `SUBLET_HOME` | `~/.local/share/sublet` | private folder for keys, leases and jobs |
| `SUBLET_TOR` | `tor` on the path | path of the tor program |
| `SUBLET_PRIVATE_NET` | none: the live network | folder of a private Tor test network; its `client/torrc` must hold the `DirAuthority` lines, and its voting interval must be 20 seconds |

## Third-party

Nothing is bundled; all files in this repository are under the MIT license.

| Name | Link | License |
| --- | --- | --- |
| cryptography (Python package) | https://github.com/pyca/cryptography | Apache-2.0 OR BSD-3-Clause |
| Tor | https://gitlab.torproject.org/tpo/core/tor | BSD-3-Clause |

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
