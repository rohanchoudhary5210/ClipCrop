"""The looks an AI can build a Studio reel in: the film styles of the Opuscar library (Downloads page)."""
import json
import os

from .. import paths


def _root():
    return os.path.join(paths.TOOLS, "opuscar", "styles")


def looks():
    """[{id, name, group, uses, poster}] sorted by group then name; [] when the library isn't installed."""
    out = []
    for slug in os.listdir(_root()) if os.path.isdir(_root()) else []:
        try:
            d = json.load(open(os.path.join(_root(), slug, "style.json"), encoding="utf-8"))
            out.append({"id": slug, "name": d["en"], "group": d["category_en"], "uses": ", ".join(d.get("uses") or []),
                        "poster": os.path.join(_root(), slug, "poster.jpg")})
        except (OSError, ValueError, KeyError):
            continue  # README, or a half-finished download
    return sorted((x for x in out if not x["id"].startswith("_")), key=lambda x: (x["group"], x["name"]))


def ask_for(request, look):
    """The request with the look Rohan picked added to it."""
    return (f"{request}\nUse this look (table A in docs\\studio\\STYLES.md is not needed): {look['name']}, "
            f"tools\\opuscar\\styles\\{look['id']}\\STYLE.md")
