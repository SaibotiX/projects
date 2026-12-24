"""The open roads, and the old diaries that go along them."""

import bisect
import json
from pathlib import Path

VOICES = Path(__file__).resolve().parent.parent / "voices"

# voice: who, what happened on day 0, what became of them, files in voices/
WHO = {
    "scott": ("Walter Scott", "novelist, 54, Scotland, 1826",
              "Charlotte, his wife of nearly thirty years, died while he was away in Edinburgh. He "
              "kept his diary, and kept working.", "The Journal of Sir Walter Scott", ["scott-loss"]),
    "groves": ("Anthony Groves", "missionary, 36, Baghdad, 1831",
               "His wife Mary died of the plague, in a city under flood and siege, and left him with "
               "small children. He writes to his God nearly every day.",
               "Journal of a Residence at Bagdad", ["groves"]),
    "shelley": ("Mary Shelley", "author of Frankenstein, 24, Italy, 1822",
                "Percy, her husband, drowned at sea. She could write nothing in her journal for "
                "three months.", "The Life and Letters of Mary Wollstonecraft Shelley",
                ["shelley", "shelley-later"]),
    "barbellion": ("W. N. P. Barbellion", "naturalist, 26, London, 1915",
                   "He opened a sealed letter from his doctor and read that he had multiple "
                   "sclerosis. That was before there was any treatment; he lived until 1919. He "
                   "spares himself nothing, so some of his days are dark.",
                   "The Journal of a Disappointed Man, and A Last Diary",
                   ["barbellion", "barbellion-last"]),
    "pepys": ("Samuel Pepys", "navy clerk, 28, London, 1662",
              "On the last day of 1661 he swore an oath against wine. He broke it, swore again, and "
              "wrote down each time. These are the days on which he mentions it.",
              "The Diary of Samuel Pepys", ["pepys"]),
    "shinn": ("Milicent Shinn", "California, 1890",
              "She lived with her newborn niece and wrote down what the baby did and when. Her days "
              "are the baby's age.", "The Biography of a Baby", ["shinn"]),
    "kemble": ("Fanny Kemble", "actress, 22, from London to New York, 1832",
               "She boarded a ship to a country where she knew nobody, and was sick, homesick, "
               "curious and rude about it in turn.", "Journal of a Residence in America", ["kemble"]),
    "dreyfus": ("Alfred Dreyfus", "army officer, 35, France and Devil's Island, 1894",
                "Convicted of a treason he had not committed, he waited for the truth to come out. "
                "These are his letters to Lucie, his wife. His day 0 is the verdict; it was struck down "
                "in 1899, and he was cleared for good in 1906.",
                "Lettres d'un Innocent", ["dreyfus"]),
    "scott-money": ("Walter Scott", "novelist, 54, Edinburgh, 1826",
                    "His publisher failed, and he owed more than he could ever hope to earn. He "
                    "decided to write it off, book by book, and nearly did.",
                    "The Journal of Sir Walter Scott", ["scott-money"]),
}

# road: title, "day 0 is ...", what a person says of it, voices, a word of care, ending or None
ROADS = {
    "loss": ("After someone died", "the day they died", "Someone died",
             ["scott", "groves", "shelley"], None, None),
    "diagnosis": ("After a diagnosis", "the day you were told", "I was told I am ill",
                  ["barbellion"], "Medicine has changed since these diaries. Ask your doctor what "
                  "is true today, not a diary of 1915 and not a stranger.", None),
    "drink": ("Since the last drink", "the day of the last drink", "I stopped drinking", ["pepys"],
              "If you drank a lot every day, stopping all at once can be dangerous. Shaking, "
              "sweating, seeing things: call a doctor now.", None),
    "baby": ("Since the baby came", "the day of the birth", "A baby came", ["shinn"],
             "Babies differ by weeks and months. A date in an old book is not a test.", None),
    "away": ("In a new country", "the day you left home", "I left my country", ["kemble"], None, None),
    "money": ("After the money was gone", "the day you found out", "I lost my money",
              ["scott-money"], None, None),
    "waiting": ("Waiting for an answer", "the day your case went in", "I am waiting for a decision",
                ["dreyfus"], None, "The answer came"),
}


class Diaries:
    def __init__(self):
        self._pages = {}
        for voice, (*_, files) in WHO.items():
            pages = [p for f in files
                     for p in json.loads((VOICES / f"{f}.json").read_text("utf-8"))["pages"]]
            days = {}
            for p in pages:  # two letters of one day are one page
                known = days.setdefault(p["day"], {**p, "text": ""})
                known["text"] = f'{known["text"]}\n{p["text"]}'.strip()
            self._pages[voice] = [days[d] for d in sorted(days)]

    def days(self, voice):
        return [p["day"] for p in self._pages[voice]]

    def near(self, voice, day):
        """The page of this day, or else the closest one: (page, day before it, day after it)."""
        pages, days = self._pages[voice], self.days(voice)
        at = bisect.bisect_left(days, day)
        if at == len(days) or at and day - days[at - 1] < days[at] - day:
            at -= 1
        before = next((d for d in reversed(days[:at]) if d < days[at]), None)
        after = next((d for d in days[at:] if d > days[at]), None)
        return pages[at], before, after
