"""Read-only contract probe, explicit opt-in. Never opens a player database."""

import argparse
from src.integrations import providers as provider


def check():
    for name, url, field in [
        ("Chess.com profile", provider.CHESSCOM + "hikaru", "username"),
        (
            "Chess.com archive enumeration",
            provider.CHESSCOM + "hikaru/games/archives",
            "archives",
        ),
        ("Lichess profile", provider.LICHESS + "/api/user/DrNykterstein", "username"),
    ]:
        try:
            r = provider.request(url)
            print(
                name,
                r.status_code,
                "field present" if field in r.json() else "unexpected schema",
            )
        except provider.ProviderError as exc:
            print(name, str(exc))
    try:
        games = list(
            provider.games("lichess", "DrNykterstein", 0, 1735689600000, 1, "", None)
        )
        print(
            "Lichess game export",
            len(games),
            "standard completed game records",
            bool(games and games[0][1]),
        )
    except provider.ProviderError as exc:
        print("Game export", str(exc))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--public", required=True, action="store_true")
    parser.parse_args()
    check()
