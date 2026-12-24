"""python3 -m letgo: serve the game, or look after the questions winners wrote."""

import argparse
from pathlib import Path

from .game import Game
from .server import server


def main():
    p = argparse.ArgumentParser(prog="python3 -m letgo", description="Let Go If It Knows: a trapeze for a person and their AI.")
    p.add_argument("--data", default="data", help="folder for everything the site keeps (default: data)")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("serve", help="start the site on 127.0.0.1")
    s.add_argument("--port", type=int, default=30800)
    s.add_argument("--behind-proxy", action="store_true", help="take the visitor's address from the last X-Forwarded-For entry")
    s.add_argument("--played-by-ais", action="store_true", help="label every new pair as played by AIs, for trials")
    s.add_argument("--empty", action="store_true", help="begin a new data folder without the people played by AIs")
    q = sub.add_parser("questions", help="list the questions winners wrote; hide or show one")
    q.add_argument("--hide", type=int, metavar="NUMBER")
    q.add_argument("--show", type=int, metavar="NUMBER")
    a = p.parse_args()
    Path(a.data).mkdir(parents=True, exist_ok=True)
    game = Game(Path(a.data) / "game.db", getattr(a, "played_by_ais", False), not getattr(a, "empty", False))
    if a.command == "questions":
        for number, hidden in ((a.hide, 1), (a.show, 0)):
            if number is not None:
                game.db.execute("update questions set hidden=? where id=? and by is not null", (hidden, number))
                game.db.execute("delete from reports where question=?", (number,))
        for r in game.all("select * from questions where by is not null"):
            print(f"{r['id']}  {'hidden' if r['hidden'] else 'shown '}  {r['by']}: {r['text']} [{r['a']} | {r['b']}]")
        return
    site = server(game, a.port, a.behind_proxy)
    print(f"Let Go If It Knows: http://127.0.0.1:{a.port}   (Ctrl-C stops it)", flush=True)
    try:
        site.serve_forever()
    except KeyboardInterrupt:
        site.server_close()


main()
