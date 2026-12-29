"""Partire da sola all'accesso al sistema, nascosta nella tray. Solo libreria standard."""
import os
import sys
from pathlib import Path

from . import COMANDO, ICONA_MENU, NEL_SISTEMA, NOME, RADICE, SLUG, SU_WINDOWS, sistema

VOCE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / f"{COMANDO if NEL_SISTEMA else SLUG}.desktop"
# con $HOME la voce vale anche copiata su un altro PC
LANCIO = f"{COMANDO} --tray" if NEL_SISTEMA else f"sh -c 'exec \"$HOME/.local/bin/{COMANDO}\" --tray'"


_dell_app = None


def usa(attivo_, imposta_):
    """Per le app che hanno già una loro voce di avvio (per esempio quella del pacchetto, in /etc/xdg/autostart)."""
    global _dell_app
    _dell_app = attivo_, imposta_


def _lancio_windows():
    if sistema.CONGELATO:
        return f'"{sys.executable}" --tray'
    senza_console = Path(sys.executable).with_name("pythonw.exe")
    return f'"{senza_console if senza_console.exists() else sys.executable}" "{RADICE / COMANDO}" --tray'


def attivo():
    if _dell_app:
        return _dell_app[0]()
    return sistema.avvio_attivo(SU_WINDOWS["nome"]) if sistema.WINDOWS else VOCE.exists()


def imposta(si):
    if _dell_app:
        _dell_app[1](si)
        return
    if sistema.WINDOWS:
        sistema.imposta_avvio(SU_WINDOWS["nome"], _lancio_windows() if si else "")
        return
    if not si:
        VOCE.unlink(missing_ok=True)
        return
    VOCE.parent.mkdir(parents=True, exist_ok=True)
    tmp = VOCE.with_suffix(".tmp")
    tmp.write_text(f"[Desktop Entry]\nType=Application\nName={NOME}\nExec={LANCIO}\n"
                   f"Icon={ICONA_MENU}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n", encoding="utf-8")
    os.replace(tmp, VOCE)
