"""Quali temi ogni app mostra, e con quale parte: lo decide il pannello di Eraser Launcher. Solo libreria standard.

Un file: {"standard": "neon", "nascosti": ["magma"], "app": {"e-gallery": {"standard": "cielo", "nascosti": ["alieno"]}}}
  standard: il tema di chi non ne ha mai scelto uno      nascosti: quelli che non compaiono negli elenchi e non si scaricano
Ce ne sono due, che si sommano: quello pubblicato per tutti (themes/rules.json su GitHub, lo scarica temi_rete.py) e quello di questo computer
(~/.config/eraser-temi/regole.json). Per lo standard vince quello di questo computer.
"""
import json
import re

from . import SLUG, sistema

CARTELLA = sistema.cartella("conf", "eraser-temi")
QUI = CARTELLA / "regole.json"
ID = re.compile(r"[a-z0-9-]{1,60}")
_lette: dict = {}               # file → (quando è cambiato, regole)


def pubblicate():
    from .lingua import testi
    return testi().app.data.parent / "themes" / "rules.json"


def _una(d):
    d = d if isinstance(d, dict) else {}
    via, s = d.get("nascosti"), d.get("standard")
    return {"standard": s if isinstance(s, str) and ID.fullmatch(s) else "",
            "nascosti": sorted({x for x in via if isinstance(x, str) and ID.fullmatch(x)}) if isinstance(via, list) else []}


def pulisci(d):
    app = d.get("app") if isinstance(d, dict) else None
    app = {k: _una(v) for k, v in app.items() if ID.fullmatch(k)} if isinstance(app, dict) else {}
    return {**_una(d), "app": {k: v for k, v in sorted(app.items()) if v["standard"] or v["nascosti"]}}


def leggi(f):
    try:
        s = f.stat()
        segno = s.st_mtime_ns, s.st_size
        if _lette.get(f, (None,))[0] != segno:
            _lette[f] = segno, pulisci(json.loads(f.read_text(encoding="utf-8")))
        return _lette[f][1]
    except (OSError, ValueError):
        return pulisci({})


def scrivi(f, regole):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".nuovo")
    tmp.write_text(json.dumps(pulisci(regole), indent=1) + "\n", encoding="utf-8")
    tmp.replace(f)


def nascosti(slug=SLUG):
    return {x for r in (leggi(pubblicate()), leggi(QUI)) for x in (*r["nascosti"], *r["app"].get(slug, {}).get("nascosti", ()))}


def standard(slug=SLUG):
    """Il primo che lo dice: questo computer per quest'app, per tutte, poi chi pubblica."""
    return next((s for r in (leggi(QUI), leggi(pubblicate())) for s in (r["app"].get(slug, {}).get("standard"), r["standard"]) if s), "")
