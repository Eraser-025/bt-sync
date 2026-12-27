# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""The other systems of the computer: fake partitions, which are only folders."""
import contextlib
import io
import json
import os
import sys
import tarfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_backend import AD, DEV, KEY, LE, FakeBluez, FakeHivex, fake_hive  # noqa: E402

from btsync import backend as m  # noqa: E402

MOUSE = "C1:00:00:00:00:01"
OTHER = "0F" * 16
INFO = ("[General]\nName=Pad\nClass=0x000508\nSupportedTechnologies=BR/EDR;LE;\nTrusted=true\n"
        "Blocked=false\nServices=00001124-0000-1000-8000-00805f9b34fb;\nAddressType=public\n\n"
        "[LinkKey]\nKey=" + KEY + "\nType=8\nPINLength=0\n\n"
        "[LongTermKey]\nKey=" + "A" * 32 + "\nAuthenticated=0\nEncSize=16\nEDiv=5\nRand=6\n\n"
        "[SlaveLongTermKey]\nKey=" + "B" * 32 + "\nAuthenticated=0\nEncSize=16\nEDiv=7\nRand=8\n\n"
        "[DeviceID]\nSource=2\nVendor=1356\n")


class Computer(FakeBluez):
    """A running Linux (BT_DIR) and any number of other partitions."""

    def setUp(self):
        super().setUp()
        self.parts, self.options = [], {}
        m.refresh_state = self.saved["refresh_state"]
        m.run = self.fake_run
        self.calls = []
        for name, value in (("MACHINE_ID", self.tmp / "machine-id"), ("LINUX", "Runner"),
                            ("IGNORED", self.tmp / "ignored.json")):
            patch = mock.patch.object(m, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        m.MACHINE_ID.write_text("0" * 32 + "\n")
        hivex = type(sys)("hivex")
        hivex.Hivex = FakeHivex
        patch = mock.patch.dict(sys.modules, {"hivex": hivex})
        patch.start()
        self.addCleanup(patch.stop)

        fake = self

        class FakeMount(m.Mount):
            def _mount(self, in_use):
                self.root = Path(self.part["folder"])
                self.default = self.part.get("default", "")
                fake.calls.append(("mount", self.part["path"], self.rw))
        patch = mock.patch.object(m, "Mount", FakeMount)
        patch.start()
        self.addCleanup(patch.stop)

    def fake_run(self, cmd, **_kw):
        self.calls.append(tuple(cmd))
        out = ""
        if cmd[0] == "lsblk":
            out = json.dumps({"blockdevices": self.parts})
        elif cmd[0] == "findmnt":
            out = self.options.get(cmd[-1], "rw,relatime")
        return type("R", (), {"returncode": 0, "stdout": out, "stderr": ""})

    def partition(self, name, fstype="ext4", **more):
        folder = self.tmp / name
        folder.mkdir()
        self.parts.append(dict({"path": "/dev/" + name, "fstype": fstype, "uuid": "U-" + name,
                                "label": None, "mountpoint": None, "folder": str(folder)}, **more))
        return folder

    def linux(self, root, name="Linux Mint 22.1", machine="1" * 32, bluetooth="var/lib/bluetooth"):
        (root / "usr/lib").mkdir(parents=True)
        (root / "etc").mkdir()
        (root / "usr/lib/os-release").write_text('NAME="X"\nPRETTY_NAME="%s"\n' % name)
        (root / "etc/os-release").symlink_to("../usr/lib/os-release")
        if machine:
            (root / "etc/machine-id").write_text(machine + "\n")
        if bluetooth:
            (root / bluetooth / AD).mkdir(parents=True)
            return root / bluetooth
        return None

    def device(self, bt, mac=DEV, text=INFO):
        (bt / AD / mac).mkdir()
        (bt / AD / mac / "info").write_text(text)

    def windows(self, name="win", **more):
        folder = self.partition(name, "ntfs", **more)
        (folder / "Windows/System32/config").mkdir(parents=True)
        hive = folder / "Windows/System32/config/SYSTEM"
        hive.write_text("fake")
        fake_hive(str(hive))
        return folder

    def names(self):
        return [s.name for s in m.find_systems().systems]

    def request(self, command, **fields):
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps({"requests": [
                dict({"adapter": AD, "mac": DEV}, **fields)]}))), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            command(None)
        return json.loads(out.getvalue())

    def ident(self, name):
        return next(s.id for s in m.find_systems().systems if s.name == name)


