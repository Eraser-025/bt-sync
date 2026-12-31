"""La base comune delle app (repository app-base: si modifica solo lì, poi strumento/base.py copia).

Sta dentro il pacchetto dell'app, nella cartella «base». Chi è l'app lo dice programma.json, accanto a questa cartella:
  {"slug": "e-gallery", "nome": "E-Gallery", "icona": "icona.svg"}
Facoltativi, per le app nate prima della base: "repo" (nome del repository e della cartella in ~/.local/src, se non è lo slug),
"comando" (chi apre la finestra, se lo slug è un altro programma), "impostazioni" (il file delle impostazioni, in ~/.config/<slug>),
"nel_sistema" (la installa il pacchetto della distribuzione: il comando si trova da solo, non è in ~/.local/bin).
"app" ({slug: nome} di tutte le app: solo in Eraser Launcher, che decide i loro temi).
"desktop" (il file .desktop della finestra, se non si chiama come lo slug), "windows" (se c'è anche lì: sistema.py).
Il numero di versione è nel file VERSION: in cima al repository, o dentro il pacchetto se finisce fra i moduli di Python.
"""
import json
import os
from pathlib import Path

from . import sistema

PACCHETTO = Path(__file__).resolve().parent.parent
RADICE = PACCHETTO.parent
_dati = json.loads((PACCHETTO / "programma.json").read_text(encoding="utf-8"))
SLUG, NOME = _dati["slug"], _dati["nome"]
ICONA = PACCHETTO / _dati.get("icona", "icona.svg")
ICONA_MENU = _dati.get("icona_menu", SLUG)            # il nome con cui l'installatore la dà al sistema
REPO, COMANDO = _dati.get("repo", SLUG), _dati.get("comando", SLUG)
NEL_SISTEMA = bool(_dati.get("nel_sistema"))
DESKTOP = _dati.get("desktop", SLUG)
VERSIONE = next(f for f in (PACCHETTO / "VERSION", RADICE / "VERSION") if f.exists()).read_text(encoding="utf-8").strip()
CONF = Path(os.environ.get(SLUG.upper().replace("-", "_") + "_CONF")
            or sistema.cartella("conf", SLUG))
CACHE = sistema.cartella("cache", SLUG)
FILE_IMPOSTAZIONI = CONF / _dati.get("impostazioni", "impostazioni.json")
REGISTRO = sistema.cartella("stato", SLUG) / "errori.log"
APP: dict = _dati.get("app", {})
SU_WINDOWS = {"setup": "", "nome": NOME, **_dati.get("windows", {})}


class Errore(Exception):
    """Un errore da mostrare così com'è."""
