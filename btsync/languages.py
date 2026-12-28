# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""Languages of an Eraser-025 app. This file comes from the repository eraser-lingue: change it only there.

The app carries its languages in a folder (index.json, en.json, de.json, …). On top of those there can be:
  downloaded   newer ones, taken from the repository of the app without waiting for a new version
  user         languages added by the user, translated with their own API key; they never leave the computer
For each text the newest official translation wins, then the user's one, then English.

As a command it answers with JSON (the widgets use it like this):
  languages.py state                       what there is besides the languages inside the app
  languages.py update [--now]              looks for new translations, at most once a day
  languages.py add CODE SERVICE [MODEL]    adds a language, or fills what it misses
  languages.py remove CODE                 removes a language of the user
  languages.py export CODE FILE            a copy of it, to send to the author
  languages.py ask-key SERVICE TITLE TEXT  asks for an API key in a window and puts it in the keyring
  languages.py forget-key SERVICE
"""
import functools
import gettext
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlparse

BATCH = 60  # texts in a request: few requests, because the free plans count them
DAY = 20 * 3600
BIGGEST = 2_000_000  # bytes of a downloaded file
GEMINI_SPARE = "gemini-3.5-flash"  # when the chosen model is overloaded

# name, base address (OpenAI style), suggested model, page where the key is made
PROVIDERS = {
    "gemini": ("Gemini", "https://generativelanguage.googleapis.com/v1beta", "gemini-3.5-flash-lite", "https://aistudio.google.com/apikey"),
    "groq": ("Groq", "https://api.groq.com/openai/v1", "openai/gpt-oss-120b", "https://console.groq.com/keys"),
    "cerebras": ("Cerebras", "https://api.cerebras.ai/v1", "gpt-oss-120b", "https://cloud.cerebras.ai"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1", "mistral-small-latest", "https://console.mistral.ai/api-keys"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", "openrouter/free", "https://openrouter.ai/keys"),
    "grok": ("Grok (xAI)", "https://api.x.ai/v1", "", "https://console.x.ai"),
    "deepl": ("DeepL", "", "", "https://www.deepl.com/your-account/keys"),
}

ONE = "nplurals=1; plural=0;"
TWO = "nplurals=2; plural=(n != 1);"
FRENCH = "nplurals=2; plural=(n > 1);"
SLAVIC = "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);"
CZECH = "nplurals=3; plural=(n==1 ? 0 : n>=2 && n<=4 ? 1 : 2);"
# code: (its own name, name in English, plural rule). A rule is code: it is never taken from a file.
LANGUAGES = {
    "en": ("English", "English", TWO),
    "it": ("Italiano", "Italian", TWO),
    "de": ("Deutsch", "German", TWO),
    "fr": ("Français", "French", FRENCH),
    "es": ("Español", "Spanish", TWO),
    "pt": ("Português", "Portuguese (Portugal)", TWO),
    "pt_BR": ("Português (Brasil)", "Brazilian Portuguese", FRENCH),
    "nl": ("Nederlands", "Dutch", TWO),
    "pl": ("Polski", "Polish",
           "nplurals=3; plural=(n==1 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);"),
    "ru": ("Русский", "Russian", SLAVIC),
    "uk": ("Українська", "Ukrainian", SLAVIC),
    "sr": ("Српски", "Serbian", SLAVIC),
    "hr": ("Hrvatski", "Croatian", SLAVIC),
    "cs": ("Čeština", "Czech", CZECH),
    "sk": ("Slovenčina", "Slovak", CZECH),
    "sl": ("Slovenščina", "Slovenian", "nplurals=4; plural=(n%100==1 ? 0 : n%100==2 ? 1 : n%100==3 || n%100==4 ? 2 : 3);"),
    "hu": ("Magyar", "Hungarian", TWO),
    "ro": ("Română", "Romanian", "nplurals=3; plural=(n==1 ? 0 : (n==0 || (n%100 > 0 && n%100 < 20)) ? 1 : 2);"),
    "bg": ("Български", "Bulgarian", TWO),
    "el": ("Ελληνικά", "Greek", TWO),
    "sq": ("Shqip", "Albanian", TWO),
    "sv": ("Svenska", "Swedish", TWO),
    "da": ("Dansk", "Danish", TWO),
    "nb": ("Norsk bokmål", "Norwegian Bokmål", TWO),
    "fi": ("Suomi", "Finnish", TWO),
    "et": ("Eesti", "Estonian", TWO),
    "lt": ("Lietuvių", "Lithuanian",
           "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && (n%100<10 || n%100>=20) ? 1 : 2);"),
    "lv": ("Latviešu", "Latvian", "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n != 0 ? 1 : 2);"),
    "tr": ("Türkçe", "Turkish", TWO),
    "ca": ("Català", "Catalan", TWO),
    "ja": ("日本語", "Japanese", ONE),
    "ko": ("한국어", "Korean", ONE),
    "zh_CN": ("简体中文", "Simplified Chinese", ONE),
    "zh_TW": ("繁體中文", "Traditional Chinese", ONE),
    "id": ("Bahasa Indonesia", "Indonesian", ONE),
    "vi": ("Tiếng Việt", "Vietnamese", ONE),
    "th": ("ไทย", "Thai", ONE),
    "ar": ("العربية", "Arabic",
           "nplurals=6; plural=(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : n%100>=11 ? 4 : 5);"),
    "he": ("עברית", "Hebrew", TWO),
    "fa": ("فارسی", "Persian", FRENCH),
    "hi": ("हिन्दी", "Hindi", FRENCH),
}


class Problem(Exception):
    """kind: a short word the app turns into a sentence of its own; the text is the detail."""

    def __init__(self, kind, detail=""):
        super().__init__(detail or kind)
        self.kind, self.detail = kind, detail


class Busy(Problem):
    """The service is overloaded: another model may answer."""


# ----------------------------------------------------------------------- texts

def forms_of(code):
    return int(re.search(r"nplurals=(\d)", LANGUAGES[code][2])[1])


@functools.lru_cache(maxsize=None)  # noqa: UP033 - Python 3.8
def examples(code):
    """For each plural form, some numbers that use it: an AI understands them better than the rule."""
    rule = gettext.c2py(re.search(r"plural=(.*);", LANGUAGES[code][2])[1])
    return [", ".join(str(n) for n in range(201) if int(rule(n)) == form).split(", ")[:4] for form in range(forms_of(code))]


def marks(text):
    """What a translation must keep: %1, %s, %(name)s, {name}, <b>, and the line breaks."""
    return sorted(re.findall(r"%\d|%\(\w+\)[sd]|%[sd]|\{[^{}]*\}|</?\w+[^<>]*>|\n", text))


def good(entry, values, code):
    """The right number of forms, none empty, the same marks as in English.
    A form for one number only ("one job") may leave out %1 or {n}."""
    if not isinstance(values, list) or not all(isinstance(x, str) and x.strip() for x in values):
        return False
    wanted = marks(entry["text"])
    if not entry.get("plural"):
        return len(values) == 1 and marks(values[0]) == wanted
    groups = examples(code)
    return len(values) == len(groups) and all(
        marks(x) == wanted or (len(group) == 1 and marks(x) == [y for y in wanted if y not in ("%1", "{n}")]) for x, group in zip(values, groups))


def write(path, data):
    """Never leaves half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".languages-")
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    os.chmod(name, 0o644)
    os.replace(name, path)


