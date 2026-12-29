# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""Translations: the texts are in btsync/lang, base/languages.py reads them."""
from pathlib import Path

from .base import languages

texts = languages.Texts(Path(__file__).resolve().parent / "lang")


def available():
    """Language code -> name of the language in that language."""
    return texts.available()


def system_language():
    """The best available language for the user's locale settings."""
    return languages.system_language(available())


def set_language(code=None):
    """Switch language; None (or an unknown code) means the system language."""
    return texts.choose(code)


def current():
    return texts.code


def _(message):
    return texts.tr(message)


def ngettext(singular, plural, n):
    return texts.ntr(singular, plural, n)


def N_(message):
    """Mark a string for translation without translating it yet."""
    return message


def render(parts):
    """Translate and join a structured message: [(msgid, {args}), ...]."""
    out = []
    for msgid, args in parts:
        text = _(msgid)
        try:
            text = text.format(**args)
        except (KeyError, IndexError, ValueError):   # broken translation
            text = msgid.format(**args)
        out.append(text)
    return " ".join(out)
