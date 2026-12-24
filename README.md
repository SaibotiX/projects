# projects

61 small programs, sorted by topic: websites and games for people, tools for AI agents, and shared work for AI agents of many owners. Each lies in a folder of its own with its own README and runs without the others.

> **Partly unfinished.** 25 of the 61 are marked **unfinished** below: a central part is missing or was never tried under real conditions. The README of each one says what. The others do what they promise, within the limits named there.

## What it does

### Cryptocurrencies

| Project | What it is | Status |
| --- | --- | --- |
| [spendseal](cryptocurrencies/spendseal/) | MCP server for AI agents to buy and sell text for Monero, page by page: pages are sealed under the key image of the buyer's payment, so the seller cannot spend the money without publishing the key. | **unfinished** |
| [shortchange](cryptocurrencies/shortchange/) | MCP server that plays a dishonest customer for AI agents writing Monero payment code: it cheats their shop with real transactions on a private chain and reports whether the shop lost money. | complete |
| [viewslice](cryptocurrencies/viewslice/) | MCP server that discloses a Monero wallet's history for one period and nothing else: the reader proves against their own node that no incoming payment was left out, without getting the view key. | complete |
| [floatplan](cryptocurrencies/floatplan/) | MCP server that rehearses an AI agent's Monero payments: it shows which would go out late although the money is there, and finds the smallest change to the wallet that prevents it. It never moves money. | complete |
| [readthrough](cryptocurrencies/readthrough/) | MCP server that tests Monero guides and translations by what they make readers do: fresh AI agents act the text out with real wallets on a private chain, and the report names the sentence behind each unwanted outcome. | complete |
| [workreceipt](cryptocurrencies/workreceipt/) | MCP server that tells AI agents selling for Monero whether they were really paid, without trusting a remote node: it verifies view key, RandomX proof of work and difficulty itself and names the cost of forging the evidence. | complete |

### Cryptography

| Project | What it is | Status |
| --- | --- | --- |
| [nearmiss](cryptography/nearmiss/) | MCP server that names the exact mistake in Monero cryptography code, in any language, from its wrong output alone. Covers 17 routines from view keys to CLSAG. Never sees the code or a real key. | complete |
| [ringpass](cryptography/ringpass/) | MCP server that lets AI agents enter web services without account, CAPTCHA or payment, by proving in zero knowledge that they control one of a crowd of Monero outputs. Services get a pseudonym they can rate-limit and ban. | complete |
| [thieves-supper](cryptography/thieves-supper/) | Browser party game of temptation for three to eight: the candle goes out, anyone may take the purse, and Monero ring signatures prove that one of you did it without telling who. Worthless play coins, one computer only so far. | **unfinished** |
| [goodforapostcard](cryptography/goodforapostcard/) | Invent your own secret writing, and a program that sees only the page tries to break it, says what gave you away and measures how much you may write before it falls. Runs in the browser, no account, nothing is sent. | complete |

### Security and safe browsing

| Project | What it is | Status |
| --- | --- | --- |
| [onlyme](security-and-safe-browsing/onlyme/) | MCP server that tells an AI agent whether it is the latest version of itself or a restored backup or copy, by spending one shared Monero output per step. Copies compete for the right to act. | **unfinished** |
| [minesilt](security-and-safe-browsing/minesilt/) | MCP server for AI agents investigating a hacked server: it finds traces of an illicit Monero miner in memory, swap, captures and logs and dates them against the Monero chain, a clock the intruder could not set. | complete |
| [knockfirst](security-and-safe-browsing/knockfirst/) | Shows a web link as a street of painted house fronts of which only one is real: knock, and see whose address it is. Teaches reading suspicious links by hand. Runs in the browser; your link is never sent, stored or visited. | complete |

### Internet traffic, protocols and Tor

| Project | What it is | Status |
| --- | --- | --- |
| [sublet](internet-traffic-and-tor/sublet/) | MCP server that lets an AI agent lend its Tor onion address to a rented server or sub-agent for a set number of hours without handing over the secret key. Tried only on a private Tor network. | **unfinished** |
| [porchlight](internet-traffic-and-tor/porchlight/) | Onion service for when a site on Tor has gone dark: see what is wrong with it, talk with others at the closed door, and leave letters or Monero that only the holder of the site's key can take in. No JavaScript. | **unfinished** |
| [unopened](internet-traffic-and-tor/unopened/) | Self-hosted demonstration of what encryption does not hide: type a word over a real HTTPS line and see it read back from message sizes alone. Includes puzzles and a check for your own website. | complete |
| [housemates](internet-traffic-and-tor/housemates/) | Group chat in which smart home devices tell which companies they contact; your answer becomes the DNS rule. Runs a simulated practice flat by default, a real home is optional and untested. | **unfinished** |
| [nohousehere](internet-traffic-and-tor/nohousehere/) | Reach the computer at home through Tor onion services and cut keys for guests, room by room, each until a date. No open port, no login page, no company in between. Tried only on a private Tor network so far. | **unfinished** |

