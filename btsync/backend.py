# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option)
# any later version. See the LICENSE file for details.
"""
bt-sync - keep Bluetooth pairing keys in sync between the systems installed on
a computer: Linux distributions (BlueZ) and Windows. This is the privileged
backend (runs as root).

commands:
  setup         enable the background scan (bt-sync-scan.timer/.path).
  scan          mount the other systems read-only, compare the keys and write
                /var/lib/bt-sync/state.json (device names and differences
                only, never the keys). Run periodically by bt-sync-scan.timer.
  systems       list the systems found on this computer.
  status        print the differences between two systems.
  apply         interactive sync from the terminal.
  export-keys   print a backup of the keys of the running Linux (JSON) on stdout.
  import-keys   restore a backup read from stdin into the running Linux.
  delete        delete the pairing of a device from a system.

A system is "linux" (the running one), "windows", or a name or id printed by
"bt-sync systems". By default the running Linux is compared with Windows or,
without Windows, with the first other Linux.
  apply-json    used by bt-sync-gui through pkexec (requests on stdin).
"""
import argparse
import configparser
import contextlib
import fcntl
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from . import __version__, os_name
from . import i18n
from .align import align_plan, requests
from .i18n import N_, _

CONFIG = Path("/etc/bt-sync.conf")
STATE_DIR = Path("/var/lib/bt-sync")
STATE = STATE_DIR / "state.json"
IGNORED = STATE_DIR / "ignored.json"      # used by the terminal mode only
BACKUPS = STATE_DIR / "backups"
RUN_DIR = Path("/run/bt-sync")
LOCK = RUN_DIR / "lock"
BT_DIR = Path("/var/lib/bluetooth")
MACHINE_ID = Path("/etc/machine-id")
HIVE_PATH = "Windows/System32/config/SYSTEM"
KEYFILE_FORMAT = "bt-sync-keys"
NEWER_THRESHOLD = 120       # seconds: closer timestamps give no suggestion

# BlueZ keeps the long term key of a Secure Connections pairing (an
# "Authenticated" value of 2, 3 or 4: a P-256 key, the same in both roles) as
# a peripheral key, written twice: "PeripheralLongTermKey" and the old name
# "SlaveLongTermKey".  The peripheral key of a legacy pairing is a different
# key from the one Windows keeps, so it is never used.
LTK_SECTION = "LongTermKey"
PERIPHERAL_LTK_SECTIONS = ("PeripheralLongTermKey", "SlaveLongTermKey")
P256_AUTH = ("2", "3", "4")
# Everything an LE pairing leaves in an info file
LE_SECTIONS = (LTK_SECTION,) + PERIPHERAL_LTK_SECTIONS + (
    "IdentityResolvingKey", "LocalSignatureKey", "RemoteSignatureKey")

REG_BINARY, REG_DWORD, REG_QWORD = 3, 4, 11
HEX12 = re.compile(r"^[0-9a-fA-F]{12}$")
HEX32 = re.compile(r"^[0-9A-F]{32}$")
MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
BACKUP_RE = re.compile(r"^(SYSTEM|bluetooth-(linux|[0-9a-f]{16}))\.(\d{8}-\d{6})(\.tar\.gz)?$")
# All the backups of one command carry the same mark, to undo them together.
OPERATION = f"{time.time():.0f}-{os.getpid()}"

FAST_STARTUP_HINT = N_(
    "This usually means Windows was hibernated or Fast Startup is enabled: in "
    "Windows run 'powercfg /h off' from an administrator prompt, then use "
    "Shut down (not Restart) before booting Linux.")

LINUX = os_name()


class BtSyncError(Exception):
    """An expected failure, with a translatable message for the user.

    The message is a list of (msgid, args) parts, so that it can be stored
    untranslated in the state file and translated later by the GUI."""

    def __init__(self, msgid, **args):
        super().__init__(msgid)
        self.parts = [(msgid, args)]

    def add(self, msgid, **args):
        self.parts.append((msgid, args))
        return self

    def join(self, *others):
        for e in others:
            self.parts += e.parts
        return self

    def __str__(self):
        return i18n.render(self.parts)

    def to_json(self):
        return [{"id": m, "args": a} for m, a in self.parts]


def problem(e):
    """Any exception as a BtSyncError, which can be shown and translated."""
    return e if isinstance(e, BtSyncError) else \
        BtSyncError(N_("unexpected error: {error}"), error=repr(e))


def warn(text):
    print(_("bt-sync: warning: {message}").format(message=text), file=sys.stderr)


# ------------------------------------------------------------------ helpers
def load_config():
    cfg = {"reverse_irk": False, "keep_backups": 5}
    cp = configparser.ConfigParser()
    try:
        cp.read(CONFIG)
        if cp.has_section("bt-sync"):
            s = cp["bt-sync"]
            cfg["reverse_irk"] = s.getboolean("reverse_irk", fallback=False)
            cfg["keep_backups"] = max(1, s.getint("keep_backups", fallback=5))
    except (configparser.Error, ValueError) as e:
        warn(_("ignoring invalid {path}: {error}").format(path=CONFIG, error=e))
    return cfg


CFG = load_config()


def fmt_mac(raw):
    raw = raw.upper()
    return ":".join(raw[i:i + 2] for i in range(0, 12, 2))


def raw_mac(mac):
    return mac.replace(":", "").lower()


def rev_hex(h):
    return bytes.fromhex(h)[::-1].hex().upper()


def clean_name(name, fallback):
    """Device names come from the devices themselves: no control characters
    (a newline would corrupt the BlueZ info file)."""
    name = "".join(c if c.isprintable() else " " for c in str(name)).strip()
    return name[:248] or fallback


def filetime_to_unix(ft):
    return (ft - 116444736000000000) / 1e7 if ft else None


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def require_root():
    if os.geteuid() != 0:
        raise BtSyncError(N_("this command must be run as root (try: sudo bt-sync ...)."))


def write_json_atomic(path, obj, mode=0o644):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj))
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def ensure_dirs():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(STATE_DIR, 0o755)
    # The backups hold the keys of the other systems: root only.
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    os.chmod(BACKUPS, 0o700)
    for f in BACKUPS.iterdir():
        os.chmod(f, 0o600)


@contextlib.contextmanager
def exclusive_lock(timeout=120):
    """Only one bt-sync operation at a time (they share the mount point)."""
    RUN_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(LOCK, "w") as f:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise BtSyncError(N_("another bt-sync operation is still running; "
                                         "try again in a minute.")) from None
                time.sleep(0.5)
        yield


def ci_find(base, rel):
    """Resolve a path case-insensitively."""
    cur = Path(base)
    for part in rel.split("/"):
        try:
            names = os.listdir(cur)
        except OSError:
            return None
        match = next((n for n in names if n.lower() == part.lower()), None)
        if match is None:
            return None
        cur = cur / match
    return cur


def is_rw(mp):
    r = run(["findmnt", "-no", "OPTIONS", str(mp)])
    return "rw" in r.stdout.strip().split(",")


# ------------------------------------------------------------- partitions
NTFS = ("ntfs", "ntfs3")
# Read-only options that also forbid replaying the journal, which would write to
# the disk: the owner of the file system may be hibernated. First one that works.
LINUX_FS = {
    "ext4": ("ext4", ["ro,noload"]),
    "ext3": ("ext4", ["ro,noload"]),
    "ext2": ("ext4", ["ro"]),
    "xfs": ("xfs", ["ro,norecovery"]),
    "f2fs": ("f2fs", ["ro,norecovery", "ro,disable_roll_forward"]),
    "btrfs": ("btrfs", ["ro,rescue=nologreplay", "ro,nologreplay"]),
}


def _flatten(devs):
    for d in devs:
        yield d
        yield from _flatten(d.get("children") or [])


def block_devices():
    """The partitions of this computer (with LVM and unlocked encrypted volumes)."""
    r = run(["lsblk", "-J", "-p", "-o", "PATH,FSTYPE,MOUNTPOINT,UUID,LABEL,RM"])
    if r.returncode != 0:
        raise BtSyncError(N_("lsblk failed: {error}"), error=r.stderr.strip())
    seen, devs = set(), []
    for d in _flatten(json.loads(r.stdout).get("blockdevices") or []):
        if d.get("path") not in seen:       # RAID members list their volume twice
            seen.add(d.get("path"))
            devs.append(d)
    return devs