class TestFinding(Computer):
    def test_windows_comes_first_and_data_partitions_are_ignored(self):
        self.linux(self.partition("sda1"))
        self.partition("sda2")                      # data
        self.partition("sda3", "vfat")
        self.windows()
        self.assertEqual(self.names(), ["Runner", "Windows", "Linux Mint 22.1"])
        self.assertFalse(any(c[2] for c in self.calls if c[0] == "mount"))    # all read-only

    def test_no_other_system(self):
        self.partition("sda1", "BitLocker")
        self.parts.append({"path": "/dev/sda2", "fstype": "crypto_LUKS"})
        found = m.find_systems()
        self.assertEqual(len(found.systems), 1)
        for word in ("No other system", "BitLocker", "locked"):
            self.assertIn(word, str(found.error))

    def test_locked_disk_is_a_note_and_an_unlocked_one_is_read(self):
        folder = self.partition("luks", "ext4")
        self.linux(folder)
        self.parts = [{"path": "/dev/sda2", "fstype": "crypto_LUKS", "children": self.parts},
                      {"path": "/dev/sda3", "fstype": "crypto_LUKS"}]
        found = m.find_systems()
        self.assertEqual([s.name for s in found.systems], ["Runner", "Linux Mint 22.1"])
        self.assertIsNone(found.error)
        self.assertIn("locked", str(found.notes))

    def test_removable_disks_are_ignored(self):
        self.linux(self.partition("sdb1", rm=True))
        self.assertEqual(self.names(), ["Runner"])

    def test_btrfs_subvolumes_without_snapshots(self):
        top = self.partition("sda1", "btrfs")
        self.linux(top / "@", "Arch Linux")
        self.linux(top / "@fedora", "Fedora Linux 43 (Workstation Edition)", "2" * 32)
        self.linux(top / "@.old", "Arch Linux")                 # same machine id: a copy
        self.linux(top / ".snapshots/1/snapshot", "Snap", "3" * 32)
        self.linux(top / "timeshift-btrfs/snapshots/x/@", "Shift", "4" * 32)
        (top / "@home").mkdir()
        self.assertEqual(self.names(), ["Runner", "Arch Linux", "Fedora Linux 43"])

    def test_running_system_and_its_copies_are_not_listed(self):
        top = self.partition("sda1", "btrfs")
        self.linux(top / "@", "Runner", "0" * 32)
        self.assertEqual(self.names(), ["Runner"])

    def test_default_subvolume_and_var_from_fstab(self):        # openSUSE
        top = self.partition("sda1", "btrfs", default="@/.snapshots/1/snapshot")
        root = top / "@/.snapshots/1/snapshot"
        self.linux(root, "openSUSE Tumbleweed", bluetooth=None)
        (root / "etc/fstab").write_text(
            "UUID=U-sda1 / btrfs defaults 0 0\nUUID=U-sda1 /var btrfs subvol=/@/var 0 0\n")
        (top / "@/var/lib/bluetooth" / AD).mkdir(parents=True)
        self.device(top / "@/var/lib/bluetooth")
        s = m.find_systems().systems[1]
        self.assertEqual((s.name, list(s.devices[AD])), ("openSUSE Tumbleweed", [DEV]))

    def test_ostree(self):                                      # Bazzite, Silverblue
        top = self.partition("sda1", "btrfs")
        deploy = top / "root/ostree/deploy/default/deploy"
        self.linux(deploy / "old.0", "Bazzite 42", bluetooth=None)
        self.linux(deploy / "new.0", "Bazzite 43 (FROM Fedora Kinoite)", bluetooth=None)
        os.utime(deploy / "old.0", (1, 1))
        bt = top / "root/ostree/deploy/default/var/lib/bluetooth"
        (bt / AD).mkdir(parents=True)
        self.device(bt)
        systems = m.find_systems().systems
        self.assertEqual([s.name for s in systems], ["Runner", "Bazzite 43"])
        self.assertEqual(list(systems[1].devices[AD]), [DEV])

    def test_var_elsewhere_and_bluetooth_never_used(self):
        a, b = self.partition("sda1"), self.partition("sda2")
        self.linux(a, "A", "1" * 32)
        (a / "etc/fstab").write_text("UUID=else /var ext4 defaults 0 2\n")
        self.linux(b, "B", "2" * 32, bluetooth=None)
        found = m.find_systems()
        self.assertIn("another partition", str(found.systems[1].problem))
        self.assertIn("never used", str(found.systems[2].problem))

    def test_same_name_twice(self):
        for n, more in (("sda1", "1"), ("sda2", "2")):
            self.linux(self.partition(n), "Linux Mint 22.1", more * 32)
        self.windows("sdb1")
        self.windows("sdb2")
        self.assertEqual(self.names(), ["Runner", "Windows (sdb1)", "Windows (sdb2)",
                                        "Linux Mint 22.1 (sda1)", "Linux Mint 22.1 (sda2)"])

    def test_two_systems_without_machine_id(self):
        self.linux(self.partition("sda1"), "A", None)
        self.linux(self.partition("sda2"), "B", None)
        self.assertEqual(self.names(), ["Runner", "A", "B"])

    def test_links_never_leave_the_partition(self):
        secret = self.tmp / "secret"
        (secret / AD).mkdir(parents=True)
        self.device(secret)
        root = self.partition("sda1")
        bt = self.linux(root)
        (bt / AD / DEV).symlink_to(secret / AD / DEV)
        (bt / AD / MOUSE).mkdir()
        (bt / AD / MOUSE / "info").symlink_to(secret / AD / DEV / "info")
        self.assertEqual(m.find_systems().systems[1].devices, {AD: {}})
        with self.assertRaises(m.BtSyncError):
            m.linux_write(AD, DEV, "x", "classic", KEY, base=bt)
        (root / "up").symlink_to("../../../etc/passwd")
        self.assertIsNone(m.resolve_inside(root, "up"))

    def test_unexpected_failure_of_a_partition_does_not_stop_the_scan(self):
        self.linux(self.partition("sda1"), "A")
        self.parts.insert(0, {"path": "/dev/bad", "fstype": "ext4", "folder": "/nonexistent",
                              "uuid": "z"})
        found = m.find_systems()
        self.assertEqual([s.name for s in found.systems], ["Runner", "A"])

    def test_state_has_every_pair_and_no_key(self):
        self.device(self.linux(self.partition("sda1")))
        self.windows()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(m.refresh_state())
        text = m.STATE.read_text()
        st = json.loads(text)
        self.assertEqual(len(st["systems"]), 3)
        self.assertEqual(len(st["pairs"]), 3)
        for secret in (KEY, "A" * 32, "B" * 32, "11" * 16, "33" * 16):
            self.assertNotIn(secret.lower(), text.lower())


