"""C'è una versione nuova? La si prende da GitHub, con lo stesso comando <app>-update che si usa dal terminale.

Due fonti, come in _fonte.sh: il repository di Marco (git) o le release dell'organizzazione degli amici.
Su Windows solo le seconde, e solo se c'è l'installatore di quella versione: una release per Linux non è un aggiornamento.
"""
import json
import os
import re
import subprocess
from pathlib import Path

from . import NOME, RADICE, REPO, SLUG, SU_WINDOWS, VERSIONE, Errore, sistema
from .lingua import _

REPO_AMICI = f"eraser-launcher/{REPO}"
COMANDO = RADICE / f"{SLUG}-update"
INSTALLATA = Path(os.environ.get("ERASER_SRC") or Path.home() / ".local/src" / REPO)
STATO_INSTALLATO = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / f"{SLUG}-installed-commit"


def installabile():
    """Si aggiorna da sé solo la copia installata, mai la cartella di sviluppo."""
    if sistema.WINDOWS:
        return sistema.CONGELATO and bool(SU_WINDOWS["setup"])
    return RADICE == INSTALLATA.resolve() and COMANDO.is_file()


def _esegui(*comando, tempo=30, **ambiente):
    try:
        return subprocess.run(comando, capture_output=True, timeout=tempo, **sistema.TESTO, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **ambiente})
    except (OSError, subprocess.SubprocessError) as e:
        raise Errore(_("GitHub is not reachable: {e}").format(e=e)) from None


def numero(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def novita_dopo(changelog, versione):
    """Le righe del CHANGELOG delle versioni più nuove di questa."""
    righe, dentro = [], False
    for r in changelog.splitlines():
        if m := re.match(r"## \[?(\d+\.\d+\.\d+)", r):
            dentro = numero(m[1]) > numero(versione)
        elif dentro and r.startswith("- "):
            righe.append(re.sub(r"[*`]", "", r[2:]).strip())
        elif dentro and r.startswith("  ") and righe:
            righe[-1] += " " + re.sub(r"[*`]", "", r).strip()
    return righe


def _da_git():
    def g(*a):
        return _esegui("git", "-C", str(RADICE), *a)
    r = g("-c", "credential.https://github.com.helper=", "-c", "credential.https://github.com.helper=!gh auth git-credential",
          "fetch", "--quiet", "origin", "main")
    if r.returncode:
        raise Errore(_("GitHub is not reachable or access denied:") + "\n" + r.stderr.strip()[-300:])
    commit = g("log", "--format=%s", "HEAD..origin/main").stdout.splitlines()
    return {"ultima": g("show", "origin/main:VERSION").stdout.strip() or "?", "disponibile": bool(commit), "da": "git",
            "novita": novita_dopo(g("show", "origin/main:CHANGELOG.md").stdout, VERSIONE) or commit}


def _dagli_amici():
    r = _esegui(sistema.trova_gh(), "release", "view", "--repo", REPO_AMICI, "--json", "tagName,body,assets")
    if r.returncode:
        raise Errore(_("the versions on GitHub cannot be read (you need the invitation and “gh auth login”)"))
    d = json.loads(r.stdout)
    tag = d.get("tagName", "")
    novita = [x.strip("-* ").strip() for x in (d.get("body") or "").splitlines()[1:] if x.strip()]
    c_e = not sistema.WINDOWS or sistema.setup_di(SU_WINDOWS["setup"], tag, [x.get("name") for x in d.get("assets") or []])
    return {"ultima": tag.lstrip("v") or "?", "disponibile": bool(c_e) and numero(tag) > numero(VERSIONE), "novita": novita, "da": "org"}


def cerca():
    """{"ultima", "disponibile", "novita": […], "da"}"""
    if sistema.WINDOWS or not (RADICE / ".git").exists():
        return _dagli_amici()
    try:
        return _da_git()
    except Errore as e:
        try:
            return _dagli_amici()
        except Errore:
            raise e from None


def installa(da):
    if not installabile():
        raise Errore(_("this is the development folder: it does not update itself"))
    if sistema.WINDOWS:
        tag = "v" + _dagli_amici()["ultima"]
        try:
            sistema.lancia_setup(sistema.scarica_setup(REPO_AMICI, tag, SU_WINDOWS["setup"].replace("{v}", tag[1:])))
        except (OSError, subprocess.SubprocessError) as e:
            raise Errore(_("the update failed:") + f"\n{e}") from None
        return
    r = _esegui("sh", str(COMANDO), tempo=600, ERASER_SRC=str(RADICE), ERASER_FONTE=da)
    if r.returncode:
        raise Errore(_("the update failed:") + "\n" + re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr).strip()[-900:])


__all__ = ["NOME", "cerca", "installa", "installabile", "novita_dopo"]
