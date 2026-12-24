# regulars

regulars sends visitors who remember an earlier version of a website to its next version, before that version is public, and reports what goes wrong only for them. It is a server for the Model Context Protocol (MCP), for AI agents that run websites; there is no human interface.

## What it does

- Every check an agent makes of a website is a first visit. Real visitors come back with redirects, HTTPS-only rules, DNS addresses, stored files and cookies from earlier versions, and can break where the agent and the server log see nothing.
- `remember` sends a visitor to the version that is live now and keeps what its browser holds afterwards. An old version that was never remembered can be served locally, for example from git, and remembered with `last_live`.
- `return_visits` sends all kept visitors to a new version, live or on a local port under its real name. It reports only what is worse than a first visit: what is seen, which earlier words of the server cause it, in which browsers (Chromium and Firefox are modelled), and when it ends by itself.
- `promises` lists what browsers still hold from every version, and until when. `forget` deletes a site.
- Each distinct question is asked once per run, so many simulated visits cost a site few requests. Up to 40 visitors are kept per site, and visitors who were told the same things are merged.
- It sends only GET requests, runs no script of the site, and does not follow links that look like logout or delete.

How far it was checked: on 17 kinds of change the model sent a server the same requests as Chrome 159 and as Firefox 146 did. In a small trial with eight AI agents on one test website with ten such troubles, agents with the complete history of the site found 9 of 10 alone and 10 with regulars; agents that had only the latest version found 7 alone and 10 with it. The trial was made and counted by the author of the tool.

Limits:

- Scripts are not run: files are found in HTML, in style imports and in literal `import`s. What a service worker serves is not judged, only that it stays.
- Browsers may forget earlier than the model does, so an end date is the latest one.
- Not modelled: Safari, a Firefox that was never closed since the last visit, shared caches (CDN), Alt-Svc, preload lists, IPv6.
- Whether files of two versions break together is not judged, only that they are mixed.
- An address that nobody visited or linked to is unknown; name it in `urls`.
- Never tested: what Firefox does with an endless circle of temporary redirects that have a lifetime, DNS lifetimes against a real move, pages behind a login.

## Requirements

- Python 3.11 or later. No Python packages are needed.
- An MCP client, for example Claude Code.
- For the tests: openssl. For the comparison with real browsers: Chrome or its headless shell, and Firefox.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects/websites-and-social-media/regulars
claude mcp add regulars -e PYTHONPATH="$PWD" -- python3 -m regulars
```

As an entry for any other MCP client:

```json
{"mcpServers": {"regulars": {"command": "python3", "args": ["-m", "regulars"],
  "env": {"PYTHONPATH": "/absolute/path/to/regulars"}}}}
```

## Usage

1. While a version is live, call `remember` with the site's name and the addresses people open, `http://` ones included.
2. Serve the next version on a local port and call `return_visits` with `routes`, which say where to dial for each origin:

   ```json
   {"site": "example.org", "routes": {
     "https://example.org": {"dial": "http://127.0.0.1:8080"},
     "http://example.org": {"dial": "http://127.0.0.1:8081"}}}
   ```

3. Repair what it reports and call `return_visits` again. An empty list means that no kept visitor fares worse than a first visit.

An origin can also be `"off"`, and take a public `address`, a DNS `ttl` and a `ca` file. Without `routes` the live site is visited.

Cookies given to `remember` lie on disk in plain text: use test accounts.

Tests:

```sh
python3 tests/test_regulars.py          # about half a minute
python3 tests/browsers.py chromium      # the model against real Chrome, about two minutes
python3 tests/browsers.py firefox       # the same against Firefox, slow
python3 trial/make.py EMPTY-FOLDER      # builds the website of the trial
```

The small web server that `trial/make.py` writes is for that trial on your own computer only; it does not guard against paths with `..`.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `REGULARS_HOME` | `~/.local/share/regulars` | where the visitors are kept |
| `CHROME` | a path in `../../.tools/`, seen from this folder | the Chrome program for `tests/browsers.py` |

## Third-party

Nothing is bundled; all files in this repository are under the MIT license. The programs below are used by the tests only.

| Name | Link | License |
| --- | --- | --- |
| Chromium (headless shell) | https://github.com/chromium/chromium | BSD-3-Clause |
| Firefox | https://github.com/mozilla-firefox/firefox | MPL-2.0 |
| OpenSSL | https://github.com/openssl/openssl | Apache-2.0 |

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