class TestCopying(Computer):
    def setUp(self):
        super().setUp()
        self.mint = self.linux(self.partition("sda1"))

    def test_from_another_linux_is_a_faithful_copy(self):
        self.device(self.mint)
        res = self.request(m.cmd_apply_json, **{"from": self.ident("Linux Mint 22.1"), "to": "linux"})
        self.assertEqual(res["errors"], [])
        self.assertEqual(len(res["ok"]), 2)
        self.assertIn("bluetooth-linux.", res["backup"])
        new, old = m._cp(), m._cp()
        new.read_string(self.info())
        old.read_string(INFO)
        for section in ("LinkKey", "LongTermKey", "SlaveLongTermKey", "DeviceID"):
            self.assertEqual(dict(new[section]), dict(old[section]))
        self.assertEqual(new["General"]["Services"], old["General"]["Services"])
        self.assertEqual(new["General"]["SupportedTechnologies"], "BR/EDR;LE;")
        self.assertIn(("systemctl", "stop", "bluetooth.service"), self.calls)
        self.assertFalse(any(c[2] for c in self.calls if c[0] == "mount"))

    def test_to_another_linux_makes_a_backup_and_leaves_bluetooth_alone(self):
        self.device(self.mint, text=INFO.replace(KEY, OTHER).replace("Name=Pad", "Name=Old"))
        m.linux_write(AD, DEV, "Pad", "classic", KEY)
        res = self.request(m.cmd_apply_json, **{"from": "linux", "to": self.ident("Linux Mint 22.1")})
        self.assertEqual(res["errors"], [])
        text = (self.mint / AD / DEV / "info").read_text()
        self.assertIn("Key=" + KEY, text)
        self.assertNotIn(OTHER, text)
        self.assertIn("Name=Old", text)
        self.assertIn("A" * 32, text)                   # the LE key was not asked for
        with tarfile.open(res["backup"]) as tar:
            old = tar.extractfile("bluetooth/%s/%s/info" % (AD, DEV)).read().decode()
        self.assertIn(OTHER, old)
        self.assertEqual(os.stat(res["backup"]).st_mode & 0o777, 0o600)
        self.assertFalse(any(c[0] == "systemctl" for c in self.calls))

    def test_between_two_systems_that_are_off(self):
        win = self.windows()
        res = self.request(m.cmd_apply_json, **{"from": self.ident("Windows"),
                                                "to": self.ident("Linux Mint 22.1")})
        self.assertEqual(res["errors"], [])
        self.assertIn("Key=" + "11" * 16, (self.mint / AD / DEV / "info").read_text())
        self.assertEqual(m.linux_read(), {AD: {}})
        writes = [c[1] for c in self.calls if c[0] == "mount" and c[2]]
        self.assertEqual(writes, ["/dev/sda1"])         # Windows only read
        self.device(self.mint, MOUSE)
        res = self.request(m.cmd_apply_json, mac=MOUSE, **{
            "from": self.ident("Linux Mint 22.1"), "to": self.ident("Windows")})
        self.assertEqual(res["errors"], [])
        self.assertIn("SYSTEM.", res["backup"])
        devs = m.WinReg(win / m.HIVE_PATH).read_all()[AD][MOUSE]
        self.assertEqual((devs["classic"], devs["le"]["ltk"]), (KEY, "A" * 32))

    def test_nothing_is_written_to_a_hibernated_system(self):
        self.device(self.mint)
        ident = self.ident("Linux Mint 22.1")
        m.linux_write(AD, MOUSE, "Mouse", "le", LE)
        root = self.mint.parents[2]
        cases = [lambda: self.parts.append({"path": "/dev/sda9", "fstype": "swsuspend"})]

        def swap_file():
            self.parts.pop()
            (root / "etc/fstab").write_text("/swapfile none swap sw 0 0\n")
            (root / "swapfile").write_bytes(b"\0" * 4086 + b"S1SUSPEND\0")
        cases.append(swap_file)
        for prepare in cases:
            prepare()
            self.calls.clear()
            for res in (self.request(m.cmd_apply_json, mac=MOUSE, **{"from": "linux", "to": ident}),
                        self.request(m.cmd_delete_json, system=ident)):
                self.assertEqual(res["ok"], [])
                self.assertIn("hibernated", res["errors"][0])
            self.assertFalse(any(c[2] for c in self.calls if c[0] == "mount"))
        # reading from it is fine
        self.assertEqual(self.request(m.cmd_apply_json, **{"from": ident, "to": "linux"})["errors"], [])

    def test_swap_in_use_is_not_a_hibernation(self):
        self.parts.append({"path": "/dev/sda9", "fstype": "swsuspend", "mountpoint": "[SWAP]"})
        self.assertIsNone(m.find_systems().systems[1].locked)

    def test_read_only_partition(self):
        self.device(self.mint)
        ident = self.ident("Linux Mint 22.1")
        self.options[str(self.mint.parents[2])] = "ro,relatime"
        res = self.request(m.cmd_delete_json, system=ident)
        self.assertIn("read-only", res["errors"][0])
        self.assertTrue((self.mint / AD / DEV / "info").exists())

    def test_delete_from_another_linux(self):
        self.device(self.mint)
        self.device(self.mint, MOUSE)
        res = self.request(m.cmd_delete_json, system=self.ident("Linux Mint 22.1"))
        self.assertEqual((len(res["ok"]), res["errors"]), (1, []))
        self.assertFalse((self.mint / AD / DEV).exists())
        self.assertTrue((self.mint / AD / MOUSE).exists())

    def test_unknown_system(self):
        res = self.request(m.cmd_apply_json, **{"from": "linux", "to": "../../etc"})
        self.assertEqual((res["ok"], len(res["errors"])), ([], 1))

    def test_old_backups_are_pruned(self):
        ident = self.ident("Linux Mint 22.1")
        m.ensure_dirs()
        prefix = "bluetooth-" + ident.split(":")[1]
        for n in range(9):
            (m.BACKUPS / f"{prefix}.2020010{n}-000000.tar.gz").write_text("x")
        self.device(self.mint)
        res = self.request(m.cmd_delete_json, system=ident)
        left = sorted(p.name for p in m.BACKUPS.iterdir() if not p.name.startswith("meta."))
        self.assertEqual(len(left), m.CFG["keep_backups"])
        self.assertIn(os.path.basename(res["backup"]), left)


