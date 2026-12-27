# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""Aligning all the systems and undoing a change, on fake partitions."""
import contextlib
import io
import json
import os
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

try:
    import hivex
except ImportError:
    hivex = None

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_backend import AD, DEV, KEY, LE  # noqa: E402
from test_systems import INFO, MOUSE, OTHER, Computer  # noqa: E402

from btsync import backend as m  # noqa: E402
from btsync.align import align_plan, requests  # noqa: E402

THIRD = "3C" * 16


def empty_hive(path):
    """The smallest registry file: a root key without values."""
    b = bytearray(8192)
    b[0:4] = b"regf"
    struct.pack_into("<IIQIIIIIII", b, 4, 1, 1, 0, 1, 5, 0, 1, 0x20, 4096, 1)
    page, size = 4096, 0x58
    b[page:page + 4] = b"hbin"
    struct.pack_into("<II", b, page + 4, 0, 4096)
    root = page + 0x20
    struct.pack_into("<i", b, root, -size)
    n = root + 4
    b[n:n + 2] = b"nk"
    struct.pack_into("<H", b, n + 2, 0x2C)
    none = 0xFFFFFFFF
    struct.pack_into("<9I", b, n + 0x10, none, 0, 0, none, none, 0, none, 0x20 + size, none)
    struct.pack_into("<HH", b, n + 0x48, 4, 0)
    b[n + 0x4C:n + 0x50] = b"ROOT"
    sk = root + size
    struct.pack_into("<i", b, sk, -0x30)
    b[sk + 4:sk + 6] = b"sk"
    struct.pack_into("<IIII", b, sk + 8, 0x20 + size, 0x20 + size, 1, 0x14)
    free = sk + 0x30
    struct.pack_into("<i", b, free, 4096 - (free - page))
    checksum = 0
    for i in range(0, 508, 4):
        checksum ^= struct.unpack_from("<I", b, i)[0]
    struct.pack_into("<I", b, 508, checksum)
    path.write_bytes(b)


class Three(Computer):
    """Runner, Linux Mint and Debian, each on its own partition."""

    def setUp(self):
        super().setUp()
        self.mint = self.linux(self.partition("sda1"), "Mint", "1" * 32)
        self.debian = self.linux(self.partition("sda2"), "Debian", "2" * 32)

    def put(self, bt, key, date, mac=DEV):
        folder = bt / AD / mac
        folder.mkdir(exist_ok=True)
        (folder / "info").write_text("[General]\nName=Pad\n\n[LinkKey]\nKey=%s\nType=4\n" % key)
        os.utime(folder / "info", (date, date))

    def key(self, bt, mac=DEV):
        d = m.linux_read(bt)[AD].get(mac)
        return d and d["classic"]

    def plan(self, **kw):
        return align_plan(m.make_state(m.find_systems()), **kw)

    def send(self, command, request):
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(request))), \
                contextlib.redirect_stdout(out):
            command(None)
        return json.loads(out.getvalue())

    def align(self):
        return self.send(m.cmd_apply_json, {"requests": [
            r for row in self.plan() for r in requests(row, row["suggested"])]})

    def undo(self, backups, everything=False):
        plan = self.send(m.cmd_restore_json, {"backups": backups, "devices": None})["plan"]
        return plan, self.send(m.cmd_restore_json, {"backups": backups, "devices": [
            [i["backup"], i["adapter"], i["mac"]] for i in plan if i["chosen"] or everything]})

    def backups(self):
        return m.list_backups(m.find_systems().systems)


