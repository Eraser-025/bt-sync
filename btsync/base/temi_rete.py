"""I temi nuovi, presi da GitHub come le lingue: una volta al giorno all'avvio, o subito con «Cerca aggiornamenti».

Quelli dentro l'app (base/temi) non cambiano; gli altri li pubblica strumento/temi.py di App Base, dopo averli provati in tutte le app.
Sono solo colori e valori della forma: niente codice. Un tema con una forma che qui manca si salta e arriva da solo quando l'app si aggiorna.
Insieme arrivano le regole (temi_regole.py): i temi che nascondono a quest'app non si scaricano.
"""
import base64
import json
import re
import subprocess
import threading
import time

from . import APP, VERSIONE, Errore, impostazioni, languages, sistema, stili, temi, temi_regole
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
    # l'app appena aggiornata guarda subito: spesso i temi nuovi escono insieme a lei
    if not subito and segno.is_file() and 0 <= time.time() - segno.stat().st_mtime < GIORNO and segno.read_text(encoding="utf-8") == VERSIONE:
        return None
    dove.mkdir(parents=True, exist_ok=True)
    segno.write_text(VERSIONE, encoding="utf-8")
    elenco = (_prendi("index.json") or {}).get("themes")
    if not isinstance(elenco, dict):
        raise Errore("themes")
    regole = _prendi("rules.json")
    if regole is not None:                      # non ci sono, o non si leggono: restano quelle di prima
        temi_regole.scrivi(temi_regole.pubblicate(), regole)
    nomi, via = [], set() if APP else temi_regole.nascosti()             # Eraser Launcher li vuole tutti: li deve poter riaccendere
    for ida, numero in list(elenco.items())[:MASSIMO]:
        if not re.fullmatch(r"[a-z0-9-]{1,60}", ida) or ida == temi.SISTEMA or type(numero) is not int or ida in via:
            continue
        if numero <= max(temi.numero(temi.QUI / "temi" / f"{ida}.json"), temi.numero(dove / f"{ida}.json")):
            continue
        d = _prendi(f"{ida}.json")
        if not d or not stili.conosce(d):
            continue
        prova = dove / f"{ida}.nuovo"
        languages.write(prova, {**d, "revisione": numero})
        if letto := temi.leggi(prova):
            prova.replace(dove / f"{ida}.json")
            nomi.append(temi.nome(letto))
        else:
            prova.unlink()
    return nomi


def _gh(*a):
    """La risposta di GitHub, col conto con cui si è entrati in gh. Errore se dice di no."""
    try:
        r = subprocess.run([sistema.trova_gh(), "api", *a], capture_output=True, timeout=30, check=False, stdin=subprocess.DEVNULL, **sistema.TESTO)
    except (OSError, subprocess.SubprocessError) as e:
        raise Errore(str(e)) from None
    if r.returncode:
        raise Errore((r.stderr.strip().splitlines() or ["GitHub"])[-1])
    return r.stdout.strip()


def puo_pubblicare():
    """Chi è entrato può scrivere nel repository dei temi? Lo dice GitHub, non un nome scritto qui."""
    try:
        return _gh(f"repos/{FONTE}", "--jq", ".permissions.push") == "true"
    except Errore:
        return False


def pubblica_regole(regole):
    """Le regole dei temi per tutte le app di tutti."""
    dove = f"repos/{FONTE}/contents/{CARTELLA}/rules.json"
    try:
        c_e = _gh(dove, "--jq", ".sha")
    except Errore as e:
        if "404" not in str(e):
            raise
        c_e = ""
    nome, posta = _gh("user", "--jq", '.login + " " + (.id | tostring) + "+" + .login + "@users.noreply.github.com"').split()     # mai l'email vera
    testo = base64.b64encode((json.dumps(temi_regole.pulisci(regole), indent=1) + "\n").encode()).decode()
    _gh("-X", "PUT", dove, "-f", "message=Themes: rules", "-f", f"content={testo}", *(["-f", f"sha={c_e}"] if c_e else []),
        *(x for chi in ("author", "committer") for x in ("-f", f"{chi}[name]={nome}", "-f", f"{chi}[email]={posta}")))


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