class Mount:
    """One partition, mounted if it is not already, unmounted at the end.

    A btrfs file system is always mounted again from its top level, to see all
    the subvolumes and not only the one that is in use."""

    def __init__(self, part, rw=False):
        self.part, self.rw = part, rw
        self.fs = (part.get("fstype") or "").lower()
        self.point = RUN_DIR / ("win" if self.fs in NTFS else "linux")
        self.root = self.point
        self.default = ""           # btrfs: path of the default subvolume
        self.writable = False
        self._ours = False

    def __enter__(self):
        RUN_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.point.mkdir(exist_ok=True)
        if os.path.ismount(self.point):     # left over by an interrupted run
            self._umount()
        mp = self.part.get("mountpoint")
        if mp and self.fs != "btrfs":
            self.root = Path(mp)
        else:
            self._mount(bool(mp))
            self._ours = True
        self.writable = is_rw(self.root)
        return self

    def _mount(self, in_use):
        if self.fs in NTFS:
            tries = [(fs, mode) for mode in (["rw", "ro"] if self.rw else ["ro"])
                     for fs in ("ntfs3", "ntfs-3g")]
        else:
            fs, read_only = LINUX_FS[self.fs]
            if self.rw:
                tries = [(fs, "rw")]
            else:
                # the journal of a file system in use is not replayed anyway
                tries = ([(fs, "ro")] if in_use else []) + [(fs, o) for o in read_only]
        self._try(tries)
        if self.fs == "btrfs":
            r = run(["findmnt", "-no", "FSROOT", str(self.point)])
            self.default = r.stdout.strip().strip("/")
            if self.default:
                self._umount()
                self._try([(fs, o + ",subvolid=5") for fs, o in tries])

    def _try(self, tries):
        last = ""
        for fs, options in tries:
            r = run(["mount", "-t", fs, "-o", options + ",nosuid,nodev,noexec",
                     self.part["path"], str(self.point)])
            if r.returncode == 0:
                return
            last = r.stderr.strip() or f"mount -t {fs}: exit {r.returncode}"
        raise BtSyncError(N_("{partition} could not be mounted: {error}"),
                          partition=self.part["path"], error=last)

    def _umount(self):
        run(["sync", "-f", str(self.point)])
        if run(["umount", str(self.point)]).returncode != 0:
            run(["umount", "-l", str(self.point)])

    def __exit__(self, *_exc):
        if self._ours:
            self._umount()
        return False


# ------------------------------------------------------- Windows registry
class WinReg:
    def __init__(self, hive_path, write=False):
        try:
            import hivex  # late import: only needed here
        except ImportError:
            raise BtSyncError(N_("the Python bindings of hivex are missing: install "
                                 "'hivex' (Arch) or 'python3-hivex' (Debian, Ubuntu, "
                                 "Fedora, openSUSE).")) from None
        try:
            self.h = hivex.Hivex(str(hive_path), write=write)
        except Exception as e:
            raise BtSyncError(N_("cannot open the Windows registry {path}: {error}"),
                              path=str(hive_path), error=str(e)) from None
        root = self.h.root()
        sel = self._child(root, "Select")
        cur_v = self._val(sel, "Current") if sel else None
        if not cur_v:
            raise BtSyncError(N_("unexpected Windows registry layout "
                                 "(SYSTEM\\Select\\Current is missing)."))
        cur = int.from_bytes(cur_v[1][:4], "little")
        path = [f"ControlSet{cur:03d}", "Services", "BTHPORT", "Parameters"]
        node = root
        for i, part in enumerate(path):
            node = self._child(node, part)
            if node is None:
                raise BtSyncError(N_("Windows registry key not found: {key}. Has "
                                     "Bluetooth ever been used on this Windows install?"),
                                  key="SYSTEM\\" + "\\".join(path[:i + 1]))
        self.keys = self._child(node, "Keys")
        self.devices = self._child(node, "Devices")
        if self.keys is None:
            raise BtSyncError(N_("no Bluetooth pairing keys in the Windows registry "
                                 "(pair at least one device in Windows first)."))

    def _child(self, node, name):
        c = self.h.node_get_child(node, name)
        return c if c else None   # hivex returns None/0 when the child is missing

    def _val(self, node, name):
        try:
            v = self.h.node_get_value(node, name)
        except RuntimeError:    # hivex raises (errno 0) when the value is missing
            return None
        return self.h.value_value(v) if v else None

    def _time(self, node):
        """Last write time of a registry key (Unix time), if available."""
        try:
            return filetime_to_unix(self.h.node_timestamp(node))
        except Exception:
            return None

    def _name(self, rawmac):
        if self.devices is None:
            return None
        dn = self._child(self.devices, rawmac)
        if dn is None:
            return None
        v = self._val(dn, "Name")
        return v[1].rstrip(b"\0").decode("utf-8", "replace") if v else None

    def read_all(self):
        res = {}
        for ad in self.h.node_children(self.keys):
            adname = self.h.node_name(ad)
            if not HEX12.match(adname):
                continue
            devs = res.setdefault(fmt_mac(adname), {})

            def dev(rawname):
                mac = fmt_mac(rawname)
                return devs.setdefault(mac, {
                    "name": clean_name(self._name(rawname.lower()) or mac, mac),
                    "classic": None, "le": None, "times": {}})

            # BR/EDR keys are values of the adapter key: the best timestamp we
            # have is the last time any of them changed.
            ad_time = self._time(ad)
            for v in self.h.node_values(ad):
                name = self.h.value_key(v)
                if HEX12.match(name):
                    data = self.h.value_value(v)[1]
                    if len(data) == 16:
                        d = dev(name)
                        d["classic"] = data.hex().upper()
                        d["times"]["classic"] = ad_time
            for ch in self.h.node_children(ad):       # BLE keys: one subkey each
                name = self.h.node_name(ch)
                if not HEX12.match(name):
                    continue
                ltk = self._val(ch, "LTK")
                if not ltk or len(ltk[1]) != 16:
                    continue
                kl = self._val(ch, "KeyLength")
                ediv = self._val(ch, "EDIV")
                erand = self._val(ch, "ERand")
                irk = self._val(ch, "IRK")
                at = self._val(ch, "AddressType")
                first = int(name[:2], 16)
                if at is not None:
                    atype = "static" if int.from_bytes(at[1][:4], "little") else "public"
                else:
                    atype = "static" if (first & 0xC0) == 0xC0 else "public"
                irk_hex = irk[1].hex().upper() if irk and len(irk[1]) == 16 else None
                if irk_hex and CFG["reverse_irk"]:
                    irk_hex = rev_hex(irk_hex)
                d = dev(name)
                d["le"] = {
                    "ltk": ltk[1].hex().upper(),
                    "key_length": int.from_bytes(kl[1][:4], "little") if kl else 16,
                    "ediv": int.from_bytes(ediv[1][:4], "little") if ediv else 0,
                    "erand": int.from_bytes(erand[1][:8], "little") if erand else 0,
                    "irk": irk_hex,
                    "addr_type": atype,
                }
                d["times"]["le"] = self._time(ch)
        return res

    # ---- writing
    def _adapter(self, adapter):
        ad = self._child(self.keys, raw_mac(adapter))
        if ad is None:
            raise BtSyncError(N_("Bluetooth adapter {adapter} is not in the Windows "
                                 "registry."), adapter=adapter)
        return ad

    def write_classic(self, adapter, mac, key_hex):
        ad = self._adapter(adapter)
        self.h.node_set_value(ad, {"key": raw_mac(mac), "t": REG_BINARY,
                                   "value": bytes.fromhex(key_hex)})

    def write_le(self, adapter, mac, le):
        ad = self._adapter(adapter)
        node = self._child(ad, raw_mac(mac)) or self.h.node_add_child(ad, raw_mac(mac))
        sv = self.h.node_set_value
        sv(node, {"key": "LTK", "t": REG_BINARY, "value": bytes.fromhex(le["ltk"])})
        sv(node, {"key": "KeyLength", "t": REG_DWORD,
                  "value": int(le["key_length"]).to_bytes(4, "little")})
        sv(node, {"key": "ERand", "t": REG_QWORD,
                  "value": int(le["erand"]).to_bytes(8, "little")})
        sv(node, {"key": "EDIV", "t": REG_DWORD,
                  "value": int(le["ediv"]).to_bytes(4, "little")})
        sv(node, {"key": "AddressType", "t": REG_DWORD,
                  "value": (1 if le["addr_type"] == "static" else 0).to_bytes(4, "little")})
        if le.get("irk"):
            irk = rev_hex(le["irk"]) if CFG["reverse_irk"] else le["irk"]
            sv(node, {"key": "IRK", "t": REG_BINARY, "value": bytes.fromhex(irk)})

    def delete_device(self, adapter, mac):
        """Delete the Classic key (a value of the adapter key) and the LE key
        (a subkey) of a device. Returns True if something was deleted."""
        ad = self._adapter(adapter)
        raw = raw_mac(mac)
        found = False
        child = self._child(ad, raw)
        if child is not None:
            self.h.node_delete_child(child)
            found = True
        keep = []
        for v in self.h.node_values(ad):
            key = self.h.value_key(v)
            if key.lower() == raw:
                found = True
                continue
            t, data = self.h.value_value(v)
            keep.append({"key": key, "t": t, "value": data})
        if found:
            self.h.node_set_values(ad, keep)
        return found

    def raw_device(self, adapter, mac):
        """What the registry holds for a device, to put it back as it was:
        (Classic value or None, values of the LE subkey or None)."""
        ad, raw = self._adapter(adapter), raw_mac(mac)

        def values(node):
            return [dict(zip(("key", "t", "value"),
                             (self.h.value_key(v),) + tuple(self.h.value_value(v))))
                    for v in self.h.node_values(node)]
        classic = next((v for v in values(ad) if v["key"].lower() == raw), None)
        child = self._child(ad, raw)
        return classic, None if child is None else values(child)

    def restore_device(self, adapter, mac, saved):
        """Put back what raw_device() returned (None: the device was not there)."""
        self.delete_device(adapter, mac)
        classic, le = saved or (None, None)
        ad = self._adapter(adapter)
        if classic:
            self.h.node_set_value(ad, classic)
        if le is not None:
            node = self.h.node_add_child(ad, raw_mac(mac))
            for v in le:
                self.h.node_set_value(node, v)

    def commit(self):
        try:
            self.h.commit(None)
        except Exception as e:
            raise BtSyncError(N_("writing the Windows registry failed: {error}"),
                              error=str(e)) from None