class TestPlan(Three):
    def test_newest_key_goes_everywhere(self):
        self.put(m.BT_DIR, KEY, 1000)
        self.put(self.mint, OTHER, 9000)
        self.put(self.debian, THIRD, 5000)
        row, = self.plan()
        mint = self.ident("Mint")
        self.assertEqual((row["suggested"], row["sure"], row["conflict"]), (mint, True, True))
        self.assertEqual(len(requests(row, mint)), 2)
        res = self.align()
        self.assertEqual((len(res["ok"]), res["errors"]), (2, []))
        self.assertEqual([self.key(b) for b in (m.BT_DIR, self.mint, self.debian)], [OTHER] * 3)
        self.assertEqual(self.plan(), [])

    def test_unclear_dates_suggest_nothing(self):
        self.put(m.BT_DIR, KEY, 5000)
        self.put(self.mint, OTHER, 5030)
        self.put(self.debian, THIRD, 1000)
        row, = self.plan()
        self.assertIsNone(row["suggested"])
        self.assertFalse(row["sure"])
        self.assertEqual(len(row["sources"]), 3)

    def test_missing_everywhere_else(self):
        self.put(self.debian, KEY, 1000)
        row, = self.plan()
        self.assertEqual((row["suggested"], row["conflict"], row["sure"]),
                         (self.ident("Debian"), False, True))
        self.assertEqual(self.plan(skip={(AD, DEV)}), [])

    def test_hibernated_system_can_only_give(self):
        self.put(self.mint, KEY, 1000)
        (self.mint.parents[2] / "etc/fstab").write_text("/swapfile none swap sw 0 0\n")
        (self.mint.parents[2] / "swapfile").write_bytes(b"\0" * 4086 + b"S1SUSPEND\0")
        row, = self.plan()
        self.assertEqual(len(row["sources"][0]["targets"]), 2)
        self.put(m.BT_DIR, KEY, 1000)
        self.put(self.debian, KEY, 1000)
        (self.mint / AD / DEV / "info").unlink()
        self.assertEqual(self.plan(), [])

    def test_windows_date_is_not_trusted_for_several_classic_keys(self):
        ad = {"name": "x", "classic": True, "le": False}
        state = {"systems": [
            {"id": i, "kind": i, "name": i, "problem": None, "devices": {AD: {DEV: ad, MOUSE: ad}}}
            for i in ("linux", "windows")], "pairs": [{"a": "linux", "b": "windows", "items": [
                {"adapter": AD, "mac": DEV, "kind": "classic", "action": "conflict",
                 "a_time": 1, "b_time": 9000, "newer": "b"}]}]}
        self.assertEqual([(r["suggested"], r["sure"]) for r in align_plan(state)],
                         [("windows", False)])
        for s in state["systems"]:
            del s["devices"][AD][MOUSE]
        self.assertTrue(align_plan(state)[0]["sure"])

    def test_one_backup_and_one_restart_for_each_system(self):
        """Keys from two systems to a third: the backup is of before the first copy."""
        self.put(self.mint, OTHER, 1000)
        self.put(self.debian, THIRD, 1000, MOUSE)
        self.calls.clear()
        self.assertEqual(self.align()["errors"], [])
        self.assertEqual(self.calls.count(("systemctl", "stop", "bluetooth.service")), 1)
        backups = self.backups()
        self.assertEqual(sorted(b["system"] for b in backups),
                         sorted(["linux", self.ident("Mint"), self.ident("Debian")]))
        self.assertEqual({b["operation"] for b in backups}, {m.OPERATION})
        here = next(b for b in backups if b["system"] == "linux")
        self.assertEqual(m.read_linux_backup(m.BACKUPS / here["id"]), ({AD: {}}, {}))


