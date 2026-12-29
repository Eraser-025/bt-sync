# bt-sync

**Keep your Bluetooth devices paired on every system installed on your computer: Linux and Windows, or several Linux distributions.**

![bt-sync main window](docs/screenshot.png)

When you pair a Bluetooth device, the device and the computer agree on a secret
pairing key. The systems installed on a computer share the same Bluetooth
adapter but each keeps its own copy of that key, so pairing on one system breaks
the pairing on the others.
You end up re-pairing your headphones, mouse or controller every time you
switch OS.

bt-sync reads the pairing keys of all the systems (BlueZ on Linux and the
`SYSTEM` registry hive on Windows), shows the differences between two of them
and copies the keys in the direction you choose. After that, the device works on
both systems without pairing it again.

- Tray app that tells you when something is out of sync
- Bluetooth Classic (BR/EDR) and Bluetooth Low Energy (LE) devices
- Copies keys between any two systems, in both directions: Linux ↔ Windows,
  Linux ↔ another Linux, even between two systems that are not running
- Works with or without Windows
- Deletes the pairing of a device from any of the systems
- When the keys differ, it tells you **which one is newer** and suggests the
  right direction
- **Key backup**: export the Linux pairing keys to a file and import them after
  reinstalling Linux, or into another Linux system on the same computer
- Translated into English, Italian, German, Spanish, French, Portuguese, Brazilian
  Portuguese, Russian, Simplified Chinese, Japanese and Arabic. It follows the
  system language, and you can change it in the settings (⚙) or **add another
  language** there, translated with your own AI key
- A background scan mounts the other systems **read-only**; a partition is only
  mounted read-write when you ask to copy keys *to* that system or to delete them
- Backs up the Windows registry, or the keys of the other Linux, before every
  write
- No hardcoded partitions or devices: the installed systems and the Bluetooth
  adapters are detected automatically

## Supported systems

