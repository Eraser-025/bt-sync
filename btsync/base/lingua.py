"""I testi nella lingua scelta: nel codice sono in inglese, le traduzioni stanno in <app>/lang.

  _("Close")                              il testo nella lingua scelta (nelle Impostazioni, altrimenti quella del sistema)
  ngettext("{n} image", "{n} images", n)  col plurale giusto; {n} si riempie dopo con .format(n=n)

Si legge una volta, all'avvio: per questo _() va bene anche nelle costanti, e una lingua nuova vale dalla prossima apertura.
lang, languages.py e languages_qt.py vengono da Eraser Lingue: si cambiano lì. ERASER_LINGUA (per le prove) vince su tutto.
"""
import functools
import os

from . import PACCHETTO, Errore, impostazioni, languages


@functools.lru_cache(maxsize=None)
def testi():
    try:
        scelta = impostazioni.leggi("lingua")
    except Errore:
        scelta = ""
    return languages.Texts(PACCHETTO / "lang", os.environ.get("ERASER_LINGUA") or scelta)


def _(testo):
    return testi().tr(testo)


def ngettext(uno, tanti, n):
    return testi().ntr(uno, tanti, n)
