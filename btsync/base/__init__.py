"""La base comune delle app (repository app-base: si modifica solo lì, poi strumento/base.py copia).

Sta dentro il pacchetto dell'app, nella cartella «base». Chi è l'app lo dice programma.json, accanto a questa cartella:
  {"slug": "e-gallery", "nome": "E-Gallery", "icona": "icona.svg"}
Facoltativi, per le app nate prima della base: "repo" (nome del repository e della cartella in ~/.local/src, se non è lo slug),
"comando" (chi apre la finestra, se lo slug è un altro programma), "impostazioni" (il file delle impostazioni, in ~/.config/<slug>),
"nel_sistema" (la installa il pacchetto della distribuzione: il comando si trova da solo, non è in ~/.local/bin).
Il numero di versione è nel file VERSION, in cima al repository.
"""
import json
import os
from pathlib import Path

PACCHETTO = Path(__file__).resolve().parent.parent
RADICE = PACCHETTO.parent
_dati = json.loads((PACCHETTO / "programma.json").read_text(encoding="utf-8"))
SLUG, NOME = _dati["slug"], _dati["nome"]
ICONA = PACCHETTO / _dati.get("icona", "icona.svg")
ICONA_MENU = _dati.get("icona_menu", SLUG)            # il nome con cui l'installatore la dà al sistema
REPO, COMANDO = _dati.get("repo", SLUG), _dati.get("comando", SLUG)
NEL_SISTEMA = bool(_dati.get("nel_sistema"))
VERSIONE = (RADICE / "VERSION").read_text(encoding="utf-8").strip()
CONF = Path(os.environ.get(SLUG.upper().replace("-", "_") + "_CONF")
            or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / SLUG)
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / SLUG
FILE_IMPOSTAZIONI = CONF / _dati.get("impostazioni", "impostazioni.json")
REGISTRO = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / SLUG / "errori.log"


class Errore(Exception):
    """Un errore da mostrare così com'è."""
