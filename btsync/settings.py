# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""The settings of this app on top of the common ones. To be imported before the rest of base:
temi.py translates its texts at once, and the language must already have its new name."""
from .base import impostazioni


def old_settings(cfg):
    """The names used in config.json up to bt-sync 1.5."""
    for old, new in (("language", "lingua"), ("language_updates", "aggiorna_lingue"),
                     ("check_updates", "cerca_aggiornamenti"), ("close_to_tray", "chiudi_in_tray")):
        if old in cfg:
            value = cfg.pop(old)
            cfg.setdefault(new, value or "" if old == "language" else bool(value))


impostazioni.predefinite(
    archive={},             # "adapter|mac" -> {"name", "mac"}
    notified=[],            # signatures of items already notified
    notify=True,
    right_system="")        # id of the system chosen for the right column
impostazioni.da_vecchie(old_settings)
