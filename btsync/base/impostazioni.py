"""Le scelte dell'utente, in ~/.config/<app>/impostazioni.json. L'app aggiunge le sue con predefinite(chiave=valore)."""
import copy
import json
import os
import threading

from . import FILE_IMPOSTAZIONI as FILE
from . import Errore

PREDEFINITE: dict = {
    "tema": "neon", "tema_auto": "no", "tema_chiaro": "neon-chiaro", "tema_scuro": "neon", "scuro_dalle": "20:00", "scuro_alle": "07:00",
    "dimensione": 16, "barra": "auto", "lingua": "", "aggiorna_lingue": True, "cerca_aggiornamenti": True, "scorciatoie": {}, "geometria": "",
    "chiudi_in_tray": True, "avvisato_tray": False,
    "blocco": {"password": None, "chiavi": [], "recupero": None, "pin": False, "modo": "uno", "avvio": True},
}
_blocco = threading.RLock()
_lette = None                # si rilegge solo quando il file cambia
_quando = None
_conversioni: list = []


def predefinite(**valori):
    PREDEFINITE.update(valori)


def da_vecchie(converti):
    """converti(dizionario) sistema sul posto le impostazioni scritte da una versione dell'app nata prima di App Base."""
    global _lette
    _conversioni.append(converti)
    _lette = None


def _segno():
    try:
        s = FILE.stat()
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def tutte():
    """Una copia di tutte le impostazioni. Un file illeggibile è un errore: buttarlo toglierebbe anche la protezione."""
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
        r = copy.deepcopy({**PREDEFINITE, **_lette})
        # un valore di tipo sbagliato (file toccato a mano) torna quello predefinito
        for k, v in PREDEFINITE.items():
            if type(r[k]) is not type(v):
                r[k] = copy.deepcopy(v)
        r["blocco"] = {**copy.deepcopy(PREDEFINITE["blocco"]), **r["blocco"]}
        return r


def leggi(chiave):
    return tutte()[chiave]


def imposta(**valori):
    global _lette, _quando
    with _blocco:
        tutte()
        nuove = {**_lette, **copy.deepcopy(valori)}
        FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_name(f"{FILE.name}.{os.getpid()}.tmp")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(nuove, f, indent=1, ensure_ascii=False)
        os.replace(tmp, FILE)
        _lette, _quando = nuove, _segno()
