"""Searches memory pages for RandomX data in the background and explains what a match means."""

import json
import subprocess
import threading

from . import silt

CACHE_PAGES = 65536
DATASET_PAGES = 532480
MINING = (
    "Dataset pages exist only to mine: about 2 GB computed from this seed. A machine that held them "
    "was mining, or was about to."
)
CHECKING = (
    "Only cache pages: made by slow (light mode) miners, but also by honest Monero nodes and pools "
    "that check blocks. Rule those out before calling it an intrusion."
)


class Search:
    def __init__(self, path, chain, heights, depth, threads):
        self.chain, self.total = chain, len(heights)
        self.index, self.tried, self.hits, self.error = None, 0, [], None
        self.finished = threading.Event()
        self.process = subprocess.Popen(
            silt.command("residue", path, threads, depth),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        lines = "\n".join(silt.seed_lines(chain, heights))
        threading.Thread(target=self.follow, args=(lines,), daemon=True).start()

    def follow(self, lines):
        try:
            self.process.stdin.write(lines)
            self.process.stdin.close()
        except BrokenPipeError:
            pass  # silt has ended early; its exit code and message are read below
        ended = False
        for line in self.process.stdout:
            event = json.loads(line)
            if event["event"] == "indexed":
                self.index = event
            elif event["event"] == "tried":
                self.tried += 1
                if event["cache"] or event["dataset"]:
                    self.hits.append(event)
            else:
                ended = True
        message = self.process.stderr.read().strip()
        if self.process.wait() or not ended:
            self.error = message or f"silt ended with {self.process.returncode}"
        self.finished.set()

    def report(self):
        running = not self.finished.is_set()
        found = [self.explain(h) for h in sorted(self.hits, key=lambda h: h["height"])]
        out = {
            "state": "running: call again with the same arguments" if running else "finished",
            "periods_tried": self.tried,
            "periods_to_try": self.total,
            "found": found,
        }
        if self.index:
            out["pages"] = self.index["pages"]
            out["random_looking_pages"] = self.index["random_pages"]
            out["format"] = self.index["format"]
        if not running and not found:
            out["note"] = (
                "No RandomX data from the periods tried. This does not clear the machine: memory may "
                "have been reused, the miner may have used another coin or algorithm, or the image "
                "may be compressed."
            )
        return out

    def explain(self, hit):
        cache, dataset = hit["cache"], hit["dataset"]
        out = self.chain.period(hit["height"])
        if cache:
            out["cache"] = cache | {"share": round(cache["pages"] / CACHE_PAGES, 4)}
        if dataset:
            out["dataset"] = dataset | {"share": round(dataset["pages"] / DATASET_PAGES, 4)}
        out["meaning"] = MINING if dataset else CHECKING
        return out

    def stop(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
