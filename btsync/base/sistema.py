"""Quello che cambia fra Linux e Windows, in un posto solo: cartelle, avvio con il sistema, installatore. Solo libreria standard.

Su Windows l'app è un eseguibile di PyInstaller messo da un installatore Inno Setup, per l'utente e senza permessi di amministratore.
In programma.json c'è "windows": {"setup": "MiaApp-Setup-{v}.exe", "nome": "Mia App"}: il file che sta nelle release degli amici, e il
nome della voce di avvio (quello che aveva prima della base, o resterebbe accesa due volte).
"""
import contextlib
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WINDOWS = sys.platform == "win32"
CONGELATO = bool(getattr(sys, "frozen", False))                                 # eseguibile di PyInstaller
SENZA_CONSOLE: dict = {"creationflags": 0x08000000} if WINDOWS else {}          # niente finestra nera per ogni comando
TESTO: dict = {"text": True, "encoding": "utf-8", "errors": "replace", **SENZA_CONSOLE}        # su Windows il predefinito non è UTF-8
CHIAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _windows(variabile, altrimenti):
    return Path(os.environ.get(variabile) or Path.home() / "AppData" / altrimenti)


def cartella(cosa, slug):
    """cosa: conf | cache | stato"""
    if WINDOWS:
        return _windows("APPDATA", "Roaming") / slug if cosa == "conf" else _windows("LOCALAPPDATA", "Local") / slug / cosa
    variabile, altrimenti = {"conf": ("XDG_CONFIG_HOME", ".config"), "cache": ("XDG_CACHE_HOME", ".cache"),
                             "stato": ("XDG_STATE_HOME", ".local/state")}[cosa]
    return Path(os.environ.get(variabile) or Path.home() / altrimenti) / slug


def trova_gh():
    """GitHub CLI: su Windows anche quello che porta Eraser Launcher, se non è nel PATH."""
    if gh := shutil.which("gh"):
        return gh
    suo = _windows("LOCALAPPDATA", "Local") / "Programs/Eraser Launcher/bin/gh.exe"
    return str(suo) if WINDOWS and suo.is_file() else "gh"


# ---------------------------------------------------------------- avvio con Windows

def avvio_attivo(nome):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHIAVE_RUN) as k:
            winreg.QueryValueEx(k, nome)
            return True
    except OSError:
        return False


def imposta_avvio(nome, comando):
    """comando vuoto: toglie la voce."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHIAVE_RUN) as k:
        if comando:
            winreg.SetValueEx(k, nome, 0, winreg.REG_SZ, comando)
        else:
            with contextlib.suppress(OSError):
                winreg.DeleteValue(k, nome)


# ---------------------------------------------------------------- installatore

def setup_di(schema, tag, file):
    """Il nome dell'installatore di quella versione, se fra i file della release c'è."""
    nome = schema.replace("{v}", tag.lstrip("v"))
    return nome if nome in file else None


def scarica_setup(repo, tag, nome):
    """L'installatore in una cartella temporanea, controllato con SHA256SUMS. OSError se qualcosa non torna."""
    d = Path(tempfile.mkdtemp(prefix="aggiorna-"))
    r = subprocess.run([trova_gh(), "release", "download", tag, "--repo", repo, "--dir", str(d), "--pattern", nome, "--pattern", "SHA256SUMS"],
                       capture_output=True, timeout=1800, **TESTO)
    file, somme = d / nome, d / "SHA256SUMS"
    if r.returncode or not file.is_file() or not somme.is_file():
        shutil.rmtree(d, ignore_errors=True)
        raise OSError(r.stderr.strip()[-300:] or nome)
    with open(file, "rb") as f:
        impronta = hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).hexdigest()
    if not re.search(rf"^{impronta} [ *]{re.escape(nome)}$", somme.read_text(encoding="utf-8"), re.M):
        shutil.rmtree(d, ignore_errors=True)
        raise OSError(f"SHA256: {nome}")
    return file


def lancia_setup(file):
    """In silenzio e staccato: chiude l'app, la aggiorna e la riapre (voce [Run] dell'installatore)."""
    subprocess.Popen([str(file), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], close_fds=True,
                     creationflags=0x00000008 | 0x00000200)          # DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP


# ---------------------------------------------------------------- finestre

def identita(slug):
    """Una voce sua nella barra delle applicazioni, con la sua icona."""
    if WINDOWS:
        import ctypes
        with contextlib.suppress(OSError, AttributeError):
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"Eraser.{slug}")


def cedi_primo_piano():
    """Chi è stato appena aperto dall'utente lascia che a venire davanti sia la finestra già aperta."""
    if WINDOWS:
        import ctypes
        with contextlib.suppress(OSError, AttributeError):
            ctypes.windll.user32.AllowSetForegroundWindow(-1)


def uscita_leggibile():
    """Chi legge da una pipe (Eraser Launcher) si aspetta UTF-8; un eseguibile senza console può non avere nessuna uscita."""
    if WINDOWS:
        for flusso in (sys.stdout, sys.stderr):
            with contextlib.suppress(AttributeError, ValueError, OSError):
                flusso.reconfigure(encoding="utf-8", errors="replace")
