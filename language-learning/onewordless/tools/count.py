"""Makes onewordless/counts.json, all that the house knows: how often two words stand in one definition.

python3 tools/count.py WEBSTER.txt     (Project Gutenberg, number 29765)
The definitions used as cards are left out, so the house has not read the answer either.
"""

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

root = Path(__file__).parent.parent
sys.path.insert(0, str(root))
from onewordless.cards import CARDS, LITTLE, big_words  # noqa: E402
from onewordless.house import stem  # noqa: E402

MORE = """envy jealousy pride shame regret remorse guilt mercy pity courage cowardice patience haste delay habit custom duty
honor revenge malice greed avarice thrift luxury poverty wealth comfort boredom loneliness solitude melancholy grief
sorrow joy mirth delight despair hope fear terror panic anxiety anger wrath rage fury contempt scorn disgust hatred
affection friendship loyalty treason betrayal deceit fraud flattery boast slander insult mockery sarcasm irony wit
nonsense folly wisdom prudence caution curiosity wonder surprise doubt suspicion trust faith belief opinion judgment
reason argument quarrel dispute compromise agreement bargain treaty permission obedience rebellion riot tyranny
freedom slavery justice crime punishment pardon innocence temptation virtue vice modesty vanity arrogance dignity
disgrace fame glory reputation luck chance fate fortune accident disaster danger risk safety refuge shelter silence
noise murmur whisper shout scream groan sigh laugh giggle grumble mumble stammer chatter lecture sermon speech debate
conversation greeting farewell welcome visit journey voyage pilgrimage exile escape pursuit chase hunt search
discovery invention imitation copy sketch portrait ornament splendor beauty ugliness charm elegance clumsiness
laziness idleness diligence effort fatigue rest sleep trance hint advice warning threat command request question
answer explanation excuse complaint confession lazy stubborn timid bold cruel gentle greedy generous honest sly clever
stupid clumsy graceful noisy silent gloomy cheerful proud humble polite rude hasty sudden rare common ancient modern
strange familiar difficult easy narrow steep shallow brittle flexible sticky slippery rough smooth transparent faint
vivid bitter ripe rotten empty scarce wander linger hesitate stumble limp crawl creep stroll march dance leap climb
plunge sink float drift tremble shiver shudder glance stare peep squint nibble devour swallow chew sip gulp steal
borrow lend squander hoard hide seek pretend imitate exaggerate forget remember forgive blame praise scold encourage
persuade tempt deceive promise refuse obey rebel surrender conquer defend attack besiege torment tease flatter
interrupt postpone abandon destroy mend polish soak scatter gather mingle separate twist squeeze scratch tickle caress
embrace memory imagination illusion delusion trick prank mischief rumor secret mystery nuisance obstacle burden reward
ransom souvenir relic ruin wreck fragment remnant scrap heap crowd mob throng audience assembly tribe village suburb
border boundary edge brink summit slope gap crack leak drip puddle stream flood glimmer glow blaze shade gloom perfume
stench flavor appetite nausea numbness itch ache cramp dizziness
""".split()

text = Path(sys.argv[1]).read_text("utf-8-sig").replace("\r", "")
entries = {}
for entry in re.finditer(r"\n\n([A-Z][A-Z;' -]*)\n(.*?)(?=\n\n[A-Z][A-Z;' -]+\n|\Z)", text, re.S):
    for h in entry[1].lower().split("; "):
        entries[h] = entries.get(h, "") + " " + entry[2].lower()
for word, card in CARDS.items():
    foreign = [w for w in big_words(card) if not re.search(rf"\b{re.escape(w)}\b", entries.get(word, ""))]
    if foreign:
        print(f"{word}: not in its entry in Webster: {', '.join(foreign)}")
candidates = sorted(set(CARDS) | set(MORE))
wanted = {stem(w) for t in CARDS.values() for w in big_words(t)}
used = [" ".join(big_words(t)[:4]) for t in CARDS.values()]
together, alone, heads = Counter(), Counter(), Counter()
total = 0
for entry in re.finditer(r"\n\n([A-Z][A-Z;' -]*)\n(.*?)(?=\n\n[A-Z][A-Z;' -]+\n|\Z)", text, re.S):
    head = {h.strip().lower() for h in entry[1].split(";")}
    for part in re.split(r"\n\n", entry[2]):
        words = {w for w in re.findall(r"[a-z-]+", part.lower()) if w not in LITTLE}
        flat = " ".join(big_words(part))
        if any(u in flat for u in used):
            continue
        stems = {stem(w) for w in words}
        total += 1
        found = stems & wanted
        alone.update(found)
        for c in candidates:
            weight = 3 if c in head else 1 if c in words else 0
            if weight:
                heads[c] += weight
                for s in found:
                    if s != stem(c):
                        together[c, s] += weight
table = {}
for (c, s), n in together.items():
    lift = math.log(n * total / (heads[c] * alone[s]))
    value = round(lift * n / (n + 1), 2)
    if value > 0.3:
        table.setdefault(s, {})[c] = value
(root / "onewordless/counts.json").write_text(json.dumps(table, sort_keys=True, separators=(",", ":")))
print(len(candidates), "words,", sum(map(len, table.values())), "pairs from", total, "paragraphs")