# ----------------------------------------------------------------- BlueZ
def _cp():
    cp = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
    cp.optionxform = str
    return cp


def _is_p256(section):
    return section.get("Authenticated", "").strip() in P256_AUTH


def _p256_sections(cp):
    """Sections holding a Secure Connections long term key, in file order."""
    return [s for s in (LTK_SECTION,) + PERIPHERAL_LTK_SECTIONS
            if cp.has_section(s) and _is_p256(cp[s])]


def _ltk_section(cp):
    """The section with the LE key Windows also uses: LongTermKey, or else a
    peripheral key from a Secure Connections pairing."""
    if cp.has_section(LTK_SECTION):
        return cp[LTK_SECTION]
    for name in PERIPHERAL_LTK_SECTIONS:
        if cp.has_section(name) and _is_p256(cp[name]):
            return cp[name]
    return None


def _parse_info(name, text, mtime):
    cp = _cp()
    cp.read_string(text)
    entry = {"name": clean_name(cp.get("General", "Name", fallback=name), name),
             "classic": None, "le": None, "times": {"classic": mtime, "le": mtime}}
    link_key = cp.get("LinkKey", "Key", fallback="").upper()
    if HEX32.match(link_key):
        entry["classic"] = link_key
    s = _ltk_section(cp)
    if s is not None and HEX32.match(s.get("Key", "").upper()):
        entry["le"] = {
            "ltk": s.get("Key", "").upper(),
            "key_length": int(s.get("EncSize", 16)),
            "ediv": int(s.get("EDiv", 0)),
            "erand": int(s.get("Rand", 0)),
            "irk": cp.get("IdentityResolvingKey", "Key", fallback="").upper() or None,
            "addr_type": cp.get("General", "AddressType", fallback="public"),
        }
    # The whole file, for a faithful copy to another Linux. Never saved or shown.
    entry["info"] = {name: dict(cp[name]) for name in cp.sections()}
    return entry


def _is_real_dir(p):
    """BlueZ makes no links: on the disk of another system they are not followed."""
    return p.is_dir() and not p.is_symlink()


def linux_adapters(base=None):
    base = base or BT_DIR
    if not base.exists():
        return []
    return sorted(a.name for a in base.iterdir() if MAC_RE.match(a.name) and _is_real_dir(a))


def linux_read(base=None):
    base = base or BT_DIR
    res = {}
    for adname in linux_adapters(base):
        ad = base / adname
        devs = res.setdefault(adname, {})
        for d in ad.iterdir():
            info = d / "info"
            if not (MAC_RE.match(d.name) and _is_real_dir(d)
                    and info.is_file() and not info.is_symlink()):
                continue
            try:
                entry = _parse_info(d.name, info.read_text(), info.stat().st_mtime)
            except (configparser.Error, ValueError, OSError) as e:
                # configparser quotes the lines it cannot read: they may hold a key
                warn(_("skipping unreadable {path}: {error}").format(
                    path=info, error=e if isinstance(e, OSError) else type(e).__name__))
                continue
            if entry["classic"] or entry["le"]:
                devs[d.name] = entry
    return res


def _copy_label(src, dst):
    """Give dst the SELinux label of src: files written from a system without
    SELinux have none, and a Fedora could not read them."""
    with contextlib.suppress(OSError):
        os.setxattr(dst, "security.selinux", os.getxattr(src, "security.selinux"))


def _copy_sections(cp, source, names):
    """Replace the given sections of cp with those of another info file."""
    for name in names:
        cp.remove_section(name)
        if name in source:
            cp[name] = {k: clean_name(v, "") for k, v in source[name].items()}