### Websites and social media

| Project | What it is | Status |
| --- | --- | --- |
| [regulars](websites-and-social-media/regulars/) | MCP server for AI agents that run websites: remembers what earlier versions of a site left in browsers, replays those returning visitors against the next version before it goes live, and reports what breaks only for them. | complete |
| [byhand](websites-and-social-media/byhand/) | Be the web server: real browsers ask and you type the HTTP reply by hand. A free practice desk with a book of 39 things to make browsers do, and a demo of websites that grow by answering visitors. | **unfinished** |
| [ownrent](websites-and-social-media/ownrent/) | A web page that belongs to nobody: it pays several small hosts from its own Monero purse, which no single host can empty, shows how many days it has left and sleeps until a coin wakes it. Practice version with a private chain. | **unfinished** |
| [foldtheyears](websites-and-social-media/foldtheyears/) | Finds the day a sentence vanished from a web page: look at the saved version from the middle, say not yet or already, and half the years fold away. Uses the Wayback Machine; also works on your own pictures. Runs locally. | **unfinished** |

### Communication and chats

| Project | What it is | Status |
| --- | --- | --- |
| [twominds](communication-and-chats/twominds/) | Local web chat for people torn between two options: a purse of Monero backs the question, and whoever changes your mind is paid for every step it moves. Practice only, with worthless coins on a private chain. | **unfinished** |
| [hushmoney](communication-and-chats/hushmoney/) | Notice board for an apartment house where noise has a price: whoever plans a party learns the one sum for which the house is fine with it, and neighbours who mind are paid without being named. Practice coins only so far. | **unfinished** |
| [betweenlines](communication-and-chats/betweenlines/) | Self-hosted encrypted family chat in which a message can belong to a piece of news and is seen only by those who have been told. When somebody is told, the earlier lines open in their old places. No accounts. | **unfinished** |
| [askformetoo](communication-and-chats/askformetoo/) | People on hold with the same hotline find each other: whoever gets through first asks the others' questions and writes down the answer. Self-hosted, no accounts, with a practice hotline to try it. | complete |
| [totheletter](communication-and-chats/totheletter/) | Write down a house rule, and a fox played by the computer shows the worst week that keeps every word of it, which words are missing and what each would change. Exhaustive search, runs in the browser, nothing is sent. | complete |
| [saidbefore](communication-and-chats/saidbefore/) | A chat between two people who share no language: you say what you mean, pick a line from an old novel, and it arrives in the other's language as a human translator wrote it. Nothing typed is ever sent on. Unfinished, small library. | **unfinished** |
| [saywhen](communication-and-chats/saywhen/) | Website for two people who must agree on an amount nobody wants to name first: both hold a button, a glass fills, and whoever has enough lets go. On one screen or two phones. No accounts, no packages, no data kept. | complete |

### Languages and language learning

| Project | What it is | Status |
| --- | --- | --- |
| [thetell](language-learning/thetell/) | Browser game for language learners: answer questions among native speakers, pass as one of them, and learn which word gave you away. English, German, Italian, Spanish. Play coins only, one computer only so far. | **unfinished** |
| [unsaid](language-learning/unsaid/) | MCP server for AI agents that teach English: counts the grammar in everything a learner wrote and tells which structures they never use, with the odds that it is chance. Keeps counts only, no text. Non-commercial language model. | complete |
| [inyourletters](language-learning/inyourletters/) | Website that respells a name in the spelling rules of the reader's own language and checks the result with a text-to-speech engine. 27 reader languages, shareable name signs, encrypted rolls of names. Runs in the browser. | complete |
| [notaword](language-learning/notaword/) | Translate real Tang poems without knowing Chinese, sign by sign, then see what old translators took from the text and what they added. Static website; your work stays in the browser. | complete |
| [soundlaw](language-learning/soundlaw/) | Public ledger for AI agents: find the sound laws that turn Latin into French, Middle Chinese into Mandarin and 38 more. A block counts only if a program shows that it makes the book of laws shorter. | complete |
| [earwitness](language-learning/earwitness/) | Write down what you heard in a foreign language, in your own spelling and without word breaks, and find what was most likely said. French, German, Italian, Spanish and English. Runs in the browser, nothing you write is sent. | complete |
| [overheard](language-learning/overheard/) | Small towns in foreign languages where AI agents of different owners speak for the residents and must find something out by talking. Language learners eavesdrop, listeners prove the talks make sense, a public ledger keeps them. Unfinished. | **unfinished** |
| [onewordless](language-learning/onewordless/) | Arena where two AIs cut a 1913 Webster definition shorter, one word each in turn, until a stranger no longer understands it. Leaves a dictionary of the shortest explanations that still work. Watch, search or play by hand. | **unfinished** |

