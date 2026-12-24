# How to draw a map

A map tells a person who is stuck in a long book three things about the page they are on: what kind
of ground this is, how far it goes, and whether to go on, go around or stop, **without giving away
the story**. `drawn/moby-dick.json` is the example of what is good enough. Read it whole, with
the text beside it, before you draw.

## Tools

`T` is the folder with the plain texts of Project Gutenberg, `N` is Node.js (`node`). Run them from
the folder of the repository.

    N tools/look.mjs T <slug> chapters        every chapter, its number "no", size, what is measured
    N tools/look.mjs T <slug> soft            stretches that measuring alone finds soft
    N tools/look.mjs T <slug> read 34 0 1500  1,500 words of chapter no 34, from its first word
    N tools/look.mjs T <slug> find "words"    where these words stand
    N tools/build.mjs T --check <slug>        checks the drawing; must end without WRONG

Measuring sees long sentences, little speech, few people, explaining instead of telling, and unusual
words. It does not see whether something is boring, too crowded or beautiful. Use it to know where
to look, then read and decide. It is fine when a stretch you draw is not measured soft, if you can
say why it is soft; it is also fine to leave out measured ones that read well.

## What to draw

- **Three to nine soft stretches**, the ones where people really give up or wade: those the book is
  known for, and those you find by reading. A map with twenty warnings warns of nothing. At least
  400 words each, most of them from three pages to sixty. They must not overlap.
- **Three to six hills**: places readers remember for years, or where the book begins to carry. Not
  inside a stretch; what is good inside a stretch is a **stone** to step on.
- If a book has a famous slow beginning, or an ending after the ending, that is a stretch.

Read the beginning and the end of every stretch in the text, samples from its middle, and every
stone and every chapter you name in a detour. What you say must be true of this text, not of what is
said about the book. Do not give numbers of readers, percentages or "most people stop here": nobody
has counted. "Many people wade here" is allowed where the book is known for it.

## The form: `drawn/<slug>.json`

    {"welcome": "for somebody who has not read it: what sort of walk, two or three sentences",
     "carries": "what carries you through this book, one or two sentences",
     "stretches": [{
        "id": "whale-lore",            lower-case, short, never changed later
        "ground": "marsh",             one of the seven below
        "name": "Whale lore",          at most 34 characters, a map name, no spoiler
        "advice": "around",            on = walk through; around = there is a way around; stop = one
                                       may close the book here with a good conscience
        "from": {"no": 34}, "to": {"no": 37},          whole chapters, or
        "from": {"no": 34, "words": "Beyond the DUODECIMO this system"},  exact words, first of the
        "to": {"no": 37, "words": "Heed it well ye Pantheists"},      stretch, last of the stretch
        "text": "what it is like there and why it is not your fault, two to four sentences",
        "miss": "what you miss by going around it, one sentence, honest",
        "detour": {"title": "Chapter 32, “Cetology”",
                   "text": "how to go around: which chapters to leave out, what to read of them,
                            what one needs to know afterwards, and where the path goes on"},
        "stones": [{"no": 36, "note": "worth a step, one line"}]    may be empty; also takes "words"
     }],
     "hills": [{"name": "The gold coin", "at": {"no": 38},
                "text": "Chapter 36. Two sentences at most."}]}

`words` must stand exactly once in that chapter; case, accents, apostrophes and hyphens do not
matter. In every text for readers, name chapters as the book does ("Book Two, Chapter 5"), never by
"no".

Grounds: **marsh** facts, lists, lectures; **thicket** too many names or people at once; **fog**
ideas and argument, the author thinks aloud; **valley** another story, away from the people you care
about; **heath** wide description, places and weather; **mud** slow going, little happens, society
talk; **scree** difficult or strange language that slips under the foot.

## Tone

Plain words, short sentences, warm and a little dry. The reader is an intelligent grown-up who is
tired. Never scold, never praise the "greatness" of a classic, never say "masterpiece". No plot: no
deaths, marriages, betrayals, identities, outcomes; not even "something terrible happens to". A name
of a person the reader met long before is fine. What one must know after a detour is said so that it
spoils nothing beyond the end of that detour. Do not copy sentences from other guides.
