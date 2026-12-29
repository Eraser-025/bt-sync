# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""Update bt-sync from GitHub: "Check for updates" in the tray app and
"bt-sync-gui --check-update / --update" in a terminal.

Runs as the normal user, never as root: the only privileged step is the
installation itself, through pkexec (system password dialog) or sudo.

- .deb / .rpm package: the latest GitHub Release is compared with the
  installed version; the package is downloaded, checked against the
  SHA256SUMS file of the same release, then installed with apt-get, dnf
  or zypper.
- From source (/usr/local, installed by bt-sync-update): the git clone in
  ~/.local/src/bt-sync is compared with GitHub (git fetch); the update runs
  bt-sync-update from that clone.
- Other installations (AUR, Fedora Atomic, by hand, source tree) can only be
  checked: the user is told how to update.
"""
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from . import PROJECT_URL, __version__
from .base import Errore
from .i18n import _

REPO = "Eraser-025/bt-sync"
API = "https://api.github.com/repos/{}/releases/latest".format(REPO)
RELEASES_URL = PROJECT_URL + "/releases/latest"
COMMITS_URL = PROJECT_URL + "/commits/main"
TIMEOUT = 20
MAX_NOTES = 30

_PKG = Path(__file__).resolve().parent
PREFIX = _PKG.parents[2] if len(_PKG.parents) > 2 else _PKG   # <prefix>/lib/bt-sync/btsync
HOME = Path.home()
STAMP = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local" / "state") \
    / "bt-sync-installed-commit"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or HOME / ".cache") / "bt-sync"

INSTALLABLE = ("deb", "rpm", "source")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


class UpdateError(Errore):
    """A failure to show to the user as it is (already translated)."""


# ---------------------------------------------------------------- versions
def parse_version(text):
    """'v1.0.12' -> (1, 0, 12); non-numeric parts count as 0."""
    out = []
    for part in text.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out)


def is_newer(latest, installed):
    return parse_version(latest) > parse_version(installed)


def notes_lines(body):
    """Bullet lines of release notes, without the bullet."""
    lines = [ln.strip()[1:].strip() for ln in (body or "").splitlines()
             if ln.strip().startswith(("-", "*"))]
    return lines[:MAX_NOTES]


# ------------------------------------------------------- how it is installed
def source_clone():
    """The git clone that bt-sync-update installs from, if there is one."""
    for cand in (os.environ.get("BT_SYNC_SRC"), HOME / ".local" / "src" / "bt-sync"):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    return None


def _owns(cmd):
    if not shutil.which(cmd[0]):
        return False
    try:
        return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=TIMEOUT).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def install_method():
    """'deb', 'rpm', 'source' (bt-sync-update), 'arch', 'ostree', 'dev'
    (running from a source tree) or 'manual'."""
    if (_PKG.parent / ".git").exists() or not (_PKG.parent.name == "bt-sync"
                                                and _PKG.parent.parent.name == "lib"):
        return "dev"
    if PREFIX == Path("/usr/local"):
        return "source" if source_clone() else "manual"
    launcher = str(PREFIX / "bin" / "bt-sync-gui")
    if _owns(["dpkg-query", "-S", launcher]):
        return "deb"
    if Path("/run/ostree-booted").exists():
        return "ostree"
    if _owns(["rpm", "-qf", launcher]):
        return "rpm"
    if _owns(["pacman", "-Qo", launcher]):
        return "arch"
    return "manual"


def how_to_update(method):
    """What the user must do when the app cannot install the update itself."""
    if method == "dev":
        return _("bt-sync runs from a source tree: update it with git pull.")
    if method == "arch":
        return _("Update it with your AUR helper (for example: yay -Syu bt-sync).")
    if method == "ostree":
        return _("Download the new .rpm from GitHub and install it with "
                 "'sudo rpm-ostree install --apply-live ./bt-sync-*.noarch.rpm'.")
    return _("Download the new version from GitHub and install it.")


# --------------------------------------------------------------- GitHub
def latest_release():
    """{"version", "url", "notes", "assets": {name: download url}}."""
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "bt-sync-updater"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.load(resp)
        return {"version": data["tag_name"].lstrip("vV"),
                "url": data.get("html_url") or RELEASES_URL,
                "notes": notes_lines(data.get("body")),
                "assets": {a["name"]: a["browser_download_url"]
                           for a in data.get("assets", [])}}
    except urllib.error.HTTPError as e:
        if e.code == 404:    # the repository has no published release
            raise UpdateError(_("No version of bt-sync has been published on GitHub yet."))
        raise UpdateError(_("GitHub answered with error {code}.").format(code=e.code))
    except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
        raise UpdateError(_("Cannot reach GitHub: {error}").format(error=e))


def _git(clone, *args, timeout=60):
    try:
        return subprocess.run(["git", "-C", str(clone)] + list(args), capture_output=True,
                              text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise UpdateError(_("GitHub did not answer in time."))
    except OSError as e:
        raise UpdateError(_("Cannot run git: {error}").format(error=e))


def _check_source(clone):
    r = _git(clone, "fetch", "--quiet", "origin", "main")
    if r.returncode != 0:
        raise UpdateError(_("Cannot reach GitHub: {error}").format(
            error=r.stderr.strip()[-300:] or r.returncode))
    remote = _git(clone, "rev-parse", "origin/main").stdout.strip()
    try:
        installed = STAMP.read_text().strip()
    except OSError:
        installed = ""
    if not installed or _git(clone, "cat-file", "-e", installed).returncode != 0:
        installed = _git(clone, "rev-parse", "HEAD").stdout.strip()
    log = _git(clone, "log", "--oneline", "--no-decorate", installed + ".." + remote)
    commits = log.stdout.splitlines()
    init = _git(clone, "show", "origin/main:btsync/__init__.py").stdout
    m = re.search(r'__version__\s*=\s*"([^"]+)"', init)
    return {"latest": m.group(1) if m else __version__, "available": bool(commits),
            "url": COMMITS_URL, "notes": [c.split(" ", 1)[-1] for c in commits][:MAX_NOTES]}


def check():
    """{"installed", "latest", "available", "method", "can_install", "url",
    "notes": [lines], "hint"}."""
    method = install_method()
    clone = source_clone() if method == "source" else None
    if clone:
        info = _check_source(clone)
    else:
        rel = latest_release()
        info = {"latest": rel["version"], "available": is_newer(rel["version"], __version__),
                "url": rel["url"], "notes": rel["notes"]}
    info.update(installed=__version__, method=method, can_install=method in INSTALLABLE,
                hint="" if method in INSTALLABLE else how_to_update(method))
    return info


# ------------------------------------------------------------ installing
def asset_pattern(method, version):
    if method == "deb":
        return "bt-sync_{}-*_all.deb".format(version)
    if method == "rpm":
        return "bt-sync-{}-*.noarch.rpm".format(version)
    raise UpdateError(how_to_update(method))


def pick_asset(assets, pattern):
    found = sorted(n for n in assets if fnmatch.fnmatch(n, pattern))
    if len(found) != 1:
        raise UpdateError(_("The latest release has no package for this system."))
    return found[0]


def verify(package, sums):
    """The package must be listed in SHA256SUMS with the same hash."""
    expected = None
    for line in sums.read_text(errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == package.name:
            expected = parts[0].lower()
    if expected is None:
        raise UpdateError(_("{name} is not listed in SHA256SUMS: update cancelled.")
                          .format(name=package.name))
    digest = hashlib.sha256()
    with open(package, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise UpdateError(_("The downloaded package has the wrong checksum: "
                            "update cancelled."))


def _elevate(graphical):
    if graphical and shutil.which("pkexec"):
        return ["pkexec"]
    if shutil.which("sudo"):
        return ["sudo"]
    raise UpdateError(_("pkexec or sudo is needed to install the update."))


def install_command(method, package, graphical):
    if method == "deb":
        return _elevate(graphical) + ["apt-get", "install", "-y", str(package)]
    for tool, args in (("dnf", ["install", "-y"]),
                       ("zypper", ["--non-interactive", "install",
                                   "--allow-unsigned-rpm"])):
        if shutil.which(tool):
            return _elevate(graphical) + [tool] + args + [str(package)]
    return _elevate(graphical) + ["rpm", "-U", str(package)]


def _run_install(cmd, graphical, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        out = ANSI.sub("", (r.stderr or "") + (r.stdout or "")).strip()
        # pkexec: 126 = password dialog closed, 127 = not authorized
        if graphical and r.returncode in (126, 127):
            raise UpdateError(_("Update cancelled: the administrator password was "
                                "not entered."))
        raise UpdateError(_("The update failed (code {code}):").format(code=r.returncode)
                          + "\n" + out[-1200:])
    return r


def _download(url, dest):
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp, open(dest, "wb") as out:
            shutil.copyfileobj(resp, out)
    except (urllib.error.URLError, OSError) as e:
        raise UpdateError(_("Download failed: {error}").format(error=e))


def _update_package(method, rel, graphical):
    name = pick_asset(rel["assets"], asset_pattern(method, rel["version"]))
    if "SHA256SUMS" not in rel["assets"]:
        raise UpdateError(_("The latest release has no SHA256SUMS file: download it "
                            "from GitHub and install it by hand."))
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="update-", dir=str(CACHE)) as tmp:
        folder = Path(tmp)
        package = folder / name
        _download(rel["assets"][name], package)
        _download(rel["assets"]["SHA256SUMS"], folder / "SHA256SUMS")
        verify(package, folder / "SHA256SUMS")
        os.chmod(folder, 0o755)    # apt runs its download step as the _apt user
        os.chmod(package, 0o644)
        _run_install(install_command(method, package, graphical), graphical)


def _update_source(clone, graphical):
    # Pull first: an older clone may not have bt-sync-update yet.
    r = _git(clone, "pull", "--ff-only", "--quiet", timeout=300)
    if r.returncode != 0:
        raise UpdateError(_("The update failed (code {code}):").format(code=r.returncode)
                          + "\n" + r.stderr.strip()[-1200:])
    script = clone / "bt-sync-update"
    if not script.is_file():
        raise UpdateError(_("bt-sync-update is missing in {path}.").format(path=clone))
    env = dict(os.environ, BT_SYNC_SRC=str(clone))
    args = ["sh", str(script)] + (["--graphical"] if graphical else [])
    try:
        return _run_install(args, graphical, env=env, timeout=900).stdout
    except subprocess.TimeoutExpired:
        raise UpdateError(_("The update did not finish in 15 minutes."))


def update(graphical=False):
    """Download and install the latest version. Returns {"updated", "latest"}."""
    info = check()
    if not info["can_install"]:
        raise UpdateError(info["hint"])
    if not info["available"]:
        return {"updated": False, "latest": info["latest"]}
    if info["method"] == "source":
        _update_source(source_clone(), graphical)
    else:
        rel = latest_release()
        _update_package(info["method"], rel, graphical)
    return {"updated": True, "latest": info["latest"]}


# ------------------------------------------------------------- terminal
def main(argv):
    """bt-sync-gui --check-update [--json] | --update [--yes]"""
    from . import i18n
    i18n.set_language(None)
    try:
        info = check()
        if "--json" in argv and "--update" not in argv:
            print(json.dumps(info, indent=1))
            return 0
        if not info["available"]:
            print(_("bt-sync is up to date (version {version}).").format(
                version=info["installed"]))
            return 0
        print(_("bt-sync {latest} is available (installed: {installed}).").format(**info))
        for line in info["notes"]:
            print("  • " + line)
        if not info["can_install"]:
            print(info["hint"])
            return 0
        if "--update" not in argv:
            print(_("To install it: bt-sync-gui --update"))
            return 0
        if "--yes" not in argv:
            answer = input(_("Install it now? The administrator password is needed. [y/N] "))
            # TRANSLATORS: the one-letter answer "yes" to the [y/N] question above
            if answer.strip().lower() not in ("y", "yes", _("y")):
                return 0
        res = update(graphical=False)
        if res["updated"]:
            print(_("Updated to bt-sync {version}.").format(version=res["latest"]))
        return 0
    except UpdateError as e:
        print("bt-sync: {}".format(e), file=sys.stderr)
        return 1