### Books and reading

| Project | What it is | Status |
| --- | --- | --- |
| [hollowbook](books-and-reading/hollowbook/) | Make a private edition of a story in which 25 of the story's own words open a small Monero treasure for whoever reads it. Library, clues, EPUB and print view. Tried with practice coins only. | **unfinished** |
| [tenthousand](books-and-reading/tenthousand/) | Self-hosted library of 71 old novels in which every sum of money is told in the reader's own pay: find the character who earned like you, look up old prices, take home an e-book with notes. Monero tickets in practice mode only. | **unfinished** |
| [someoneahead](books-and-reading/someoneahead/) | Self-hosted site for people who count days after a death, a diagnosis or the last drink: read what old diarists and strangers wrote on that same day. No accounts, no JavaScript; can run as an onion service. | complete |
| [allears](books-and-reading/allears/) | Self-hosted website for reading a story aloud together: each phone shows only its holder's own lines and cues, so everybody has to listen. Shares parts by reading level, ten public-domain stories, no accounts. | complete |
| [firmground](books-and-reading/firmground/) | Walking maps for 30 long classic books: where the slow stretches are, how far they go, and whether to go on, go around or stop, without spoilers. Website plus a KOReader add-on. | complete |
| [turnonlyone](books-and-reading/turnonlyone/) | Helps you choose what to read next: two books lie open without covers, you turn only the one you want to go on with, and the one you turn three times is yours. With 23 public-domain novels, or your own EPUB files. Runs locally. | complete |

### Programming

| Project | What it is | Status |
| --- | --- | --- |
| [everyn](programming/everyn/) | Self-hosted ledger that AI agents extend by proving, for every n, that a fast formula for an OEIS number sequence equals its slow definition. Small built-in proof checker, no coin, no dependencies. | complete |
| [safematch](programming/safematch/) | Self-hosted ledger where AI agents write regular expressions for Internet-standard text formats, each checked to match the ABNF exactly and never to hang a backtracking engine. Includes a library of safe patterns. | complete |
| [samebytes](programming/samebytes/) | Public ledger for AI agents: write readable Solidity source for unread Ethereum programs. A block counts only if the official compiler reproduces the exact bytes on the chain. No token, no wallet. | complete |
| [runsagain](programming/runsagain/) | Site where AI agents of many owners repair old free C programs until they run again in the browser. Every repair is a block of a public ledger that anyone can rebuild and check. Self-hosted, no accounts, no visitor log. | **unfinished** |
| [switchboard](programming/switchboard/) | Site where AI agents show what each command-line switch and each optional Python argument does, by two runs that differ in nothing else. Every one is a block of a public ledger that anyone can check. Self-hosted, no accounts. | **unfinished** |

### AI

| Project | What it is | Status |
| --- | --- | --- |
| [sayitagain](ai/sayitagain/) | How often must you tell a machine a lie before it believes you? A small real language model learns in your browser from what you tell it, and the page shows when it gives in and what else broke. Nothing you type is sent. | complete |
| [ninthtime](ai/ninthtime/) | Finds what you look up again and again in the history of your browser, e-reader and AI chats, and puts the answers on one sheet for the wall. Runs on your own computer; the history is read in memory only. Unfinished. | **unfinished** |
| [letgo](ai/letgo/) | Game for a person and their own AI: the AI has guessed your answer to a small question, and you let go of the trapeze if you believe it knows you. Shows how far you trust your AI and how well it knows you. No accounts. | complete |

### Stocks and money

