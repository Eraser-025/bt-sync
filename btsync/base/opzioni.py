"""Le impostazioni semplici del programma, leggibili e modificabili da Eraser Launcher.

Viene da App Base. Solo libreria standard.
    <programma> opzioni                     elenco in JSON
    <programma> opzioni id=valore …         cambia e poi elenca (tutto o niente: un valore sbagliato non cambia nulla)
    <programma> opzioni … --su FILE         risposta in FILE (Windows: un programma senza console non ha uscita)

Risposta: {"options": [{"id", "label", "type": "bool"|"choice", "value", "choices": [[valore, etichetta], …]}]}
oppure {"error": "…"} con codice 1.
"""
import json
import os
import sys
from pathlib import Path

from .lingua import _

VERO, FALSO = ("true", "1", "si", "sì"), ("false", "0", "no")


def voce(chiave, nome, scelte=None):
    """La Voce di una delle impostazioni dell'app."""
    from . import impostazioni
    return Voce(chiave, nome, lambda: impostazioni.leggi(chiave), lambda v: impostazioni.imposta(**{chiave: v}), scelte)


class Voce:
    """Un'opzione: sì/no, oppure una scelta tra `scelte` [(valore, etichetta)]. Valori delle scelte: testo."""

    def __init__(self, id_, etichetta, leggi, scrivi, scelte=None):
        self.id, self.etichetta, self.leggi, self.scrivi, self.scelte = id_, etichetta, leggi, scrivi, scelte

    def descrivi(self):
        d = {"id": self.id, "label": self.etichetta, "type": "choice" if self.scelte else "bool",
             "value": self.leggi() if self.scelte else bool(self.leggi())}
        if self.scelte:
            d["choices"] = [list(s) for s in self.scelte]
        return d

    def converti(self, testo):
        if self.scelte:
            if testo in [v for v, _x in self.scelte]:
                return testo
        elif testo.lower() in VERO + FALSO:
            return testo.lower() in VERO
        raise ValueError(_("invalid value for {id}: {testo}").format(id=self.id, testo=testo))


def esegui(argomenti, voci):
    """→ la risposta (dizionario). Prima si controlla tutto, poi si scrive."""
    per_id = {v.id: v for v in voci}
    try:
        cambi = []
        for a in argomenti:
            id_, uguale, testo = a.partition("=")
            if not uguale or id_ not in per_id:
                raise ValueError(_("unknown option: {a}").format(a=a))
            cambi.append((per_id[id_], per_id[id_].converti(testo)))
        for voce, valore in cambi:
            voce.scrivi(valore)
        return {"options": [v.descrivi() for v in voci]}
    except (OSError, ValueError) as e:
        return {"error": str(e)}


def comando(argomenti, voci):
    """Il comando «opzioni» completo. Ritorna il codice di uscita."""
    argomenti, su = list(argomenti), None
    if "--su" in argomenti[:-1]:
        k = argomenti.index("--su")
        su = Path(argomenti[k + 1])
        del argomenti[k:k + 2]
    risposta = esegui(argomenti, voci)
    testo = json.dumps(risposta, ensure_ascii=su is None)        # ASCII nell'uscita: nessun problema di codifica
    if su is None:
        print(testo, flush=True)
    else:
        tmp = su.with_name(su.name + ".tmp")
        tmp.write_text(testo, encoding="utf-8")
        os.replace(tmp, su)
        if sys.stderr and "error" in risposta:
            print(risposta["error"], file=sys.stderr)
    return 1 if "error" in risposta else 0
