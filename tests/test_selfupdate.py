# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""Tests of the updater (btsync/selfupdate.py): no network, no root, no
package manager.  GitHub is replaced by fake data and by a local git
repository in a temporary directory."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from btsync import i18n  # noqa: E402
from btsync import selfupdate as su  # noqa: E402


class TestVersions(unittest.TestCase):
    def test_compare(self):
        self.assertTrue(su.is_newer("1.0.10", "1.0.9"))
        self.assertTrue(su.is_newer("v1.1.0", "1.0.4"))
        self.assertFalse(su.is_newer("1.0.4", "1.0.4"))
        self.assertFalse(su.is_newer("1.0.3", "1.0.4"))

    def test_release_notes_bullets(self):
        body = "Intro\n\n- First change\n* Second change\nnot a bullet\n"
        self.assertEqual(su.notes_lines(body), ["First change", "Second change"])
        self.assertEqual(su.notes_lines(None), [])


class TestPackages(unittest.TestCase):
    ASSETS = {"bt-sync_1.1.0-1_all.deb": "u1", "bt-sync-1.1.0-1.fc43.noarch.rpm": "u2",
              "bt-sync-1.1.0-1.fc43.src.rpm": "u3", "SHA256SUMS": "u4"}

    def setUp(self):
        i18n.set_language("en")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp))

    def test_asset_for_each_system(self):
        self.assertEqual(su.pick_asset(self.ASSETS, su.asset_pattern("deb", "1.1.0")),
                         "bt-sync_1.1.0-1_all.deb")
        self.assertEqual(su.pick_asset(self.ASSETS, su.asset_pattern("rpm", "1.1.0")),
                         "bt-sync-1.1.0-1.fc43.noarch.rpm")     # not the .src.rpm
        with self.assertRaises(su.UpdateError):
            su.pick_asset(self.ASSETS, su.asset_pattern("deb", "1.2.0"))
        with self.assertRaises(su.UpdateError):
            su.asset_pattern("arch", "1.1.0")

    def _files(self, data, listed):
        pkg = self.tmp / "bt-sync_1.1.0-1_all.deb"
        pkg.write_bytes(data)
        sums = self.tmp / "SHA256SUMS"
        sums.write_text("{}  {}\n".format(hashlib.sha256(listed).hexdigest(), pkg.name))
        return pkg, sums

    def test_checksum_ok(self):
        su.verify(*self._files(b"package", b"package"))

    def test_checksum_wrong_or_missing(self):
        with self.assertRaises(su.UpdateError):
            su.verify(*self._files(b"tampered", b"package"))
        pkg, sums = self._files(b"package", b"package")
        sums.write_text("")
        with self.assertRaises(su.UpdateError):
            su.verify(pkg, sums)

    def test_install_command(self):
        saved = su.shutil.which
        self.addCleanup(setattr, su.shutil, "which", saved)
        su.shutil.which = lambda name: "/usr/bin/" + name if name in ("pkexec", "sudo",
                                                                      "dnf") else None
        pkg = Path("/tmp/x.rpm")
        self.assertEqual(su.install_command("deb", pkg, True),
                         ["pkexec", "apt-get", "install", "-y", str(pkg)])
        self.assertEqual(su.install_command("rpm", pkg, False),
                         ["sudo", "dnf", "install", "-y", str(pkg)])
        su.shutil.which = lambda name: "/usr/bin/" + name if name in ("pkexec",
                                                                      "zypper") else None
        self.assertEqual(su.install_command("rpm", pkg, True),       # openSUSE
                         ["pkexec", "zypper", "--non-interactive", "install",
                          "--allow-unsigned-rpm", str(pkg)])


class TestInstallMethod(unittest.TestCase):
    def setUp(self):
        self.saved = (su._PKG, su.PREFIX, su._owns, su.source_clone)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp))

    def tearDown(self):
        su._PKG, su.PREFIX, su._owns, su.source_clone = self.saved

    def _installed(self, prefix):
        su._PKG = Path(prefix) / "lib" / "bt-sync" / "btsync"
        su.PREFIX = Path(prefix)

    def test_source_tree_is_dev(self):
        su._PKG = Path(__file__).resolve().parents[1] / "btsync"
        self.assertEqual(su.install_method(), "dev")

    def test_usr_local(self):
        self._installed("/usr/local")
        su.source_clone = lambda: self.tmp
        self.assertEqual(su.install_method(), "source")
        su.source_clone = lambda: None
        self.assertEqual(su.install_method(), "manual")

    def test_packages(self):
        self._installed("/usr")
        su._owns = lambda cmd: cmd[0] == "dpkg-query"
        self.assertEqual(su.install_method(), "deb")
        su._owns = lambda cmd: cmd[0] == "pacman"
        self.assertEqual(su.install_method(), "arch")


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class TestSourceCheck(unittest.TestCase):
    """A local 'origin' repository stands in for GitHub."""

    def git(self, repo, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        return subprocess.run(["git", "-C", str(repo)] + list(args), check=True,
                              capture_output=True, text=True, env=env).stdout.strip()

    def commit(self, version, message):
        (self.origin / "btsync").mkdir(exist_ok=True)
        (self.origin / "btsync" / "__init__.py").write_text(
            '__version__ = "{}"\n'.format(version))
        self.git(self.origin, "add", "-A")
        self.git(self.origin, "commit", "-q", "-m", message)

    def setUp(self):
        i18n.set_language("en")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp))
        self.origin = self.tmp / "origin"
        self.origin.mkdir()
        self.git(self.origin, "init", "-q", "-b", "main")
        self.commit("1.0.4", "first")
        self.clone = self.tmp / "clone"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.clone)], check=True)
        self.saved_stamp = su.STAMP
        su.STAMP = self.tmp / "stamp"
        su.STAMP.write_text(self.git(self.clone, "rev-parse", "HEAD"))

    def tearDown(self):
        su.STAMP = self.saved_stamp

    def test_up_to_date(self):
        info = su._check_source(self.clone)
        self.assertFalse(info["available"])
        self.assertEqual(info["notes"], [])

    def test_new_commits(self):
        self.commit("1.1.0", "Check for updates from the app")
        info = su._check_source(self.clone)
        self.assertTrue(info["available"])
        self.assertEqual(info["latest"], "1.1.0")
        self.assertEqual(info["notes"], ["Check for updates from the app"])

    def test_pulled_but_not_installed(self):
        """A pull without a finished install still counts as an update."""
        self.commit("1.1.0", "new")
        self.git(self.clone, "pull", "-q", "--ff-only")
        self.assertTrue(su._check_source(self.clone)["available"])


if __name__ == "__main__":
    unittest.main()