class TestUndo(Three):
    def test_undo_of_align_puts_everything_back(self):
        self.put(m.BT_DIR, KEY, 1000)
        self.put(self.mint, OTHER, 9000)
        self.align()
        plan, res = self.undo([b["id"] for b in self.backups()])
        self.assertEqual(sorted(i["action"] for i in plan), ["remove", "replace"])
        self.assertEqual((len(res["ok"]), res["errors"]), (2, []))
        self.assertEqual([self.key(b) for b in (m.BT_DIR, self.mint, self.debian)],
                         [KEY, OTHER, None])
        # the date comes back too, or the old key would look like the newest
        self.assertEqual((m.BT_DIR / AD / DEV / "info").stat().st_mtime, 1000)
        self.assertEqual({b["what"] for b in self.backups()}, {"copy", "restore"})

    def test_undo_can_be_undone(self):
        self.put(m.BT_DIR, KEY, 1000)
        self.put(self.mint, KEY, 1000)
        self.put(self.debian, OTHER, 9000)
        self.align()
        self.undo([b["id"] for b in self.backups()])
        self.assertEqual(self.key(m.BT_DIR), KEY)
        self.undo([b["id"] for b in self.backups() if b["what"] == "restore"])
        self.assertEqual(self.key(m.BT_DIR), OTHER)

    def test_undo_a_deletion_brings_back_all_the_files(self):
        self.device(self.mint)
        (self.mint / AD / DEV / "attributes").write_text("services")
        self.request(m.cmd_delete_json, system=self.ident("Mint"))
        self.assertFalse((self.mint / AD / DEV).exists())
        plan, res = self.undo([self.backups()[0]["id"]])
        self.assertEqual([(i["action"], i["name"]) for i in plan], [("add", "Pad")])
        self.assertEqual(res["errors"], [])
        folder = self.mint / AD / DEV
        self.assertEqual((folder / "info").read_text(), INFO)
        self.assertEqual((folder / "attributes").read_text(), "services")
        self.assertEqual([p.stat().st_mode & 0o777 for p in (folder, folder / "info")],
                         [0o700, 0o600])

    def test_devices_paired_later_are_left_alone(self):
        self.put(self.debian, KEY, 1000)
        self.align()
        self.put(m.BT_DIR, OTHER, 9000, MOUSE)
        here = next(b["id"] for b in self.backups() if b["system"] == "linux")
        plan, _res = self.undo([here])
        self.assertEqual({i["mac"]: i["chosen"] for i in plan}, {DEV: True, MOUSE: False})
        self.assertIsNone(self.key(m.BT_DIR))
        self.assertEqual(self.key(m.BT_DIR, MOUSE), OTHER)

    @unittest.skipUnless(hivex, "hivex")
    def test_windows_gets_back_only_its_bluetooth_keys(self):
        """With the real library and a real registry file."""
        path = self.windows() / m.HIVE_PATH
        empty_hive(path)
        with mock.patch.dict(sys.modules, {"hivex": hivex}):
            h = hivex.Hivex(str(path), write=True)
            node = h.root()
            h.node_set_value(h.node_add_child(node, "Select"),
                             {"key": "Current", "t": 4, "value": b"\1\0\0\0"})
            for part in ("ControlSet001", "Services", "BTHPORT", "Parameters", "Keys"):
                node = h.node_add_child(node, part)
            ad = h.node_add_child(node, "aabbccddeeff")
            h.node_set_value(ad, {"key": "CentralIRK", "t": 3, "value": b"\x99" * 16})
            h.node_set_value(ad, {"key": "112233445566", "t": 3, "value": b"\x11" * 16})
            le = h.node_add_child(ad, "c10000000001")
            h.node_set_value(le, {"key": "LTK", "t": 3, "value": b"\x33" * 16})
            h.node_set_value(le, {"key": "Unknown", "t": 4, "value": b"\7\0\0\0"})
            h.commit(None)
            del h

            before = m.WinReg(path)
            saved = {mac: before.raw_device(AD, mac) for mac in (DEV, MOUSE)}
            self.assertEqual(len(saved[MOUSE][1]), 2)
            self.put(m.BT_DIR, KEY, 9e9)
            m.linux_write(AD, MOUSE, "Mouse", "le", LE)
            os.utime(m.BT_DIR / AD / MOUSE / "info", (9e9, 9e9))
            win = self.ident("Windows")
            res = self.send(m.cmd_apply_json, {"requests": [
                {"adapter": AD, "mac": mac, "from": "linux", "to": win} for mac in (DEV, MOUSE)]})
            self.assertEqual((len(res["ok"]), res["errors"]), (2, []))
            self.assertEqual(m.WinReg(path).read_all()[AD][DEV]["classic"], KEY)
            # Windows goes on with its life, then the copy is undone
            h = hivex.Hivex(str(path), write=True)
            h.node_set_value(h.root(), {"key": "Later", "t": 4, "value": b"\1\0\0\0"})
            h.commit(None)
            del h
            plan, res = self.undo([self.backups()[0]["id"]])
            self.assertEqual([i["action"] for i in plan], ["replace"] * 2)
            self.assertEqual(res["errors"], [])
            after = m.WinReg(path)
            for mac, values in saved.items():
                self.assertEqual(after.raw_device(AD, mac), values)
            self.assertIsNotNone(after._val(after.h.root(), "Later"))
            adapter = after._adapter(AD)
            self.assertEqual(after._val(adapter, "CentralIRK")[1], b"\x99" * 16)

    def test_backup_of_an_older_version(self):
        self.put(self.mint, KEY, 1000)
        self.request(m.cmd_delete_json, system=self.ident("Mint"))
        self.put(self.mint, OTHER, 9000, MOUSE)
        for p in m.BACKUPS.glob("meta.*"):
            p.unlink()
        backup, = self.backups()
        self.assertEqual((backup["what"], backup["devices"]), (None, []))
        plan, _res = self.undo([backup["id"]])
        self.assertEqual({i["mac"]: i["chosen"] for i in plan}, {DEV: True, MOUSE: False})

    def test_bad_requests_change_nothing(self):
        self.put(self.mint, KEY, 1000)
        for req in ({"backups": ["../../etc/passwd"], "devices": None}, {"backups": "x"},
                    {"backups": [1], "devices": None}, {"backups": [], "devices": [1]}, []):
            res = self.send(m.cmd_restore_json, req)
            self.assertEqual((res["plan"], len(res["errors"])), ([], 1), req)

    def test_damaged_backup(self):
        self.put(self.mint, KEY, 1000)
        self.request(m.cmd_delete_json, system=self.ident("Mint"))
        name = self.backups()[0]["id"]
        (m.BACKUPS / name).write_bytes(b"broken")
        res = self.send(m.cmd_restore_json, {"backups": [name], "devices": None})
        self.assertIn("cannot be read", res["errors"][0])

    def test_state_file_lists_the_backups_without_keys(self):
        self.put(self.mint, KEY, 1000)
        self.request(m.cmd_delete_json, system=self.ident("Mint"))
        text = m.STATE.read_text()
        self.assertEqual(json.loads(text)["backups"][0]["devices"], [[AD, DEV, "Pad"]])
        self.assertNotIn(KEY, text)

    def test_import_can_be_undone(self):
        self.put(m.BT_DIR, KEY, 1000)
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps({
                "format": "bt-sync-keys", "version": 1, "adapters": {
                    AD: {MOUSE: {"name": "Mouse", "classic": None, "le": LE}}}}))), \
                contextlib.redirect_stdout(io.StringIO()):
            m.cmd_import_keys(type("A", (), {"dry_run": False, "overwrite": False, "json": True}))
        self.assertIn(MOUSE, m.linux_read()[AD])
        self.undo([self.backups()[0]["id"]])
        self.assertEqual(list(m.linux_read()[AD]), [DEV])

    def test_terminal(self):
        self.put(m.BT_DIR, KEY, 1000)
        self.put(self.mint, OTHER, 9000)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            with mock.patch("builtins.input", return_value="n"):
                self.assertEqual(m.main(["align"]), 0)
            self.assertEqual(self.key(m.BT_DIR), KEY)
            self.assertEqual(m.main(["align", "-y"]), 0)
            self.assertEqual(self.key(m.BT_DIR), OTHER)
            name = next(b["id"] for b in self.backups() if b["system"] == "linux")
            self.assertEqual(m.main(["backups"]), 0)
            self.assertIn(name, out.getvalue())
            self.assertEqual(m.main(["restore", name, "-y"]), 0)
        self.assertEqual(self.key(m.BT_DIR), KEY)


if __name__ == "__main__":
    unittest.main()
