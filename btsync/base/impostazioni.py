"""Le scelte dell'utente, in ~/.config/<app>/impostazioni.json. L'app aggiunge le sue con predefinite(chiave=valore)."""
import copy
import json
import os
import threading
import time

from . import FILE_IMPOSTAZIONI as FILE
from . import Errore

PREDEFINITE: dict = {
    "tema": "neon", "tema_auto": "no", "tema_chiaro": "neon-chiaro", "tema_scuro": "neon", "scuro_dalle": "20:00", "scuro_alle": "07:00",
    "dimensione": 16, "barra": "auto", "lingua": "", "aggiorna_lingue": True, "aggiorna_temi": True, "cerca_aggiornamenti": True, "scorciatoie": {}, "geometria": "",
    "chiudi_in_tray": True, "avvisato_tray": False,
    "blocco": {"password": None, "chiavi": [], "recupero": None, "pin": False, "modo": "uno", "avvio": True},
}
_blocco = threading.RLock()
_lette = None                # si rilegge solo quando il file cambia
_quando = None
_conversioni: list = []
_altrove: list = []          # (chiavi, leggi, scrivi)


def predefinite(**valori):
    PREDEFINITE.update(valori)


def da_vecchie(converti):
    """converti(dizionario) sistema sul posto le impostazioni scritte da una versione dell'app nata prima di App Base."""
    global _lette
    _conversioni.append(converti)
    _lette = None


def altrove(chiavi, leggi_, scrivi):
    """Queste impostazioni stanno in un altro file dell'app, che usano anche altri suoi programmi.
    leggi_() → {chiave: valore} di quelle scritte; scrivi({chiave: valore}) → Errore se non riesce."""
    _altrove.append((frozenset(chiavi), leggi_, scrivi))


def _segno():
    try:
        s = FILE.stat()
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def _aggiorna():
    """Rilegge il file se è cambiato. Uno illeggibile è un errore: buttarlo toglierebbe anche la protezione."""
    global _lette, _quando
    with _blocco:
        segno = _segno()
        if _lette is None or segno != _quando:
            try:
                d = json.loads(FILE.read_text(encoding="utf-8")) if segno else {}
                if not isinstance(d, dict):
                    raise ValueError("non è un oggetto")
                for converti in _conversioni:
                    converti(d)
            except (OSError, ValueError) as e:
                raise Errore(f"{FILE}: {e}") from None
            _lette, _quando = d, segno


def tutte():
    """Una copia di tutte le impostazioni."""
    with _blocco:
        _aggiorna()
        r = copy.deepcopy({**PREDEFINITE, **_lette})
        for _chiavi, leggi_, _scrivi in _altrove:
            r.update(leggi_())
        # un valore di tipo sbagliato (file toccato a mano) torna quello predefinito
        for k, v in PREDEFINITE.items():
            if type(r[k]) is not type(v):
                r[k] = copy.deepcopy(v)
        r["blocco"] = {**copy.deepcopy(PREDEFINITE["blocco"]), **r["blocco"]}
        return r


def leggi(chiave):
    """Una sola, senza copiare le altre: si chiama a ogni immagine e a ogni passo."""
    with _blocco:
        if chiave == "blocco" or any(chiave in chiavi for chiavi, _leggi, _scrivi in _altrove):
            return tutte()[chiave]
        _aggiorna()
        if chiave not in PREDEFINITE:
            return copy.deepcopy(_lette[chiave])
        v, solita = _lette.get(chiave, PREDEFINITE[chiave]), PREDEFINITE[chiave]
        return copy.deepcopy(v if type(v) is type(solita) else solita)


def scelta_dall_utente(chiave):
    """L'ha impostata lui, o vale ancora quella di partenza?"""
    with _blocco:
        _aggiorna()
        return chiave in _lette


def imposta(**valori):
    global _lette, _quando
    with _blocco:
        tutte()
        for chiavi, _leggi, scrivi in _altrove:
            if sue := {k: valori.pop(k) for k in chiavi & valori.keys()}:
                scrivi(sue)
        if not valori:
            return
        nuove = {**_lette, **copy.deepcopy(valori)}
        FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_name(f"{FILE.name}.{os.getpid()}.tmp")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(nuove, f, indent=1, ensure_ascii=False)
        for volta in range(20):                 # su Windows non si sostituisce un file che un altro sta leggendo
            try:
                os.replace(tmp, FILE)
                break
            except PermissionError:
                if volta == 19:
                    raise
                time.sleep(0.05)
        _lette, _quando = nuove, _segno()