class TestTerminal(Computer):
    def run_cmd(self, *args, answers=()):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch("builtins.input", side_effect=list(answers)):
            code = m.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def setUp(self):
        super().setUp()
        self.mint = self.linux(self.partition("sda1"))
        self.device(self.mint)

    def test_systems_and_status(self):
        self.windows()
        code, out, _err = self.run_cmd("systems")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 3)
        self.assertIn("Runner <-> Windows", self.run_cmd("status")[1])
        out = self.run_cmd("status", "--between", "windows", "mint")[1]
        self.assertIn("Windows <-> Linux Mint 22.1", out)
        self.assertIn("DIFFERENT", out)
        self.assertEqual(self.run_cmd("status", "--between", "windows", "windows")[0], 1)
        self.assertIn("no system called", self.run_cmd("status", "--between", "linux", "Suse")[2])

    def test_apply_copies_and_ignores(self):
        code, out, _err = self.run_cmd("apply", answers=["y", "i"])     # no Windows: with Mint
        self.assertEqual(code, 0, out)
        self.assertIn(KEY, self.info())
        self.assertNotIn("A" * 32, self.info())
        self.assertIn("Everything is in sync", self.run_cmd("status")[1])

    def test_delete(self):
        code, _out, _err = self.run_cmd("delete", "-y", "mint", DEV)
        self.assertEqual(code, 0)
        self.assertFalse((self.mint / AD / DEV).exists())


if __name__ == "__main__":
    unittest.main()
