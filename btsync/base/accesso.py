"""Partire da sola all'accesso al sistema, nascosta nella tray. Solo libreria standard."""
import os
from pathlib import Path

from . import COMANDO, ICONA_MENU, NEL_SISTEMA, NOME, SLUG

VOCE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / f"{COMANDO if NEL_SISTEMA else SLUG}.desktop"
# con $HOME la voce vale anche copiata su un altro PC
LANCIO = f"{COMANDO} --tray" if NEL_SISTEMA else f"sh -c 'exec \"$HOME/.local/bin/{COMANDO}\" --tray'"


def attivo():
    return VOCE.exists()


def imposta(si):
    if not si:
        VOCE.unlink(missing_ok=True)
        return
    VOCE.parent.mkdir(parents=True, exist_ok=True)
    tmp = VOCE.with_suffix(".tmp")
    tmp.write_text(f"[Desktop Entry]\nType=Application\nName={NOME}\nExec={LANCIO}\n"
                   f"Icon={ICONA_MENU}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n", encoding="utf-8")
    os.replace(tmp, VOCE)