def load(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def base(windows, variable, folder):
    if os.name == "nt":
        return Path(os.environ.get(windows) or Path.home())
    return Path(os.environ.get(variable) or Path.home() / folder)


class App:
    """The languages of one app. folder = the one with index.json."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.index = load(self.folder / "index.json")
        self.slug = self.index.get("slug", "")
        if not re.fullmatch(r"[a-z0-9-]+", self.slug):
            raise Problem("broken", str(folder))
        self.entries = load(self.folder / "en.json").get("texts", [])
        self.known = {x["text"]: x for x in self.entries}
        self.data = base("LOCALAPPDATA", "XDG_DATA_HOME", ".local/share") / self.slug / "languages"

    def clean(self, data, code):
        """Only the texts of this app, and only if they are sound: a file can come from anywhere."""
        texts = data.get("texts")
        return {k: v for k, v in (texts if isinstance(texts, dict) else {}).items()
                if k in self.known and good(self.known[k], v, code)}

    def read(self, where, code):
        folder = self.folder if where == "inside" else self.data / where
        data = load(folder / f"{code}.json")
        revision = data.get("revision")
        return (revision if isinstance(revision, int) else 0), self.clean(data, code)

    def codes(self, where):
        folder = self.folder if where == "inside" else self.data / where
        return sorted(x.stem for x in folder.glob("*.json") if x.stem in LANGUAGES and x.stem != "en")

    def texts(self, code):
        """All the texts of a language, each from the best source."""
        inside, downloaded = self.read("inside", code), self.read("downloaded", code)
        old, new = sorted((inside, downloaded), key=lambda x: x[0])
        return {**self.read("user", code)[1], **old[1], **new[1]}

    def missing(self, code):
        done = self.texts(code)
        return [x for x in self.entries if x["text"] not in done]

    def state(self):
        """What changes with respect to the languages inside the app."""
        extra = {}
        for code in sorted({*self.codes("downloaded"), *self.codes("user")}):
            inside = self.read("inside", code)[1]
            different = {k: v for k, v in self.texts(code).items() if inside.get(k) != v}
            if different:
                extra[code] = different
        official = {*self.codes("inside"), *self.codes("downloaded")}
        user = [x for x in self.codes("user") if x not in official]
        return {"extra": extra, "names": {x: LANGUAGES[x][0] for x in extra}, "user": user,
                "missing": {x: len(self.missing(x)) for x in user},
                "others": {x: LANGUAGES[x][0] for x in LANGUAGES if x != "en" and x not in official and x not in user},
                "services": [{"id": k, "name": v[0], "model": known_models().get(k, v[2]), "page": v[3], "key": k in known_models()}
                             for k, v in PROVIDERS.items()]}

    # ------------------------------------------------------------- downloads

    def fetch(self, name, repositories):
        """A file of the app from GitHub, as (repository, data). Private repositories need the gh command, already signed in."""
        for repository in repositories:
            text = from_github(repository, f"{self.index.get('path', 'languages')}/{name}")
            try:
                data = json.loads(text) if text else None
            except ValueError:
                data = None
            if isinstance(data, dict):
                return repository, data
        return None, None

    def update(self, now=False):
        stamp = self.data / "checked"
        if not now and stamp.is_file() and 0 <= time.time() - stamp.stat().st_mtime < DAY:
            return {"checked": False, "changed": []}
        self.data.mkdir(parents=True, exist_ok=True)
        stamp.touch()
        repository, index = self.fetch("index.json", self.index.get("repositories", []))
        if index is None:
            raise Problem("unreachable")
        changed, found = [], index.get("languages")
        for code, revision in (found if isinstance(found, dict) else {}).items():
            if code not in LANGUAGES or code == "en" or not isinstance(revision, int):
                continue
            if revision <= max(self.read("inside", code)[0], self.read("downloaded", code)[0]):
                continue
            _repository, data = self.fetch(f"{code}.json", [repository])
            texts = self.clean(data or {}, code)
            if texts:
                write(self.data / "downloaded" / f"{code}.json", {"language": code, "revision": revision, "texts": texts})
                changed.append(code)
        return {"checked": True, "changed": changed}

    # ------------------------------------------------------ languages of the user

    def add(self, code, service, model="", key=None):
        if code not in LANGUAGES or code == "en" or service not in PROVIDERS:
            raise Problem("language", code)
        key = key or read_key(service)
        if not key:
            raise Problem("no-key", service)
        path = self.data / "user" / f"{code}.json"
        done = self.read("user", code)[1]
        for texts in translate(self.index, code, self.missing(code), service, key, model or known_models().get(service, "")):
            done.update(texts)
            if done:  # what is done stays, even if the next part fails
                write(path, {"app": self.slug, "language": code, "revision": 0, "texts": done})
        return {"missing": len(self.missing(code))}

    def remove(self, code):
        if code in self.codes("user"):
            (self.data / "user" / f"{code}.json").unlink()
        return {}

    def export(self, code, target):
        if code not in self.codes("user"):
            raise Problem("language", code)
        path = Path(unquote(urlparse(target).path) if target.startswith("file:") else target).expanduser()
        write(path, load(self.data / "user" / f"{code}.json"))
        return {}


class Texts:
    """For the apps in Python:  T = Texts(folder); _ = T.tr;  T.choose("de") or T.choose() for the language of the system."""

    def __init__(self, folder, code=None):
        self.app = App(folder)
        self.choose(code)

    def available(self):
        app = self.app
        codes = {"en", *app.codes("inside"), *app.codes("downloaded"), *app.codes("user")}
        return {x: LANGUAGES[x][0] for x in LANGUAGES if x in codes}

    def choose(self, code=None):
        self.code = code if code in self.available() else system_language(self.available())
        self.texts = {} if self.code == "en" else self.app.texts(self.code)
        self.rule = gettext.c2py(re.search(r"plural=(.*);", LANGUAGES[self.code][2])[1])
        return self.code

    def tr(self, text):
        found = self.texts.get(text)
        return found[0] if found else text

    def ntr(self, one, many, count):
        found = self.texts.get(one)
        return found[self.rule(abs(int(count)))] if found else (one if count == 1 else many)


def match(name, codes):
    """'it_IT.UTF-8' or 'it-IT' among the codes, or None."""
    name = re.split(r"[.@]", name.replace("-", "_"))[0]
    parts = name.split("_")
    if parts[0] == "zh":
        name = "zh_TW" if {"TW", "HK", "MO", "Hant"} & set(parts) else "zh_CN"
    if parts[0] in ("no", "nn"):
        name = "nb"
    if name in codes:
        return name
    near = parts[0], {"pt": "pt" if "pt" in codes else "pt_BR"}.get(parts[0])
    return next((x for x in near if x in codes), None)


def system_language(codes):
    """The first language of the system that the app has."""
    names = [x for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG") for x in (os.environ.get(v) or "").split(":")]
    if os.name == "nt":
        import ctypes
        import locale
        names.append(locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), ""))  # type: ignore[attr-defined]
    for name in names:
        if name and name not in ("C", "POSIX", "C.UTF-8"):
            found = match(name, codes)
            if found:
                return found
    return "en"


# ---------------------------------------------------------------------- GitHub

def from_github(repository, path):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository) or ".." in path:
        return ""
    if shutil.which("gh"):
        try:
            answer = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw+json", f"repos/{repository}/contents/{path}"],
                                    capture_output=True, timeout=30, check=False, stdin=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if answer.returncode == 0:
                return answer.stdout.decode("utf-8", "replace") if len(answer.stdout) <= BIGGEST else ""
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        with urllib.request.urlopen(f"https://raw.githubusercontent.com/{repository}/HEAD/{path}", timeout=20) as answer:
            data = answer.read(BIGGEST + 1)
    except OSError:
        return ""
    return data.decode("utf-8", "replace") if len(data) <= BIGGEST else ""


# ------------------------------------------------------------------------ keys
# In the keyring of the desktop, one for all the apps of Eraser-025. Here only which services have one, and their model.

def keys_file():
    return base("APPDATA", "XDG_CONFIG_HOME", ".config") / "eraser-apps-ai" / "services.json"


def known_models():
    return {k: v.get("model", "") for k, v in load(keys_file()).items() if k in PROVIDERS and isinstance(v, dict)}


def keyring(*command, text=None):
    try:
        return subprocess.run(["secret-tool", *command], input=text, capture_output=True, text=True, timeout=120, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def keep(services):
    path = keys_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".services-")  # readable only by the user
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        json.dump(services, file, indent=1)
    os.replace(name, path)


def save_key(service, key, model=""):
    services = load(keys_file())
    entry = {"model": model or PROVIDERS[service][2], "keyring": True}
    if keyring("store", f"--label=Eraser-025 apps: {PROVIDERS[service][0]}", "application", "eraser-025", "service", service, text=key) is None:
        entry = {**entry, "keyring": False, "key": key}  # no keyring here: a file only the user can read
    services[service] = entry
    keep(services)
    return {"keyring": entry["keyring"]}


def read_key(service):
    entry = load(keys_file()).get(service)
    if not isinstance(entry, dict):
        return ""
    if not entry.get("keyring"):
        return entry.get("key", "")
    return (keyring("lookup", "application", "eraser-025", "service", service) or "").strip()


def forget_key(service):
    services = load(keys_file())
    if services.pop(service, {}).get("keyring"):
        keyring("clear", "application", "eraser-025", "service", service)
    keep(services)
    return {}


def ask_key(service, title, text):
    """The key goes from the window to the keyring: it never appears among the running commands."""
    if service not in PROVIDERS:
        raise Problem("language", service)
    try:
        answer = subprocess.run(["kdialog", "--title", title, "--password", text], capture_output=True, text=True, check=False)
    except OSError as error:
        raise Problem("no-window", "kdialog") from error
    key = answer.stdout.strip()
    return {"saved": True, **save_key(service, key)} if answer.returncode == 0 and key else {"saved": False}


# -------------------------------------------------------------------------- AI

def post(url, body, headers, name):
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "translate-tool", **headers})
    for wait in (3, 10, 0):
        try:
            with urllib.request.urlopen(request, timeout=180) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            text = error.read().decode(errors="replace")
            if error.code in (500, 502, 503, 504, 529):
                if wait:
                    time.sleep(wait)
                    continue
                raise Busy("busy", name) from error
            pause = re.search(r"(?:retry|try again) in (\d+)(?:\.\d+)?s", text)
            if error.code == 429 and pause and int(pause[1]) <= 60 and wait:  # the limit per minute
                time.sleep(int(pause[1]) + 2)
                continue
            kind = {401: "bad-key", 403: "bad-key", 402: "no-credit", 404: "bad-model", 429: "limit", 456: "limit"}.get(error.code, "refused")
            if error.code == 400 and "API key" in text:
                kind = "bad-key"
            raise Problem(kind, f"{name}, HTTP {error.code}: {text[:250]}") from error
        except (OSError, ValueError) as error:
            if not wait:
                raise Problem("unreachable", f"{name}: {error}") from error
            time.sleep(wait)
    raise Problem("unreachable", name)


def ask(service, key, model, prompt):
    """One question to an AI, one answer. The apps use it for their other AI jobs too."""
    name, address, suggested, _page = PROVIDERS[service]
    model = model or suggested
    if not model:
        raise Problem("bad-model", name)
    if service == "gemini":
        body = {"model": model, "input": prompt, "generation_config": {"temperature": 0.2}}
        try:
            data = post(f"{address}/interactions", body, {"x-goog-api-key": key}, name)
        except Busy:
            if model == GEMINI_SPARE:
                raise
            data = post(f"{address}/interactions", {**body, "model": GEMINI_SPARE}, {"x-goog-api-key": key}, name)
        return "".join(part.get("text", "") for step in data.get("steps", []) if step.get("type") == "model_output"
                       for part in step.get("content", []) if part.get("type", "text") == "text")
    data = post(f"{address}/chat/completions", {"model": model, "temperature": 0.2, "messages": [{"role": "user", "content": prompt}]},
                {"Authorization": f"Bearer {key}"}, name)
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as error:
        raise Problem("unreadable", name) from error


def prompt_for(app, code, entries):
    texts = {str(i): {"text": x["text"], **{k: x[k] for k in ("where", "note", "plural") if x.get(k)},
                      **({"forms": forms_of(code)} if x.get("plural") else {})} for i, x in enumerate(entries)}
    return f"""Translate the interface of "{app.get("name", "")}": {app.get("about", "")}
From English to: {LANGUAGES[code][1]} (code {code}).

Rules:
- Use the terms the desktop (KDE Plasma, Windows) itself uses in that language. Short, natural, friendly texts: buttons, labels, menus.
- Keep %1, %2, %s, {{name}}, <tags>, line breaks, final colons and "…" as they are.
- Never translate these names: {", ".join(app.get("names", []))}.
- "where" is the file a text comes from, "note" explains it: context only.
- A text with "plural" needs a list with exactly {forms_of(code)} strings, one for each group of numbers, even if two are the same:
  {"; ".join(f"string {i + 1} for {', '.join(x)}…" for i, x in enumerate(examples(code)))}.
  Each string must contain the same %1 and %2; only a string for a single number may leave out %1 or {{n}}.
- Answer only with a JSON object: the same numbers as keys, the translation itself as value, a plain string (or the list).
  Example: {{"0": "first translation", "1": ["one form", "another form"]}}

{json.dumps(texts, ensure_ascii=False, indent=1)}"""


def answer_json(text):
    try:
        value = json.loads(text[text.find("{"):text.rfind("}") + 1])
    except ValueError as error:
        raise Problem("unreadable") from error
    if not isinstance(value, dict):
        raise Problem("unreadable")
    return value


def forms(value, count):
    """The strings of one answer. Some models copy the shape of the question: {"text": ..., "plural": ...}."""
    if isinstance(value, dict):
        lists = [x for x in value.values() if isinstance(x, list)]
        value = lists[0] if lists else [value.get("text"), value.get("plural")][:count]
    return [value] if isinstance(value, str) else value


def with_deepl(key, code, entries):
    """DeepL knows no plural rules: only for the languages with one or two forms."""
    entries = [x for x in entries if not x.get("plural") or forms_of(code) <= 2]
    texts, counts = [], []
    for entry in entries:
        english = [entry["text"], entry["plural"]][-forms_of(code):] if entry.get("plural") else [entry["text"]]
        counts.append(len(english))
        for form in english:
            safe = form.replace("&", "&amp;").replace("<", "&lt;")
            texts.append(re.sub(r"(%\d|%\(\w+\)[sd]|%[sd]|\{[^{}]*\})", r"<x>\1</x>", safe))
    target = {"pt": "PT-PT", "pt_BR": "PT-BR", "zh_CN": "ZH-HANS", "zh_TW": "ZH-HANT"}.get(code, code.upper())
    address = "https://api-free.deepl.com/v2" if key.endswith(":fx") else "https://api.deepl.com/v2"
    done = []
    for start in range(0, len(texts), 50):
        data = post(f"{address}/translate", {"text": texts[start:start + 50], "source_lang": "EN", "target_lang": target,
                                             "tag_handling": "xml", "ignore_tags": ["x"], "preserve_formatting": True,
                                             "context": "Labels and menus of a desktop app"},
                    {"Authorization": f"DeepL-Auth-Key {key}"}, "DeepL")
        done += [re.sub(r"</?x>", "", x["text"]).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&") for x in data["translations"]]
    return {x["text"]: [done.pop(0) for _ in range(count)] for x, count in zip(entries, counts)}


def translate(app, code, entries, service, key, model="", again=True):
    """Yields {text: forms}, a part at a time. A part with an unreadable answer is tried again in two halves."""
    if service == "deepl":
        yield with_deepl(key, code, entries)
        return
    for start in range(0, len(entries), BATCH):
        part = entries[start:start + BATCH]
        try:
            answer = answer_json(ask(service, key, model, prompt_for(app, code, part)))
        except Problem as problem:
            if problem.kind != "unreadable" or not again:
                raise
            half = (len(part) + 1) // 2
            for piece in (part[:half], part[half:]):
                if piece:
                    yield from translate(app, code, piece, service, key, model, again=False)
            continue
        found = {x["text"]: forms(answer.get(str(i)), forms_of(code) if x.get("plural") else 1) for i, x in enumerate(part)}
        yield {x["text"]: found[x["text"]] for x in part if good(x, found[x["text"]], code)}


# --------------------------------------------------------------------- command

def main(args, folder=None):
    command, *rest = args or [""]
    try:
        app = App(folder or Path(__file__).resolve().parent.parent / "languages")
        if command == "state" and not rest:
            answer = app.state()
        elif command == "update" and rest in ([], ["--now"]):
            answer = app.update(now=bool(rest))
        elif command == "add" and len(rest) in (2, 3):
            answer = app.add(*rest)
        elif command == "remove" and len(rest) == 1:
            answer = app.remove(rest[0])
        elif command == "export" and len(rest) == 2:
            answer = app.export(*rest)
        elif command == "ask-key" and len(rest) == 3:
            answer = ask_key(*rest)
        elif command == "forget-key" and len(rest) == 1:
            answer = forget_key(rest[0])
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except Problem as problem:
        answer = {"error": problem.kind, "detail": problem.detail}
    except OSError as error:
        answer = {"error": "disk", "detail": str(error)}
    print(json.dumps(answer, ensure_ascii=False))
    return 1 if "error" in answer else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