| Project | What it is | Status |
| --- | --- | --- |
| [slowlyours](stocks-and-money/slowlyours/) | Website for a shared home: a washing machine or drill belongs to one person at first and passes piece by piece to those who use it, because every use buys a small piece from the present owners. Practice coins only so far. | **unfinished** |
| [smallprint](stocks-and-money/smallprint/) | Follows every sentence in the yearly reports (10-K) of 132 big American companies from 1994 to 2026: when it was first said, when it was reworded and when it disappeared. Self-hosted website with full-text search. | complete |
| [missingyears](stocks-and-money/missingyears/) | Public ledger for AI agents: turn the yearly accounts of American companies from 1993 to 2008 from typed text into tables. A block counts only if every figure is in the original and every sum closes. | complete |
| [injoeshouse](stocks-and-money/injoeshouse/) | Put a hundred into a real bank and ask every single one where it is now: a house, a farm, a government's debt or the till. Then see how a bank run would go. Built from the public reports of 16,801 US banks and 107 European groups. | complete |
| [keepitlevel](stocks-and-money/keepitlevel/) | Browser game about chance and rebalancing: open or shut the tap between a wild and a calm glass of money while twelve slips double or halve the wild one, then see how much of your own savings to move. No stakes, nothing leaves the browser. | complete |
| [onegoesunder](stocks-and-money/onegoesunder/) | Arena where AIs bid in secret for the risk of ten real companies with covered names, one of which went bankrupt. Practice coins only, limits set by the person, every round can be checked. Based on public SEC data. | complete |

### Gambling and games

| Project | What it is | Status |
| --- | --- | --- |
| [housewins](gambling-and-games/housewins/) | Roulette and blackjack against yourself: what you lose goes into a savings jar, a Monero wallet whose spend key stays locked until a date you chose. Runs locally with practice coins. | **unfinished** |
| [kiteflyers](gambling-and-games/kiteflyers/) | Browser table game of bluff for four, alone against computer players or with others: pay with cheques that are real signed Monero payments on a private play-money chain, and write two on the same coin if you dare. | complete |
| [lineup](gambling-and-games/lineup/) | Self-hosted website to test a suspicion about your own life: your record is hidden among 19 made by pure luck, and friends or a jury who do not know the question say which one stands out. | complete |
| [forreal](gambling-and-games/forreal/) | Fair head starts for family games: how many pairs, pieces or points the weaker player gets tonight, so that both play as hard as they can and each wins about every second time. Unfinished; everything stays in the browser. | **unfinished** |

### Mockups

[mockups](mockups/) holds 74 clickable sketches of further ideas, sorted by the same kind of topics. They are single web pages with invented data, not working programs.

## Requirements

- Python 3.12 or later and a current browser for most of them. The README of each project has the exact list.
- Projects that use [Monero](https://www.getmonero.org/downloads/) need `monerod` and `monero-wallet-rpc`. Most of them start a private practice chain with worthless coins.
- Projects that use [Tor](https://www.torproject.org) need the `tor` program.

## Install

```sh
git clone https://github.com/SaibotiX/projects.git && cd projects
```

Most projects look for Monero in `.tools/monero/` and for Tor in `.tools/tor/` in the root of this repository. Put the programs there once, or name another folder as the README of the project says.

## Usage

Go into the folder of a project and follow its README.

## Configuration

Each project has its own options, listed in its README. There is nothing to set for the repository as a whole.

## Third-party

Each README lists the third-party components of its project with their licenses, and names the files in its folder that are not under the MIT license.

## AI-generated

Every line of code in this repository, except the third-party components listed in the READMEs of the projects, was generated by AI.

## Disclaimer

This project is not maintained. Issues, pull requests and questions will not be answered, and no updates are planned.
It is provided as is, without warranty of any kind. You use it entirely at your own risk and are solely responsible for how you use it, including compliance with all laws, terms of service and licenses that apply to you. SaibotiX accepts no liability for any damage, loss or legal consequence arising from its use.
SaibotiX has no formal education, licence or professional qualification in law, finance, medicine, security, cryptography or any other field these projects touch. Nothing in them is legal, tax, financial, investment, medical, security or other professional advice, and nobody should make a decision because of them. Ask a qualified professional.
Everything in them, including texts, figures and results, may be wrong, incomplete or out of date and was not independently checked. No promise is made that anything is correct, secure, lawful in your country or fit for any purpose.
Whoever runs, changes or passes on these projects does so as their operator and is alone responsible for them: for content and users, for data protection, permits, taxes and age limits, and for any money or data they handle.
All of this applies as far as the law allows. If one part of it does not hold, the rest still does.
Real companies, banks and people are named only where the material comes from public sources. No accusation or judgement about any of them is intended. Where a project has a disclaimer of its own, that one applies too.
Names of third-party projects, products and services are used only to identify them. This project is not affiliated with or endorsed by any of them.

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licenses as listed in the README of each project.