def _save_file(path, data, label_of=None):
    """Replace a file of BlueZ in one step, readable by root only."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.chmod(tmp, 0o600)
    if label_of:
        _copy_label(label_of, tmp)
    os.replace(tmp, path)


def _device_dir(ad, mac):
    """The folder of a device, which must not lead somewhere else."""
    d = ad / mac
    if d.is_symlink() or (d / "info").is_symlink():
        raise BtSyncError(N_("{path} is a link: nothing was written there."), path=str(d))
    return d


def linux_write(adapter, mac, name, kind, data, source=None, base=None):
    """Write a key into the info file of a device. source: the info file of the
    system the key comes from, if that is a Linux too."""
    ad = (base or BT_DIR) / adapter
    d = _device_dir(ad, mac)
    info = d / "info"
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    cp = _cp()
    if info.exists():
        cp.read(info)
    elif source:                # a new device: also its type, services, ...
        _copy_sections(cp, source, ("General", "DeviceID"))
        if cp.has_section("General"):
            cp.remove_option("General", "SupportedTechnologies")
    if not cp.has_section("General"):
        cp.add_section("General")
    g = cp["General"]
    if not g.get("Name"):
        g["Name"] = clean_name(name, mac)
    g["Trusted"] = "true"
    g.setdefault("Blocked", "false")
    tech = g.get("SupportedTechnologies", "")
    want = "BR/EDR;" if kind == "classic" else "LE;"
    if want not in tech:
        g["SupportedTechnologies"] = tech + want
    if kind == "le":
        g["AddressType"] = data["addr_type"]
    if source:
        _copy_sections(cp, source, ("LinkKey",) if kind == "classic" else LE_SECTIONS)
    elif kind == "classic":
        old = cp["LinkKey"] if cp.has_section("LinkKey") else {}
        cp["LinkKey"] = {"Key": data, "Type": old.get("Type", "4"),
                         "PINLength": old.get("PINLength", "0")}
    else:
        secure_conn = data["ediv"] == 0 and data["erand"] == 0
        p256 = _p256_sections(cp)
        old_auth = cp[p256[0]].get("Authenticated").strip() if p256 else None
        if secure_conn:
            auth = old_auth or "2"
        else:
            old = cp[LTK_SECTION] if cp.has_section(LTK_SECTION) else {}
            auth = old.get("Authenticated", "0").strip()
            auth = auth if auth in ("0", "1") else "0"
        # Old Secure Connections keys are replaced everywhere they are; a new
        # Secure Connections key keeps BlueZ's own layout of the file.
        for s in p256:
            cp.remove_section(s)
        for s in (p256 if secure_conn and p256 else [LTK_SECTION]):
            cp[s] = {
                "Key": data["ltk"],
                "Authenticated": auth,
                "EncSize": str(data["key_length"]),
                "EDiv": str(data["ediv"]),
                "Rand": str(data["erand"]),
            }
        if data.get("irk"):
            cp["IdentityResolvingKey"] = {"Key": data["irk"]}
    text = io.StringIO()
    cp.write(text, space_around_delimiters=False)
    if base:
        _copy_label(ad, d)
    _save_file(info, text.getvalue().encode(), ad if base else None)


def linux_restore(adapter, mac, saved, base=None):
    """Put a device back as it is in a backup. saved: {file name: (contents,
    date)}, or None if the device was not there."""
    ad = (base or BT_DIR) / adapter
    d = _device_dir(ad, mac)
    if saved is None:
        if d.is_dir():
            linux_delete(adapter, mac, base)
        return
    # Of a device that is still there only the keys go back in time.
    names = ["info"] if d.is_dir() else sorted(saved)
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    if base:
        _copy_label(ad, d)
    for name in names:
        data, date = saved[name]
        _save_file(d / name, data, ad if base else None)
        os.utime(d / name, (date, date))      # the date tells which key is newer


def linux_delete(adapter, mac, base=None):
    ad = (base or BT_DIR) / adapter
    shutil.rmtree(ad / mac)
    if _is_real_dir(ad / "cache"):
        (ad / "cache" / mac).unlink(missing_ok=True)


@contextlib.contextmanager
def bluetooth_stopped(errors):
    """BlueZ must be stopped while its files change, because it rewrites them
    when it stops."""
    r = run(["systemctl", "stop", "bluetooth.service"])
    if r.returncode != 0:
        raise BtSyncError(N_("could not stop bluetooth.service: {error}"),
                          error=r.stderr.strip())
    try:
        yield
    finally:
        r = run(["systemctl", "start", "bluetooth.service"])
        if r.returncode != 0:
            errors.append(_("could not restart bluetooth.service, run 'sudo systemctl "
                            "start bluetooth': {error}").format(error=r.stderr.strip()))


# --------------------------------------------------------------- systems
SNAPSHOT_DIRS = (".snapshots", "timeshift-btrfs")


class System:
    """An operating system installed on this computer."""
    kind = "linux"
    running = False

    def __init__(self, ident, name, part=None):
        self.id, self.name, self.part = ident, name, part
        self.full_name = name
        self.devices = {}       # {adapter: {mac: entry}}, with the keys
        self.problem = None     # BtSyncError: why the keys cannot be read
        self.locked = None      # BtSyncError: why nothing can be written
        self.names = {}         # {(adapter, mac): name} of the devices being changed

    def has_leftovers(self, _adapter, _mac):
        """Is there something to delete for a device without usable keys?"""
        return False

    def write(self, entries, errors, what="copy"):
        """Write [((adapter, mac), kind, device entry)]. Returns the path of the
        backup made before, if any."""
        raise NotImplementedError

    def delete(self, devs, errors):
        """Delete the pairings [(adapter, mac)]. Returns the path of the backup."""
        raise NotImplementedError

    def open_backup(self, path):
        """What a backup of this system holds: (devices as in self.devices,
        {(adapter, mac): what restore() needs})."""
        return read_linux_backup(path)

    def restore(self, saved, errors):
        """Put back the devices {(adapter, mac): what open_backup() gave, or None
        to remove the device}. Returns the path of the backup made before."""
        raise NotImplementedError


# ---- backups
def new_backup(prefix, suffix=""):
    """The path of a new backup. Never an existing one, even in the same second."""
    ensure_dirs()
    t = int(time.time())
    while True:
        path = BACKUPS / f"{prefix}.{time.strftime('%Y%m%d-%H%M%S', time.localtime(t))}{suffix}"
        if not path.exists():
            return path
        t += 1


def _meta_path(name):
    return BACKUPS / f"meta.{name}.json"


def describe_backup(path, system, what, devs):
    """Note next to a backup what was about to change: [(adapter, mac)]."""
    write_json_atomic(_meta_path(path.name), {
        "system": system.id, "what": what, "operation": OPERATION,
        "devices": [[ad, mac, system.names.get((ad, mac), mac)] for ad, mac in devs]}, 0o600)


def backup_linux(system, base, what, devs):
    """Save the Bluetooth folder of a Linux system before changing it."""
    prefix = "bluetooth-" + system.id.split(":")[-1]
    bak = new_backup(prefix, ".tar.gz")
    with open(os.open(bak, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f, \
            tarfile.open(fileobj=f, mode="w:gz") as tar:
        tar.add(base, "bluetooth",
                filter=lambda t: None if t.name.endswith("/cache") else t)
    describe_backup(bak, system, what, devs)
    prune_backups(prefix + ".*")
    return str(bak)


def read_linux_backup(path):
    """Only the plain files directly in the folder of a device are looked at."""
    files, devices = {}, {}
    with tarfile.open(path) as tar:
        for member in tar:
            parts = member.name.split("/")
            if len(parts) > 1 and MAC_RE.match(parts[1]):
                devices.setdefault(parts[1], {})
            if len(parts) == 4 and member.isreg() and MAC_RE.match(parts[1]) \
                    and MAC_RE.match(parts[2]) and parts[3] not in ("", ".", ".."):
                files.setdefault((parts[1], parts[2]), {})[parts[3]] = (
                    tar.extractfile(member).read(), member.mtime)
    files = {dev: saved for dev, saved in files.items() if "info" in saved}
    for (adapter, mac), saved in files.items():
        data, date = saved["info"]
        with contextlib.suppress(configparser.Error, ValueError):   # not usable, as when read
            entry = _parse_info(mac, data.decode(), date)
            if entry["classic"] or entry["le"]:
                devices[adapter][mac] = entry
    return devices, files


def list_backups(systems):
    """The backups of the systems found, the latest first: [{id, system, time,
    what, operation, devices}], without keys."""
    res = []
    by_id = {s.id: s for s in systems}
    windows = [s for s in systems if s.kind == "windows"]
    for path in BACKUPS.iterdir() if BACKUPS.is_dir() else []:
        match = BACKUP_RE.match(path.name)
        if not match:
            continue
        try:
            meta = json.loads(_meta_path(path.name).read_text())
        except (OSError, ValueError):       # made by bt-sync < 1.4
            meta = {}
        ident = meta.get("system")
        if not ident and match.group(2):
            ident = "linux" if match.group(2) == "linux" else "linux:" + match.group(2)
        elif not ident and len(windows) == 1:
            ident = windows[0].id
        if ident not in by_id:
            continue
        res.append({"id": path.name, "system": ident, "what": meta.get("what"),
                    "time": time.mktime(time.strptime(match.group(3), "%Y%m%d-%H%M%S")),
                    "operation": meta.get("operation") or path.name,
                    "devices": meta.get("devices") or []})
    return sorted(res, key=lambda b: (b["time"], b["id"]), reverse=True)


def _write_entries(entries, base=None):
    for (adapter, mac), kind, d in entries:
        linux_write(adapter, mac, d["name"], kind, d[kind], d.get("info"), base)


def _devices_of(entries):
    return list(dict.fromkeys(dev for dev, _kind, _d in entries))


class RunningLinux(System):
    running = True

    def __init__(self):
        super().__init__("linux", LINUX)
        self.devices = linux_read()

    def has_leftovers(self, adapter, mac):
        return (BT_DIR / adapter / mac).is_dir()

    @contextlib.contextmanager
    def _writing(self, errors, what, devs):
        """Stop Bluetooth and back up the keys first."""
        with bluetooth_stopped(errors):
            yield backup_linux(self, BT_DIR, what, devs) if BT_DIR.is_dir() else None

    def write(self, entries, errors, what="copy"):
        with self._writing(errors, what, _devices_of(entries)) as bak:
            _write_entries(entries)
        return bak

    def delete(self, devs, errors):
        with self._writing(errors, "delete", devs) as bak:
            for adapter, mac in devs:
                linux_delete(adapter, mac)
        return bak

    def restore(self, saved, errors):
        with self._writing(errors, "restore", list(saved)) as bak:
            for (adapter, mac), files in saved.items():
                linux_restore(adapter, mac, files)
        return bak


class OfflineLinux(System):
    """A Linux system on another partition, not running."""

    def __init__(self, ident, name, part, bt_path):
        super().__init__(ident, name, part)
        self.bt_path = bt_path      # of /var/lib/bluetooth, from the top of the partition

    @contextlib.contextmanager
    def _writing(self, what, devs):
        """Mount the partition read-write and back up the keys first."""
        if self.locked:
            raise self.locked
        with Mount(self.part, rw=True) as m:
            if not m.writable:
                raise BtSyncError(N_("{system} is on a partition mounted read-only ({path})."),
                                  system=self.name, path=str(m.root))
            base = resolve_inside(m.root, self.bt_path)
            if base is None or not base.is_dir():
                raise BtSyncError(N_("the Bluetooth folder of {system} was not found."),
                                  system=self.name)
            yield base, backup_linux(self, base, what, devs)

    def write(self, entries, errors, what="copy"):
        with self._writing(what, _devices_of(entries)) as (base, bak):
            _write_entries(entries, base)
        return bak

    def delete(self, devs, errors):
        with self._writing("delete", devs) as (base, bak):
            for adapter, mac in devs:
                linux_delete(adapter, mac, base)
        return bak

    def restore(self, saved, errors):
        with self._writing("restore", list(saved)) as (base, bak):
            for (adapter, mac), files in saved.items():
                linux_restore(adapter, mac, files, base)
        return bak


class Windows(System):
    kind = "windows"

    def __init__(self, part, mount):
        super().__init__("windows:" + str(part.get("uuid") or part["path"]), "Windows", part)
        try:
            self.devices = WinReg(ci_find(mount.root, HIVE_PATH)).read_all()
        except Exception as e:
            # without the traceback, which would keep the registry file open
            self.problem = problem(e).with_traceback(None)

    @contextlib.contextmanager
    def _writing(self, what, devs):
        """The registry, open for writing after a backup; saved at the end."""
        with Mount(self.part, rw=True) as m:
            if not m.writable:
                err = BtSyncError(N_("Windows is mounted read-only.")) if m._ours else \
                    BtSyncError(N_("Windows is mounted read-only (it is already mounted "
                                   "at {path})."), path=str(m.root))
                raise err.add(FAST_STARTUP_HINT)
            hive = ci_find(m.root, HIVE_PATH)
            bak = new_backup("SYSTEM")
            shutil.copyfile(hive, bak)
            os.chmod(bak, 0o600)
            describe_backup(bak, self, what, devs)
            prune_backups("SYSTEM.*")
            reg = WinReg(hive, write=True)
            yield reg, str(bak)
            reg.commit()

    def write(self, entries, errors, what="copy"):
        with self._writing(what, _devices_of(entries)) as (reg, bak):
            for (adapter, mac), kind, d in entries:
                if kind == "classic":
                    reg.write_classic(adapter, mac, d["classic"])
                else:
                    reg.write_le(adapter, mac, d["le"])
        return bak

    def delete(self, devs, errors):
        with self._writing("delete", devs) as (reg, bak):
            for adapter, mac in devs:
                reg.delete_device(adapter, mac)
        return bak

    def open_backup(self, path):
        reg = WinReg(path)
        devices = reg.read_all()
        return devices, {(ad, mac): reg.raw_device(ad, mac)
                         for ad, devs in devices.items() for mac in devs}

    def restore(self, saved, errors):
        """Only the pairing keys: the rest of the registry has changed since."""
        with self._writing("restore", list(saved)) as (reg, bak):
            for (adapter, mac), values in saved.items():
                reg.restore_device(adapter, mac, values)
        return bak


# ---- looking for other Linux systems
def resolve_inside(root, rel):
    """The path rel below root, following the links as if root was "/", so that
    a link on the disk of another system never leads to a file of this one."""
    todo, done, links = [p for p in str(rel).split("/") if p], [], 0
    while todo:
        part = todo.pop(0)
        if part == ".":
            continue
        if part == "..":
            done = done[:-1]
            continue
        cur = Path(root, *done, part)
        if cur.is_symlink():
            links += 1
            if links > 40:
                return None
            target = os.readlink(cur)
            if target.startswith("/"):
                done = []
            todo = [p for p in target.split("/") if p] + todo
        else:
            done.append(part)
    path = Path(root, *done)
    return path if path.exists() else None


def _read_text(root, rel):
    path = resolve_inside(root, rel)
    try:
        return path.read_text(errors="replace") if path and path.is_file() else ""
    except OSError:
        return ""


def _valid_machine_id(text):
    text = text.strip()
    return text if re.match(r"^[0-9a-f]{32}$", text) else None


def _release_names(root):
    """(short, full) name of the Linux system in root, or None."""
    for rel in ("etc/os-release", "usr/lib/os-release"):
        values = {}
        for line in _read_text(root, rel).splitlines():
            key, sep, value = line.partition("=")
            if sep:
                values[key.strip()] = value.strip().strip("\"'")
        full = values.get("PRETTY_NAME") or values.get("NAME")
        if full:
            full = clean_name(full, "Linux")[:80]
            return re.sub(r"\s*\(.*\)$", "", full) or full, full
    return None


def _fstab(root):
    """[(source, mount point, options)] of a system."""
    rows = []
    for line in _read_text(root, "etc/fstab").splitlines():
        f = line.split()
        if len(f) >= 4 and not f[0].startswith("#"):
            rows.append((f[0].replace('"', ""), f[1].rstrip("/") or "/", f[3].split(",")))
    return rows


def _locate(top, root, part, path):
    """Where a path of the system in root is, from the top of its partition,
    following the btrfs subvolumes in its fstab. None: on another partition."""
    best = max((r for r in _fstab(root) if r[1] != "/" and
                (path + "/").startswith(r[1] + "/")), key=lambda r: len(r[1]), default=None)
    if best is None:
        return root.relative_to(top) / path.lstrip("/")
    source, point, options = best
    same = {f"UUID={part.get('uuid')}", f"LABEL={part.get('label')}", part["path"],
            f"/dev/disk/by-uuid/{part.get('uuid')}"}
    subvol = next((o[len("subvol="):] for o in options if o.startswith("subvol=")), None)
    if source not in same or subvol is None:
        return None
    return Path(subvol.strip("/")) / path[len(point):].lstrip("/")


def _roots(top, default):
    """The folders that may be the root of a Linux system, best ones first:
    the partition itself, its btrfs subvolumes (not the snapshots), and the
    deployments of an ostree system (Fedora Atomic, Bazzite)."""
    bases = [top]
    if default:
        bases.append(top / default)     # openSUSE runs from a snapshot
    if default is not None:
        bases += [d for d in sorted(top.iterdir())
                  if d.name not in SNAPSHOT_DIRS and d not in bases and _is_real_dir(d)]
    for base in bases:
        yield base, None
        ostree = resolve_inside(base, "ostree/deploy")
        for os_dir in sorted(ostree.iterdir()) if ostree else []:
            if _is_real_dir(os_dir / "deploy"):
                deploys = [d for d in (os_dir / "deploy").iterdir() if _is_real_dir(d)]
                for d in sorted(deploys, key=lambda d: d.stat().st_mtime, reverse=True):
                    yield d, os_dir / "var"


def _hibernated_file(top, root, part):
    """Does the system in root hold a hibernation image in a swap file?"""
    for line in _read_text(root, "etc/fstab").splitlines():
        f = line.split()
        if len(f) >= 3 and f[2] == "swap" and f[0].startswith("/") \
                and not f[0].startswith("/dev/"):
            rel = _locate(top, root, part, f[0])
            path = resolve_inside(top, rel) if rel else None
            if path and path.is_file():
                with open(path, "rb") as swap:
                    if b"S1SUSPEND" in swap.read(65536):
                        return True
    return False


def linux_on_partition(part, known):
    """The Linux systems on a partition. known: machine ids already seen (of the
    running system too), which tell a snapshot or a copy from another system."""
    systems = []
    running_bt = BT_DIR if BT_DIR.is_dir() else None
    with Mount(part) as m:
        for root, shared_var in _roots(m.root, m.default if m.fs == "btrfs" else None):
            names = _release_names(root)
            if not names or not (root / "etc").is_dir():
                continue
            machine = _valid_machine_id(_read_text(root, "etc/machine-id"))
            rel = _locate(m.root, root, part, "/var/lib/bluetooth")
            if rel and shared_var and rel.parts[:1] and \
                    rel == root.relative_to(m.root) / "var/lib/bluetooth":
                rel = shared_var.relative_to(m.root) / "lib/bluetooth"
            base = resolve_inside(m.root, rel) if rel else None
            ident = machine or f"{part.get('uuid') or part['path']}/{root.relative_to(m.root)}"
            if ident in known or (base and running_bt and base.samefile(running_bt)):
                continue
            known.add(ident)
            s = OfflineLinux("linux:" + hashlib.sha256(ident.encode()).hexdigest()[:16],
                             names[0], part, rel)
            s.full_name = names[1]
            systems.append(s)
            if rel is None:
                s.problem = BtSyncError(N_("its /var folder is on another partition, which "
                                           "bt-sync does not support."))
            elif base is None:
                s.problem = BtSyncError(N_("Bluetooth was never used on it."))
            else:
                s.devices = linux_read(base)
            if _hibernated_file(m.root, root, part):
                s.locked = hibernated_error(s.name)
    return systems


def hibernated_error(name):
    return BtSyncError(N_("{system} is hibernated: writing to its disk now could damage it. "
                          "Start it and shut it down normally first."), system=name)


class Found:
    """The result of a scan: the systems (the running one first, then Windows,
    then the other Linux systems) and what could not be looked at."""

    def __init__(self):
        self.systems = [RunningLinux()]
        self.error = None       # nothing to compare with
        self.notes = None       # something was left out

    def usable(self, ident):
        s = next((s for s in self.systems if s.id == ident), None)
        if s is None:
            raise BtSyncError(N_("the system chosen was not found: refresh and try again."))
        if s.problem:
            raise BtSyncError(N_("Could not read {system}:"), system=s.name).join(s.problem)
        return s

    def pick(self, name):
        """The system with a name or id typed in the terminal."""
        want = name.strip().lower()
        for test in (lambda s: want == s.id.lower(),
                     lambda s: want == s.kind == "windows",
                     lambda s: want == s.name.lower(),
                     lambda s: want in s.name.lower()):
            match = [s for s in self.systems if test(s)]
            if len(match) == 1:
                return self.usable(match[0].id)
            if match:
                raise BtSyncError(N_("more than one system is called {name}: use the id "
                                     "printed by 'bt-sync systems'."), name=name)
        raise BtSyncError(N_("no system called {name}: 'bt-sync systems' lists them."),
                          name=name)

    def default_pair(self):
        if self.error:
            raise self.error
        others = [s for s in self.systems[1:] if not s.problem] or self.systems[1:]
        return self.systems[0], self.usable(others[0].id)


def _distinct_names(systems):
    """Two systems never show the same name."""
    def repeated():
        names = [s.name for s in systems]
        return [s for s in systems if not s.running and names.count(s.name) > 1]
    for s in repeated():
        s.name = s.full_name
    for s in repeated():
        s.name += f" ({os.path.basename(s.part['path'])})"
    seen = set()
    for s in systems:       # e.g. twice the same Linux on one btrfs partition
        n, base = 2, s.name
        while s.name in seen:
            s.name, n = f"{base} {n}", n + 1
        seen.add(s.name)


def find_systems():
    """Look for the systems of this computer and read their keys. Everything is
    mounted read-only. Never raises for what is on the other systems."""
    found = Found()
    failed_win, failed_linux = [], []
    windows, linuxes = [], []
    try:
        parts = [d for d in block_devices() if d.get("rm") not in (True, "1", 1)]
    except Exception as e:
        found.error = problem(e)
        return found
    machine = _valid_machine_id(_read_text(MACHINE_ID.parent, MACHINE_ID.name))
    known, uuids = {machine} - {None}, set()
    for part in parts:
        fs = (part.get("fstype") or "").lower()
        if fs not in NTFS and fs not in LINUX_FS:
            continue
        if part.get("uuid") and (fs, part["uuid"]) in uuids:
            continue        # another disk of the same btrfs file system
        uuids.add((fs, part.get("uuid")))
        try:
            if fs in NTFS:
                with Mount(part) as m:
                    if ci_find(m.root, HIVE_PATH):
                        windows.append(Windows(part, m))
            else:
                linuxes += linux_on_partition(part, known)
        except Exception as e:
            (failed_win if fs in NTFS else failed_linux).append(problem(e))
    # A hibernated system may have any partition open: writing would damage it.
    if any((d.get("fstype") or "") == "swsuspend" and not d.get("mountpoint") for d in parts):
        for s in linuxes:
            s.locked = hibernated_error(s.name)
    found.systems += windows + linuxes
    _distinct_names(found.systems)

    notes = []
    if not windows:
        if any((d.get("fstype") or "").lower() == "bitlocker" for d in parts):
            notes.append(BtSyncError(N_(
                "A BitLocker-encrypted partition was detected: bt-sync cannot "
                "read it. Turn off BitLocker (or device encryption) on the "
                "Windows system drive.")))
        if failed_win:
            notes += failed_win + [BtSyncError(FAST_STARTUP_HINT)]
    if any((d.get("fstype") or "") == "crypto_LUKS" and not d.get("children") for d in parts):
        notes.append(BtSyncError(N_("An encrypted disk is locked: a system installed on it "
                                    "is not listed. Unlock it and refresh.")))
    notes += failed_linux
    if notes:
        found.notes = notes[0].join(*notes[1:])
    if len(found.systems) == 1:
        found.error = BtSyncError(N_("No other system was found on this computer."))
        if found.notes:
            found.error.join(found.notes)
            found.notes = None
    return found


# ------------------------------------------------------------- comparison
def _sig(kind, v):
    return v if kind == "classic" else (v["ltk"], v["ediv"], v["erand"])


def load_ignored():
    try:
        return set(json.loads(IGNORED.read_text()))
    except (OSError, ValueError):
        return set()


def newer_side(at, bt):
    if at is None or bt is None or abs(at - bt) < NEWER_THRESHOLD:
        return None
    return "a" if at > bt else "b"


def diff(a, b):
    """The differences between the devices of two systems, a and b."""
    items = []
    for ad in sorted(set(a) & set(b)):
        for mac in sorted(set(a[ad]) | set(b[ad])):
            da, db = a[ad].get(mac), b[ad].get(mac)
            for kind in ("classic", "le"):
                ka = da and da[kind]
                kb = db and db[kind]
                if ka and not kb:
                    action = "only_a"
                elif kb and not ka:
                    action = "only_b"
                elif ka and kb and _sig(kind, ka) != _sig(kind, kb):
                    action = "conflict"
                else:
                    continue
                ta = da["times"].get(kind) if ka else None
                tb = db["times"].get(kind) if kb else None
                items.append({"adapter": ad, "mac": mac, "kind": kind, "action": action,
                              "name": (da or db)["name"], "a_time": ta, "b_time": tb,
                              "newer": newer_side(ta, tb) if action == "conflict" else None})
    return items


# ----------------------------------------------------------------- state
def summarize(devs):
    """Summary WITHOUT keys: the state file is world-readable."""
    return {ad: {mac: {"name": d["name"], "classic": bool(d["classic"]), "le": bool(d["le"])}
                 for mac, d in ds.items()} for ad, ds in devs.items()}


def make_state(found):
    """What a scan found, for the GUI."""
    return {
        "version": 3, "time": time.time(),
        "error": found.error.to_json() if found.error else None,
        "notes": found.notes.to_json() if found.notes else None,
        "systems": [{"id": s.id, "kind": s.kind, "name": s.name, "running": s.running,
                     "devices": summarize(s.devices),
                     "problem": s.problem.to_json() if s.problem else None,
                     "locked": s.locked.to_json() if s.locked else None}
                    for s in found.systems],
        "pairs": [{"a": a.id, "b": b.id, "items": diff(a.devices, b.devices)}
                  for i, a in enumerate(found.systems) for b in found.systems[i + 1:]],
        "backups": list_backups(found.systems),
    }


def save_state(found):
    ensure_dirs()
    write_json_atomic(STATE, make_state(found))


def refresh_state():
    """Look at all the systems and rewrite the state file. Never raises."""
    found = find_systems()
    save_state(found)
    if found.error:
        print(_("bt-sync: scan failed: {error}").format(error=found.error), file=sys.stderr)
    return not found.error


# ------------------------------------------------------------------ sync
def kind_label(kind):
    return "Classic" if kind == "classic" else "LE"


def prune_backups(pattern):
    for old in sorted(BACKUPS.glob(pattern))[:-CFG["keep_backups"]]:
        old.unlink()
        _meta_path(old.name).unlink(missing_ok=True)


def copy_keys(target, sources, errors):
    """Copy to a system the keys that differ of the devices {(adapter, mac)} of
    each source, [(system, devices)], all at once: one backup, and Bluetooth
    restarts only once. Returns (things done, backup path or None)."""
    entries = []
    for source, macs in sources:
        found = set()
        for it in diff(source.devices, target.devices):
            dev = (it["adapter"], it["mac"])
            if dev in macs and it["action"] != "only_b":
                entries.append((dev, it["kind"], source.devices[it["adapter"]][it["mac"]]))
                found.add(dev)
        for dev in sorted(set(macs) - found):
            errors.append(_("{device}: nothing to copy in that direction (already "
                            "in sync?).").format(device=dev[1]))
    return write_keys(target, entries, errors) if entries else ([], None)


def write_keys(target, entries, errors):
    target.names = {dev: d["name"] for dev, _kind, d in entries}
    backup = target.write(entries, errors)
    return [_("copied to {system}: {device} ({kind})").format(
        system=target.name, device=d["name"], kind=kind_label(kind))
        for _dev, kind, d in entries], backup


def delete_keys(target, macs, errors):
    """Delete the pairing of the devices {(adapter, mac)} from a system."""
    todo = []
    for ad, mac in sorted(macs):
        d = target.devices.get(ad, {}).get(mac)
        if d or target.has_leftovers(ad, mac):
            todo.append((ad, mac, d["name"] if d else mac))
        else:
            errors.append(_("{device}: not paired on {system}.").format(
                device=mac, system=target.name))
    if not todo:
        return [], None
    target.names = {(ad, mac): name for ad, mac, name in todo}
    backup = target.delete([(ad, mac) for ad, mac, _name in todo], errors)
    return [_("removed from {system}: {device}").format(system=target.name, device=name)
            for _ad, _mac, name in todo], backup


# --------------------------------------------------------------- restore
class Restore:
    """A backup, and what putting it back would change."""

    def __init__(self, found, ident):
        info = next((b for b in list_backups(found.systems) if b["id"] == ident), None)
        if info is None:
            raise BtSyncError(N_("this backup is no longer there: refresh and try again."))
        self.id, self.system = ident, found.usable(info["system"])
        try:
            devices, self.saved = self.system.open_backup(BACKUPS / ident)
        except (OSError, EOFError, tarfile.TarError) as e:
            raise BtSyncError(N_("the backup cannot be read: {error}"), error=str(e)) from None
        touched = {(ad, mac) for ad, mac, _name in info["devices"]}
        names = {(ad, mac): name for ad, mac, name in info["devices"]}
        self.items, seen = [], set()
        for it in diff(devices, self.system.devices):
            dev = ad, mac = it["adapter"], it["mac"]
            if dev in seen:
                continue
            seen.add(dev)
            action = "remove" if mac not in devices[ad] else \
                "add" if mac not in self.system.devices[ad] else "replace"
            name = it["name"] if it["name"] != mac else names.get(dev, mac)
            self.items.append({
                "backup": ident, "system": self.system.name, "adapter": ad, "mac": mac,
                "name": name, "action": action,
                # Devices paired after an old backup are not removed unless asked.
                "chosen": dev in touched if touched else action != "remove"})

    def run(self, items, errors):
        """Returns (things done, path of the backup made before)."""
        if not items:
            return [], None
        self.system.names = {(i["adapter"], i["mac"]): i["name"] for i in items}
        backup = self.system.restore({
            (i["adapter"], i["mac"]): None if i["action"] == "remove"
            else self.saved[i["adapter"], i["mac"]] for i in items}, errors)
        return [_("restored on {system}: {device}").format(
            system=self.system.name, device=i["name"]) for i in items], backup


def cmd_restore_json(_args):
    """Called by the GUI through pkexec: {"backups": [names], "devices": null, or
    [[name, adapter, mac]]}. Without devices nothing is written: "plan" is what
    would change. The names are only compared with those of the backups found."""
    result = {"plan": [], "ok": [], "errors": [], "backup": None}
    try:
        require_root()
        bad = BtSyncError(N_("invalid request from the GUI."))
        try:
            req = json.loads(sys.stdin.read(4 * 1024 * 1024))
            names, devices = req["backups"], req["devices"]
            wanted = None if devices is None else {(b, ad, mac) for b, ad, mac in devices}
        except (ValueError, KeyError, TypeError):
            raise bad from None
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise bad
        with exclusive_lock():
            found = find_systems()
            try:
                for name in names:
                    try:
                        restore = Restore(found, name)
                        if wanted is None:
                            result["plan"] += restore.items
                            continue
                        log, backup = restore.run(
                            [i for i in restore.items
                             if (name, i["adapter"], i["mac"]) in wanted], result["errors"])
                        result["ok"] += log
                        result["backup"] = backup or result["backup"]
                    except BtSyncError as e:
                        result["errors"].append(str(e))
            finally:
                if wanted is not None:
                    refresh_state()
    except Exception as e:
        result["errors"].append(str(problem(e)))
    print(json.dumps(result))
    return 0


def cmd_setup(_args):
    """Create the state directory and enable the background scan (the GUI
    offers this when the units are disabled, e.g. after a Fedora/Bazzite or
    AUR install, where packages do not enable services)."""
    require_root()
    # daemon-reload: after 'rpm-ostree install --apply-live' (Bazzite) or a
    # manual install, systemd may not have seen the new unit files yet.
    run(["systemctl", "daemon-reload"])
    run(["systemd-tmpfiles", "--create", "bt-sync.conf"])
    r = run(["systemctl", "enable", "--now", "bt-sync-scan.timer", "bt-sync-scan.path"])
    if r.returncode != 0:
        raise BtSyncError(N_("could not enable the background scan: {error}"),
                          error=r.stderr.strip())
    run(["systemctl", "start", "--no-block", "bt-sync-scan.service"])
    print(_("Background scan enabled."))
    return 0


def cmd_scan(_args):
    require_root()
    try:
        with exclusive_lock(timeout=30):
            ok = refresh_state()
    except BtSyncError:
        print(_("bt-sync: another operation is running, scan skipped."))
        return 0
    print(_("Scan completed.") if ok else _("Scan completed with errors."))
    return 0


def _parse_requests(raw, *fields):
    """The requests of the GUI: a list of objects with two Bluetooth addresses
    and the ids of the systems involved. The ids are only compared with those of
    the systems found here, never used to build a path."""
    try:
        reqs = json.loads(raw)["requests"]
    except (ValueError, KeyError, TypeError):
        raise BtSyncError(N_("invalid request from the GUI.")) from None
    if not isinstance(reqs, list) or not all(
            isinstance(r, dict) and MAC_RE.match(str(r.get("adapter")))
            and MAC_RE.match(str(r.get("mac")))
            and all(isinstance(r.get(f), str) for f in fields)
            and len({r[f] for f in fields}) == len(fields)
            for r in reqs):
        raise BtSyncError(N_("invalid request from the GUI."))
    return reqs


def _json_command(fields, group_by, action):
    """Run a request of the GUI (JSON on stdin). action(found, id of the system to
    change, its requests, errors) is called for each system. Always prints one
    JSON line."""
    result = {"ok": [], "errors": [], "backup": None}
    try:
        require_root()
        groups = {}
        for r in _parse_requests(sys.stdin.read(4 * 1024 * 1024), *fields):
            groups.setdefault(r[group_by], []).append(r)
        with exclusive_lock():
            found = find_systems()
            try:
                for ident, reqs in groups.items():
                    try:
                        log, backup = action(found, ident, reqs, result["errors"])
                        result["ok"] += log
                        result["backup"] = backup or result["backup"]
                    except BtSyncError as e:
                        result["errors"].append(str(e))
            finally:
                refresh_state()
    except Exception as e:
        result["errors"].append(str(problem(e)))
    print(json.dumps(result))
    return 0


def _copy_requests(found, ident, reqs, errors):
    target, sources = found.usable(ident), {}
    for r in reqs:
        sources.setdefault(r["from"], set()).add((r["adapter"], r["mac"]))
    return copy_keys(target, [(found.usable(i), macs) for i, macs in sources.items()], errors)


def _delete_requests(found, ident, reqs, errors):
    return delete_keys(found.usable(ident), {(r["adapter"], r["mac"]) for r in reqs}, errors)


def cmd_apply_json(_args):
    """Called by the GUI through pkexec. Only (adapter, mac, from, to) are
    accepted: the keys are always re-read here as root, never taken from the
    caller."""
    return _json_command(("from", "to"), "to", _copy_requests)


def cmd_delete_json(_args):
    """Called by the GUI through pkexec."""
    return _json_command(("system",), "system", _delete_requests)


# ---------------------------------------------------------- delete pairing
def _yes(question):
    try:
        answer = input(question)
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes", "s", "si", "sì", "sí", "sim", "j", "ja",
                                      "o", "oui", "д", "да")


def cmd_delete(args):
    require_root()
    macs = [m.upper() for m in args.mac]
    bad = [m for m in macs if not MAC_RE.match(m)]
    if bad:
        raise BtSyncError(N_("invalid Bluetooth address: {mac}"), mac=", ".join(bad))
    errors = []
    with exclusive_lock():
        system = find_systems().pick(args.system)
        if not args.yes:
            if not _yes(_("Delete the pairing of {devices} from {system}? [y/N] ").format(
                    devices=", ".join(macs), system=system.name)):
                print(_("Nothing was deleted."))
                return 0
        adapters = {args.adapter.upper()} if args.adapter else set(system.devices)
        try:
            log, bak = delete_keys(system, {(ad, mac) for mac in macs for ad in adapters}, errors)
        finally:
            refresh_state()
    _print_outcome(log, bak, [] if log else errors)
    return 0 if log else 1


# ------------------------------------------------- key backup (export/import)
def cmd_export_keys(_args):
    require_root()
    lin = linux_read()
    out = {"format": KEYFILE_FORMAT, "version": 1,
           "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "system": LINUX,
           "adapters": {ad: {mac: {k: d[k] for k in ("name", "classic", "le")}
                             for mac, d in devs.items()}
                        for ad, devs in lin.items() if devs}}
    json.dump(out, sys.stdout, indent=1)
    print()
    if sys.stdout.isatty():
        warn(_("the output contains secret pairing keys: keep it private."))
    return 0


def _int_in(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def validate_keyfile(obj):
    """Strictly validate a key backup; returns {adapter: {mac: entry}}."""
    bad = BtSyncError(N_("this is not a valid bt-sync key backup file."))
    if not (isinstance(obj, dict) and obj.get("format") == KEYFILE_FORMAT
            and obj.get("version") == 1 and isinstance(obj.get("adapters"), dict)):
        raise bad
    out = {}
    for ad, devs in obj["adapters"].items():
        if not (MAC_RE.match(str(ad)) and isinstance(devs, dict)):
            raise bad
        for mac, d in devs.items():
            if not (MAC_RE.match(str(mac)) and isinstance(d, dict)):
                raise bad
            classic, le = d.get("classic"), d.get("le")
            if classic is not None and not (isinstance(classic, str) and HEX32.match(classic)):
                raise bad
            if le is not None:
                if not (isinstance(le, dict)
                        and isinstance(le.get("ltk"), str) and HEX32.match(le["ltk"])
                        and _int_in(le.get("key_length"), 7, 16)
                        and _int_in(le.get("ediv"), 0, 0xFFFF)
                        and _int_in(le.get("erand"), 0, 0xFFFFFFFFFFFFFFFF)
                        and le.get("addr_type") in ("public", "static")
                        and (le.get("irk") is None
                             or (isinstance(le["irk"], str) and HEX32.match(le["irk"])))):
                    raise bad
                le = {k: le[k] for k in ("ltk", "key_length", "ediv", "erand",
                                         "irk", "addr_type")}
            if classic or le:
                out.setdefault(ad, {})[mac] = {
                    "name": clean_name(d.get("name") or mac, mac),
                    "classic": classic, "le": le}
    return out


def import_plan(keys, lin, adapters):
    plan = {"new": [], "same": [], "different": [], "missing_adapters": []}
    for ad, devs in sorted(keys.items()):
        if ad not in adapters:
            plan["missing_adapters"].append(ad)
            continue
        for mac, d in sorted(devs.items()):
            for kind in ("classic", "le"):
                v = d[kind]
                if not v:
                    continue
                cur = lin.get(ad, {}).get(mac, {}).get(kind)
                group = "new" if not cur else \
                    "same" if _sig(kind, cur) == _sig(kind, v) else "different"
                plan[group].append({"adapter": ad, "mac": mac, "name": d["name"],
                                    "kind": kind, "data": v})
    return plan


def cmd_import_keys(args):
    as_json = args.json
    result = {"new": [], "same": [], "different": [], "missing_adapters": [],
              "ok": [], "errors": []}
    try:
        require_root()
        raw = sys.stdin.read(4 * 1024 * 1024)
        try:
            obj = json.loads(raw)
        except ValueError:
            raise BtSyncError(N_("this is not a valid bt-sync key backup file.")) from None
        keys = validate_keyfile(obj)
        with exclusive_lock():
            plan = import_plan(keys, linux_read(), set(linux_adapters()))
            for g in ("new", "same", "different"):
                result[g] = [f"{p['name']} ({kind_label(p['kind'])})" for p in plan[g]]
            result["missing_adapters"] = plan["missing_adapters"]
            if not args.dry_run:
                todo = plan["new"] + (plan["different"] if args.overwrite else [])
                if todo:
                    entries = [((p["adapter"], p["mac"]), p["kind"],
                                {"name": p["name"], p["kind"]: p["data"]}) for p in todo]
                    here = RunningLinux()
                    here.names = {dev: d["name"] for dev, _kind, d in entries}
                    here.write(entries, result["errors"], "import")
                result["ok"] = [_("imported into {system}: {device} ({kind})").format(
                    system=LINUX, device=p["name"], kind=kind_label(p["kind"]))
                    for p in todo]
                if todo:
                    refresh_state()
    except Exception as e:
        if not as_json:
            raise
        result["errors"].append(str(problem(e)))

    if as_json:
        print(json.dumps(result))
        return 0
    if result["missing_adapters"]:
        print(_("Adapters not present on this computer (skipped): {list}").format(
            list=", ".join(result["missing_adapters"])))
    print(_("Already present: {n}").format(n=len(result["same"])))
    for g, label in (("new", _("New")), ("different", _("Different from this computer"))):
        for line in result[g]:
            print(f"  {label}: {line}")
    if args.dry_run:
        print(_("Dry run: nothing was changed."))
    elif result["different"] and not args.overwrite:
        print(_("Keys that differ were kept; use --overwrite to replace them."))
    for line in result["ok"]:
        print("  " + line)
    for line in result["errors"]:
        print(_("error: {message}").format(message=line), file=sys.stderr)
    return 1 if result["errors"] else 0


# ----------------------------------------------------- terminal (CLI) mode
def _print_outcome(log, backup, errors):
    if backup:
        print("  " + _("backup saved to {path}").format(path=backup))
    for line in log:
        print("  " + line)
    for line in errors:
        print("  " + _("error: {message}").format(message=line), file=sys.stderr)


def label(item, a, b):
    if item["action"] == "conflict":
        return _("DIFFERENT keys on the two systems")
    here, there = (a, b) if item["action"] == "only_a" else (b, a)
    return _("on {system}, missing on {other}").format(system=here.name, other=there.name)


def newer_text(item, a, b):
    if not item["newer"]:
        return ""
    return _("the {system} key is newer").format(system=(a if item["newer"] == "a" else b).name)


def _ignore_key(item, a, b):
    key = f"{item['adapter']}|{item['mac']}|{item['kind']}"
    if a.running and b.kind == "windows":       # as in bt-sync < 1.3
        return key
    return "|".join(sorted((a.id, b.id))) + "|" + key


def _chosen_pair(args):
    """The two systems of a command, and their differences not ignored."""
    found = find_systems()
    if args.between:
        a, b = (found.pick(name) for name in args.between)
        if a is b:
            raise BtSyncError(N_("choose two different systems."))
    else:
        a, b = found.default_pair()
    ignored = load_ignored()
    return a, b, [i for i in diff(a.devices, b.devices) if _ignore_key(i, a, b) not in ignored]


def cmd_systems(_args):
    require_root()
    with exclusive_lock():
        found = find_systems()
    for s in found.systems:
        note = _("running") if s.running else str(s.problem or s.locked or "")
        print(f"{s.id:24} {s.name}" + (f"  ({note})" if note else ""))
    for e in (found.error, found.notes):
        if e:
            print(str(e), file=sys.stderr)
    return 0


def cmd_status(args):
    require_root()
    with exclusive_lock():
        a, b, items = _chosen_pair(args)
    print(f"{a.name} <-> {b.name}")
    if not items:
        print(_("Everything is in sync."))
    for i in items:
        hint = newer_text(i, a, b)
        print(f"{kind_label(i['kind']):7} {i['mac']}  {i['name']}: {label(i, a, b)}"
              + (f"  ({hint})" if hint else ""))
    return 0


def _ask(item, a, b):
    """Returns the system to copy the key to, "ignore" or None."""
    print(f"\n* {item['name']}  [{item['mac']}]  ({kind_label(item['kind'])})")
    print("  " + label(item, a, b))
    if newer_text(item, a, b):
        print("  " + newer_text(item, a, b))
    opts, results = {}, {"n": None, "i": "ignore"}
    if item["action"] == "conflict":
        opts.update({"1": f"{a.name} -> {b.name}", "2": f"{b.name} -> {a.name}"})
        results.update({"1": b, "2": a})
    else:
        target = b if item["action"] == "only_a" else a
        opts["y"] = _("copy to {system}").format(system=target.name)
        results["y"] = target
    opts.update({"n": _("skip"), "i": _("ignore from now on")})
    while True:
        try:
            answer = input("  " + " / ".join(f"[{k}] {v}" for k, v in opts.items()) + " > ")
        except EOFError:
            raise KeyboardInterrupt from None
        answer = answer.strip().lower()
        if answer in opts:
            return results[answer]


def cmd_apply(args):
    require_root()
    errors, log, backups = [], [], []
    with exclusive_lock():
        a, b, items = _chosen_pair(args)
        if not items:
            print(_("Everything is in sync."))
            return 0
        chosen, ignore = {a.id: [], b.id: []}, []
        for it in items:
            answer = _ask(it, a, b)
            if answer == "ignore":
                ignore.append(_ignore_key(it, a, b))
            elif answer:
                chosen[answer.id].append(it)
        if ignore:
            ensure_dirs()
            write_json_atomic(IGNORED, sorted(load_ignored() | set(ignore)))
        try:
            for source, target in ((a, b), (b, a)):
                todo = [((i["adapter"], i["mac"]), i["kind"],
                         source.devices[i["adapter"]][i["mac"]]) for i in chosen[target.id]]
                if not todo:
                    continue
                try:
                    done, backup = write_keys(target, todo, errors)
                    log += done
                    backups.append(backup)
                except BtSyncError as e:
                    errors.append(str(e))
        finally:
            refresh_state()
    _print_outcome(log, next((x for x in backups if x), None), errors)
    return 1 if errors else 0


def cmd_align(args):
    require_root()
    errors, log = [], []
    with exclusive_lock():
        found = find_systems()
        if found.error:
            raise found.error
        state, ignored = make_state(found), load_ignored()
        by_id = {s.id: s for s in found.systems}
        for p in state["pairs"]:
            a, b = by_id[p["a"]], by_id[p["b"]]
            p["items"] = [i for i in p["items"] if _ignore_key(i, a, b) not in ignored]
        rows = align_plan(state)
        if not rows:
            print(_("Everything is in sync."))
            return 0
        groups = {}
        for row in rows:
            if not row["sure"]:
                print("  " + _("{device}: cannot tell which key is newer, use 'bt-sync "
                               "apply'").format(device=row["name"]))
                continue
            for r in requests(row, row["suggested"]):
                groups.setdefault(r["to"], []).append(r)
            targets = next(s["targets"] for s in row["sources"] if s["id"] == row["suggested"])
            print("  " + _("{device}: from {system} to {targets}").format(
                device=row["name"], system=by_id[row["suggested"]].name,
                targets=", ".join(by_id[t].name for t in targets)))
        if not groups:
            return 1
        if not args.yes and not _yes(_("Copy these keys? [y/N] ")):
            print(_("Nothing was changed."))
            return 0
        try:
            for ident, reqs in groups.items():
                try:
                    log += _copy_requests(found, ident, reqs, errors)[0]
                except BtSyncError as e:
                    errors.append(str(e))
        finally:
            refresh_state()
    _print_outcome(log, None, errors)
    return 1 if errors else 0


def cmd_backups(_args):
    require_root()
    with exclusive_lock():
        found = find_systems()
    names = {s.id: s.name for s in found.systems}
    for b in list_backups(found.systems):
        print(f"{b['id']:46} {names[b['system']]}  "
              + ", ".join(name for _ad, _mac, name in b["devices"]))
    return 0


def cmd_restore(args):
    require_root()
    errors = []
    with exclusive_lock():
        restore = Restore(find_systems(), args.backup)
        items = [i for i in restore.items if i["chosen"]]
        if not items:
            print(_("Nothing to restore: the keys are already as in the backup."))
            return 0
        labels = {"add": _("put back"), "replace": _("previous key"), "remove": _("remove")}
        print(restore.system.name)
        for i in items:
            print(f"  {i['name']}  [{i['mac']}]: {labels[i['action']]}")
        if not args.yes and not _yes(_("Restore? [y/N] ")):
            print(_("Nothing was changed."))
            return 0
        try:
            log, backup = restore.run(items, errors)
        finally:
            refresh_state()
    _print_outcome(log, backup, errors)
    return 1 if errors else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="bt-sync", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--lang", help=argparse.SUPPRESS)   # language for the GUI helper
    sub = p.add_subparsers(dest="cmd", required=True, metavar="command")
    for name, fn, hlp in (
            ("setup", cmd_setup, "enable the background scan (systemd timer)"),
            ("scan", cmd_scan, "rescan all the systems and update the state file"),
            ("systems", cmd_systems, "list the systems found on this computer"),
            ("status", cmd_status, "print the differences"),
            ("apply", cmd_apply, "interactive sync"),
            ("align", cmd_align, "copy the newest key of every device to all the systems"),
            ("backups", cmd_backups, "list the backups made before every change"),
            ("restore", cmd_restore, "undo a change: put back the keys of a backup"),
            ("export-keys", cmd_export_keys, "print a backup of the pairing keys of the running Linux"),
            ("import-keys", cmd_import_keys, "restore a key backup read from stdin"),
            ("delete", cmd_delete, "delete the pairing of a device from a system"),
            ("apply-json", cmd_apply_json, "backend for the GUI (reads JSON on stdin)"),
            ("delete-json", cmd_delete_json, "backend for the GUI (reads JSON on stdin)"),
            ("restore-json", cmd_restore_json, "backend for the GUI (reads JSON on stdin)")):
        sp = sub.add_parser(name, help=hlp)
        sp.set_defaults(fn=fn)
        if name == "delete":
            sp.add_argument("system", help="where to delete the pairing: linux (the "
                            "running one), windows, or a name from 'bt-sync systems'")
            sp.add_argument("mac", nargs="+", help="Bluetooth address of the device")
            sp.add_argument("--adapter", help="only this adapter (default: all)")
            sp.add_argument("-y", "--yes", action="store_true", help="do not ask")
        if name == "restore":
            sp.add_argument("backup", help="a name from 'bt-sync backups'")
        if name in ("align", "restore"):
            sp.add_argument("-y", "--yes", action="store_true", help="do not ask")
        if name in ("status", "apply"):
            sp.add_argument("--between", nargs=2, metavar="SYSTEM",
                            help="the two systems to compare (see 'bt-sync systems')")
        if name == "import-keys":
            sp.add_argument("--dry-run", action="store_true",
                            help="only show what would be imported")
            sp.add_argument("--overwrite", action="store_true",
                            help="also replace keys that differ")
            sp.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.lang:
        i18n.set_language(args.lang)
    try:
        return args.fn(args)
    except BtSyncError as e:
        print(_("bt-sync: error: {message}").format(message=e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n" + _("Aborted, nothing was changed."), file=sys.stderr)
        return 130
