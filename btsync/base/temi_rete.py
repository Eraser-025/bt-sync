"""I temi nuovi, presi da GitHub come le lingue: una volta al giorno all'avvio, o subito con «Cerca aggiornamenti».

Quelli dentro l'app (base/temi) non cambiano; gli altri li pubblica strumento/temi.py di App Base, dopo averli provati in tutte le app.
Sono solo colori, più il nome di una forma che l'app conosce già: niente codice. Un tema con una forma che qui manca si salta e
arriva da solo quando l'app si aggiorna.
"""
import json
import re
import threading
import time

from . import Errore, impostazioni, languages, stili, temi
from .lingua import testi

FONTE, CARTELLA = "eraser-launcher/eraser-languages", "themes"
GIORNO, MASSIMO = 86400, 200


def _prendi(nome):
    try:
        d = json.loads(languages.from_github(FONTE, f"{CARTELLA}/{nome}") or "null")
    except ValueError:
        d = None
    return d if isinstance(d, dict) else None


def aggiorna(subito=False):
    """Scarica i temi nuovi o corretti. → i loro nomi; None se non era ora di guardare. Errore se GitHub non risponde."""
    dove = temi.cartella_scaricati()
    segno = dove / "checked"
    if not subito and segno.is_file() and 0 <= time.time() - segno.stat().st_mtime < GIORNO:
        return None
    dove.mkdir(parents=True, exist_ok=True)
    segno.touch()
    elenco = (_prendi("index.json") or {}).get("themes")
    if not isinstance(elenco, dict):
        raise Errore("themes")
    nomi = []
    for ida, numero in list(elenco.items())[:MASSIMO]:
        if not re.fullmatch(r"[a-z0-9-]{1,60}", ida) or ida == temi.SISTEMA or type(numero) is not int:
            continue
        if numero <= max(temi.numero(temi.QUI / "temi" / f"{ida}.json"), temi.numero(dove / f"{ida}.json")):
            continue
        d = _prendi(f"{ida}.json")
        if not d or d.get("stile", "") not in ("", *stili.STILI):
            continue
        prova = dove / f"{ida}.nuovo"
        languages.write(prova, {**d, "revisione": numero})
        if letto := temi.leggi(prova):
            prova.replace(dove / f"{ida}.json")
            nomi.append(temi.nome(letto))
        else:
            prova.unlink()
    return nomi


def in_silenzio(subito=False):
    """All'avvio, senza fermare niente. I temi arrivati compaiono nelle Impostazioni; se è cambiato quello in uso, la finestra lo segue da sé."""
    if not impostazioni.leggi("aggiorna_temi"):
        return
    testi()                                     # le traduzioni si leggono qui, non nell'altro filo

    def lavoro():
        try:
            aggiorna(subito)
        except (Errore, OSError):
            pass                                # senza rete si riprova domani
    threading.Thread(target=lavoro, daemon=True, name="temi").start()