| Distribution | Package |
|---|---|
| Arch Linux, CachyOS, EndeavourOS, Manjaro | [manual installation](#manual-installation) |
| Debian 12+, Ubuntu 22.04+, Linux Mint 21+, Pop!_OS, Zorin OS | `.deb` from the [releases page](https://github.com/Eraser-025/bt-sync/releases) |
| Fedora 43+ | `.rpm` from the [releases page](https://github.com/Eraser-025/bt-sync/releases) |
| openSUSE Tumbleweed, Leap 16 | the same `.rpm` as Fedora |
| Bazzite, Fedora Silverblue / Kinoite (atomic) | `.rpm` installed with `rpm-ostree` |

Windows 10 and 11 are supported. The Windows partition must be NTFS and **not
encrypted with BitLocker**.

Other Linux distributions are found on ext4, btrfs, xfs and f2fs partitions,
with or without LVM, including the atomic ones (Bazzite, Silverblue). See
[Other Linux systems](#other-linux-systems) for the limits.

bt-sync needs Python 3.8+, PyQt6 (PyQt5 is used automatically where PyQt6 is
not available, e.g. Ubuntu 22.04 / Mint 21), the SVG plugin of Qt, hivex, BlueZ,
polkit and systemd.
The packages install all of them.

## Installation

### Arch Linux and derivatives

There is no AUR package yet: new AUR accounts are closed for now. Use the
[manual installation](#manual-installation).

### Debian, Ubuntu, Linux Mint, Pop!_OS, Zorin OS

Download `bt-sync_<version>-1_all.deb` from the
[latest release](https://github.com/Eraser-025/bt-sync/releases/latest), then:

```sh
sudo apt install ./bt-sync_*_all.deb
```

The background scan is enabled automatically.

### Fedora

Download `bt-sync-<version>-1.fc<NN>.noarch.rpm` from the
[latest release](https://github.com/Eraser-025/bt-sync/releases/latest), then:

```sh
sudo dnf install ./bt-sync-*.noarch.rpm
```

### openSUSE Tumbleweed and Leap 16

Download the same `.rpm` as for Fedora from the
[latest release](https://github.com/Eraser-025/bt-sync/releases/latest), then:

```sh
sudo zypper install --allow-unsigned-rpm ./bt-sync-*.noarch.rpm
```

openSUSE blocks the kernel drivers of some file systems. Windows partitions are
read with `ntfs-3g`, which is installed together with bt-sync; other Linux
systems on **f2fs** partitions are reported as not readable. The transactional
editions (MicroOS, Aeon, Kalpa) are not supported.

### Bazzite, Silverblue, Kinoite and other Fedora Atomic desktops

These systems have a read-only `/usr`, so bt-sync is layered with
`rpm-ostree`, which also installs its dependencies (`python3-pyqt6`,
`python3-hivex`). Download the `.rpm` from the
[latest release](https://github.com/Eraser-025/bt-sync/releases/latest), then:

```sh
sudo rpm-ostree install --apply-live ./bt-sync-*.noarch.rpm
sudo bt-sync setup
```

`--apply-live` makes bt-sync usable right away, **without rebooting**; the
package also stays installed after the next reboot. If rpm-ostree refuses to
apply it live (for example because a system update is already waiting for a
reboot), run the same command without `--apply-live` and reboot.

### Enabling the background scan

On Arch, Fedora, openSUSE and Bazzite, packages do not enable services by themselves.
The first time you open bt-sync it offers an **Enable now** button. You can
also run:

```sh
sudo bt-sync setup
# same as: sudo systemctl enable --now bt-sync-scan.timer bt-sync-scan.path
```

### Manual installation

You need `make`, plus the runtime dependencies listed above.

```sh
git clone https://github.com/Eraser-025/bt-sync.git
cd bt-sync
sudo make PREFIX=/usr/local install
sudo bt-sync setup
```

Uninstall with `sudo make PREFIX=/usr/local uninstall`.

To install from source *and* keep bt-sync up to date with a single command,
use `bt-sync-update` instead: it clones the repository to
`~/.local/src/bt-sync`, builds it and installs it to `/usr/local`; the next
runs download only the new commits. The app's update check (see
[Updates](#updates)) also works with this kind of installation.

```sh
curl -fsSLO https://raw.githubusercontent.com/Eraser-025/bt-sync/main/bt-sync-update
sh bt-sync-update
```

## Usage

### Recommended workflow

The pairing key that counts is the one from the system where you paired the
device **last**: copy *from* that system. bt-sync shows it with a ★ when it
can tell from the timestamps.

1. Pair the device on Linux.
2. Boot Windows and pair the device there too (this invalidates the Linux key).
3. Shut down Windows (see [Fast Startup](#fast-startup-and-hibernation)) and
   boot Linux.
4. Open **Bluetooth Sync**, select the device in the *Windows* list and press
   **←** to copy the Windows key to Linux.

Copying in the other direction (**→**, Linux to Windows) works as well. It is
handy when you pair a new device on Linux and want it on Windows without
pairing it again there.

With two Linux distributions it is the same: pair the device on both, boot the
one where you did **not** pair it last, and copy the key from the other list.

### The window

With **three or more systems**, a menu above each list chooses the system it
shows. The left one starts as the running system and the right one as Windows
(or the first other system); bt-sync remembers your choice on the right. You can
also choose two systems that are not running, for example to copy from Windows to
Linux Mint while you are using Fedora. With two systems there are no menus.

| Mark | Meaning |
|------|---------|
| ✔ | In sync on both systems |
| → | Paired on one system only (or only partly synced) |
| ⚠ | Paired on both systems with **different** keys: the arrow overwrites the other side |
| ★ | The newer of two different keys: this is probably the one to copy |

Select devices in one list and press the arrow that starts from that list. The
suggested arrow is highlighted, and bt-sync warns you if you are about to
overwrite a newer key with an older one.

**Delete…** (under each list) removes the pairing of the selected devices from
that system only; you can then pair them again or copy the key from the other
system. On Windows only the pairing keys are removed: Windows may keep listing
the device in its Bluetooth settings, so remove it there too if needed.

Between two Linux systems the ★ is only a hint: BlueZ may update the date of a
key without a new pairing.

Devices you never want to sync can be moved to the **Archive**. bt-sync then
ignores them and stops notifying you about them. Notifications are about the
differences between the running system and the others; those between two systems
that are not running are only shown in the window.

Copying keys requires your administrator password (polkit). When keys are
copied to the running Linux, the Bluetooth service restarts, so connected devices
drop for a moment.

### Align all and Undo

**Align all…** puts the same keys on all the systems in one go. It lists the
devices that differ, the system each key is copied from (the newest one) and
where it goes. Change the source or untick a device if needed, then confirm. A
device is left unticked when the dates are not reliable: Windows, for example, has a
single date for all its Classic keys. Archived devices and systems that cannot be
written to are left out.

**Undo…** lists the changes made by bt-sync (copies, deletions, imports), the last
one first, and puts back the keys as they were before. A change to several systems
is undone on all of them. You choose the devices before anything is written, and
devices paired after that change are left alone. On Windows only the Bluetooth
keys go back, not the rest of the registry. The last five changes of each system
are kept (`keep_backups` in the [configuration](#configuration)).

### Settings (⚙)

![bt-sync settings](docs/settings.png)

- **Devices**: desktop notifications and the backup of the pairing keys (below).
- **General**: start hidden in the tray at login, and what closing the window does.
- **Appearance**: the color theme (Cyberpunk, its light version, four others, or the
  colors of your desktop), one theme by day and one by night, themes of your own,
  text size, title bar and **language**. *More languages…* gets new and corrected
  translations from GitHub, and adds a language translated by an AI service (Gemini,
  Groq, Mistral, DeepL…) with your own key, which stays in the keyring of your
  desktop. A new language is used from the next time you open the app.
- **Protection** (off by default): opening the window can ask for a password, a FIDO2
  security key (YubiKey, Token2…) or both, with a recovery code. It keeps out who uses
  your computer for a moment; the administrator password is still needed to copy keys.
  Security keys need the tools of libfido2 (package `fido2-tools`, `libfido2` on Arch,
  `libfido2-utils` on openSUSE).
- **Version**: automatic and manual check for updates.
- **Pairing keys backup**: *Export keys…* saves the pairing keys of this Linux
  system to a file (readable only by you). *Import keys…* restores them, for
  example after reinstalling Linux or on another Linux system installed on the
  same computer. Keys only work with the same Bluetooth adapter, and the
  import shows what will change before doing it.

> [!CAUTION]
> A key backup contains the secret pairing keys of your devices. Keep it
> private.

### Updates

Every time the app starts it checks GitHub for a newer version (you can turn
this off in the settings) and, if there is one, asks whether to update now.
You can also check by hand with **Check for updates…** in the tray menu or in
the settings.

- `.deb` and `.rpm` packages: the new package is downloaded from the latest
  GitHub release, checked against the release's `SHA256SUMS` file and
  installed with `apt-get`, `dnf` or `zypper`; the system asks for the administrator
  password, then bt-sync restarts.
- Installed with `bt-sync-update` (source, `/usr/local`): the app runs
  `bt-sync-update` from `~/.local/src/bt-sync`.
- AUR, Fedora Atomic and manual installations: the app tells you that a new
  version is out and how to install it.

In a terminal: `bt-sync-gui --check-update`, or `bt-sync-gui --update` to
install it. The update check runs as your user; only the installation itself
needs the administrator password.

### Command line

```sh
sudo bt-sync systems                      # list the systems found
sudo bt-sync status                       # show the differences
sudo bt-sync apply                        # interactive sync in the terminal
sudo bt-sync status --between windows mint     # choose the two systems (also apply)
sudo bt-sync align                        # newest keys to all the systems (asks first)
sudo bt-sync backups                      # list the backups made before every change
sudo bt-sync restore NAME                 # undo a change (asks first)
sudo bt-sync scan                         # rescan now (what the timer does)
sudo bt-sync delete linux AA:BB:CC:DD:EE:FF    # delete a pairing from the running Linux
sudo bt-sync delete windows AA:BB:CC:DD:EE:FF  # ... from Windows, or another system
sudo bt-sync export-keys > keys.json      # back up the Linux pairing keys
sudo bt-sync import-keys --dry-run < keys.json
sudo bt-sync import-keys [--overwrite] < keys.json
bt-sync-gui --check-update                # is there a newer version?
bt-sync-gui --update                      # install it (asks first)
```

## Configuration

`/etc/bt-sync.conf`:

```ini
[bt-sync]
# Try this if an LE device connects after syncing but loses the pairing
# after a while: some Windows versions store the IRK byte-reversed.
reverse_irk = false
# Number of backups of each system kept in /var/lib/bt-sync/backups
keep_backups = 5
```

## Warnings — please read

> [!WARNING]
> bt-sync writes to the Windows registry when you copy keys to Windows. A
> backup of the `SYSTEM` hive is saved in `/var/lib/bt-sync/backups` before
> every write, but **use it at your own risk** and keep your own backups of
> important data. The same goes for Linux systems, the running one included: their
> Bluetooth keys are backed up in the same folder first.

### Fast Startup and hibernation

If Windows was hibernated or *Fast Startup* is enabled, the Windows partition
is left in a "dirty" state. Linux can then only mount it read-only, and
writing to it could corrupt it. bt-sync detects this and refuses to write to
Windows. To fix it, open an administrator prompt in Windows, run

```bat
powercfg /h off
```

and always use **Shut down** (not *Restart* into Linux) before booting Linux.
Reading Windows keys still works when the partition is read-only.

### BitLocker

bt-sync cannot read a BitLocker-encrypted Windows partition (Windows 11 often
enables *Device encryption* by default). It tells you when it finds one.

### Other Linux systems

- Shut the other system down normally before switching. If it is **hibernated**,
  bt-sync reads its keys but refuses to write to its disk, which could damage it.
- A **locked encrypted disk** (LUKS) is reported, not opened: unlock it, then
  press *Refresh*.
- Bluetooth must have been turned on at least once on the other system.
- Snapshots (Timeshift, Snapper) and copies of a system already listed are left
  out, and so are systems on removable USB sticks.
- A system with `/var` on a separate partition is listed but cannot be read. ZFS
  and bcachefs are not supported.

### Same adapter

Keys are matched by the MAC address of the Bluetooth adapter. If your adapter
reports a different address on two systems, bt-sync has nothing to match.

### Permissions and what runs as root

- `bt-sync-scan.service` runs as **root** every 30 minutes (and when you press
  *Refresh*). It mounts the Windows and Linux partitions read-only under
  `/run/bt-sync`, one at a time and without touching their journal, reads the keys
  and unmounts them. Partitions you had already mounted are read where they are.
- It writes `/var/lib/bt-sync/state.json`, which is **world-readable** and
  contains device names, MAC addresses, the dates the keys changed and the list of
  the backups, but
  **never the keys**.
- `/var/lib/bt-sync/refresh.trigger` is **world-writable** so that the GUI can
  request a rescan: any local user can trigger a scan, nothing else.
- The GUI runs as your user. Copying, exporting and importing keys runs
  `bt-sync` as root through `pkexec` (polkit action
  `io.github.eraser025.btsync.apply`, administrator password required).
  When copying, the root helper only accepts *which* device to copy, *from* which
  system and *to* which one; it always looks for the systems and re-reads the keys
  itself.
- The backups in `/var/lib/bt-sync/backups` are readable by root only. They
  contain secrets from your other systems, so do not share them.

## Troubleshooting

- **"The background scan is not enabled"**: press *Enable now*, or run
  `sudo bt-sync setup`. Check the scan with `journalctl -u bt-sync-scan.service`.
- **"Windows is mounted read-only"**: see [Fast Startup](#fast-startup-and-hibernation).
- **An LE device pairs but disconnects after a while**: set
  `reverse_irk = true` in `/etc/bt-sync.conf`, then sync the device again.
- **Restore a registry backup** (from Linux, with Windows shut down): mount the
  Windows partition read-write and copy
  `/var/lib/bt-sync/backups/SYSTEM.<date>` over
  `Windows/System32/config/SYSTEM`.
- **Restore the keys of another Linux**: mount its partition read-write and extract
  the backup into its `/var/lib`:
  `sudo tar -xzf /var/lib/bt-sync/backups/bluetooth-<id>.<date>.tar.gz -C <mount point>/var/lib`
  (`sudo bt-sync systems` shows the id of each system).

## Translations

The translations live in [`po/`](po/) as standard gettext files; the app reads
them from `btsync/lang/`, which is written from there. To fix a translation, edit
`po/<language>.po` and open a pull request. To propose a new language, add it in the
settings (⚙ → *More languages…*), save it to a file and attach it to an issue.

## Development

```sh
python3 -m unittest discover -s tests   # unit tests (no root or hardware needed)
./bt-sync-gui                           # run the GUI from the source tree
BT_SYNC_STATE=docs/demo-state.json ./bt-sync-gui   # GUI with fake devices
```

Packages: `packaging/deb/build-deb.sh` and `packaging/rpm/build-rpm.sh` (also
run by GitHub Actions for every release).

## License

Copyright (C) 2026 Eraser-025

bt-sync is free software, released under the
[GNU General Public License v3.0 or later](LICENSE) (`GPL-3.0-or-later`). The fonts
Orbitron and Rajdhani are under the SIL Open Font License 1.1.

## Support

If bt-sync saved you some re-pairing, you can buy me a 1UP ☕

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/eraser117)

Ko-fi accepts PayPal and cards: <https://ko-fi.com/eraser117>
