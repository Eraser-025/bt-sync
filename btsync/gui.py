# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option)
# any later version. See the LICENSE file for details.
"""
bt-sync-gui - system tray app to keep Bluetooth pairing keys in sync between
the systems installed on a computer (Linux distributions and Windows).

Runs as a normal user. It reads /var/lib/bt-sync/state.json (written
periodically by the root scan service) and runs "pkexec bt-sync ..." to copy,
export or import keys.

Usage:  bt-sync-gui                  open the window
        bt-sync-gui --tray           start hidden in the system tray
        bt-sync-gui --settings       open the window on the settings
        bt-sync-gui --options        print the simple settings as JSON
        bt-sync-gui --options notify=false ...   change them (used by launchers)
        bt-sync-gui --check-update   check GitHub for a newer version
        bt-sync-gui --update         install the newer version (asks first)
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import qt5

qt5.use()   # PyQt5 where there is no PyQt6: before everything else
from PyQt6.QtCore import QProcess, Qt, QTimer, QUrl
from PyQt6.QtGui import QBrush, QColor, QDesktopServices, QIcon, QPainter
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox,
                             QFileDialog, QFrame, QGroupBox, QHBoxLayout, QHeaderView,
                             QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                             QSystemTrayIcon, QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget)

from . import KOFI_URL, PROJECT_URL, __version__, align, i18n, os_name, selfupdate
from . import settings as _settings  # noqa: F401  (before base.temi: see there)
from .base import CONF, ICONA, NOME, avvio, impostazioni, temi
from .base.finestra_qt import FinestraBase
from .base.impostazioni_qt import casella
from .base.lingua import testi
from .base.opzioni import voce
from .base.pezzi_qt import dopo, etichetta
from .i18n import _, ngettext

# BT_SYNC_STATE lets developers point the GUI at a fake state file.
STATE = Path(os.environ.get("BT_SYNC_STATE") or "/var/lib/bt-sync/state.json")
TRIGGER = Path("/var/lib/bt-sync/refresh.trigger")
_PKG = Path(__file__).resolve().parent


def _find_helper():
    # The root backend: <prefix>/bin/bt-sync next to the installed package,
    # or the launcher in the source tree. Its path must match the polkit
    # policy, so it is never looked up in $PATH.
    for cand in (_PKG.parents[2] / "bin" / "bt-sync", _PKG.parent / "bt-sync"):
        if cand.is_file():
            return str(cand)
    return "/usr/bin/bt-sync"


HELPER = _find_helper()
POLL_MS = 10_000  # a plain stat() of the state file every 10 s: negligible cost
ENABLE_CMD = "sudo systemctl enable --now bt-sync-scan.timer bt-sync-scan.path"
KEYFILE_FORMAT = "bt-sync-keys"
MAX_KEYFILE = 4 * 1024 * 1024
LAUNCHER = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else "bt-sync-gui"

ROLE = Qt.ItemDataRole.UserRole

# ------------------------------------------------------------------ helpers
def style(system):
    """What the common style sheet does not cover."""
    sheet = f"QGroupBox::title {{ color: {temi.TEMA['primario_testo']}; }}\n"
    if not system:
        sheet += f"""QFrame#line {{ border: none; background: {temi.TEMA['bordo']}; max-height: 1px; }}
QListView {{ font-family: "{temi.UI}"; font-size: {temi.px(15)}px; }}
"""
    return sheet


temi.aggiunte(style)


def upgrade_state(st):
    """The state file of bt-sync < 1.3 (one Linux and one Windows), as it is now."""
    err = st.get("error")
    if isinstance(err, str):                      # bt-sync < 1.0
        err = [{"id": err.replace("{", "{{").replace("}", "}}"), "args": {}}]
    systems = [{"id": "linux", "kind": "linux", "name": st.get("linux_name") or os_name(),
                "running": True, "devices": st.get("linux") or {}, "problem": None},
               {"id": "windows", "kind": "windows", "name": "Windows", "running": False,
                "devices": st.get("windows") or {}, "problem": err}]
    actions = {"linux2win": "only_a", "win2linux": "only_b", "conflict": "conflict"}
    newer = {"linux": "a", "windows": "b"}
    items = [{"adapter": i["adapter"], "mac": i["mac"], "kind": i["kind"], "name": i["name"],
              "action": actions[i["action"]], "a_time": i.get("linux_time"),
              "b_time": i.get("win_time"), "newer": newer.get(i.get("newer"))}
             for i in st["items"]]
    return {"version": 3, "time": st.get("time", 0), "error": None, "notes": None,
            "systems": systems, "pairs": [{"a": "linux", "b": "windows", "items": items}]}


def load_state():
    try:
        st = json.loads(STATE.read_text())
        if isinstance(st, dict) and "items" in st:
            st = upgrade_state(st)
        return st if isinstance(st, dict) and st.get("systems") else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def parts_text(parts):
    """A message of the backend (a list of untranslated parts), translated."""
    return i18n.render([(p.get("id", ""), p.get("args") or {}) for p in parts or []])


def scan_units_enabled():
    """Is the background scan enabled? (systemctl works as a normal user)"""
    try:
        r = subprocess.run(["systemctl", "is-enabled", "bt-sync-scan.timer"],
                           capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return True     # cannot tell: do not nag
    return r.stdout.strip() in ("enabled", "enabled-runtime", "static", "indirect", "alias")


def base_icon():
    # custom icon: ~/.config/bt-sync/icon.svg (or icon.png), if present
    for ext in ("svg", "png"):
        custom = CONF / f"icon.{ext}"
        if custom.exists():
            ic = QIcon(str(custom))
            if not ic.isNull():
                return ic
    return QIcon(str(ICONA))


def arrow_style(suggested):
    border = f" border: 3px solid {temi.TEMA['ok']};" if suggested else ""
    return "QPushButton { font-size: 26px; padding: 0; letter-spacing: 0;" + border + " }"


def badge_icon(ic):
    """Icon with an orange dot in the top right corner (= something to sync)."""
    pm = ic.pixmap(64, 64)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#ff8c00"))
    p.setPen(QColor("white"))
    p.drawEllipse(36, 0, 27, 27)
    p.end()
    return QIcon(pm)


def kinds_text(info):
    k = [n for n, on in (("Classic", info["classic"]), ("LE", info["le"])) if on]
    return " + ".join(k)


def fmt_time(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "?"


def bullets(lines):
    return "\n".join("• " + line for line in lines)


# ------------------------------------------------------------ settings
class DevicesTab(QWidget):
    """The settings of bt-sync; the common ones are in the other tabs."""

    def __init__(self, win):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 14)
        lay.setSpacing(10)
        lay.addWidget(etichetta(_("Notifications"), "sezione"))
        self.chk_notify = casella(lay, _("Show desktop notifications"), "notify")
        lay.addWidget(etichetta(_("Pairing keys backup"), "sezione"))
        lay.addWidget(etichetta(_(
            "Save the pairing keys of this Linux system to a file and "
            "restore them later, for example after reinstalling Linux "
            "or on another Linux system installed on this computer.")))
        row = QHBoxLayout()
        btn_export = QPushButton(_("Export keys…"))
        btn_import = QPushButton(_("Import keys…"))
        btn_export.clicked.connect(win.export_keys)
        btn_import.clicked.connect(win.import_keys)
        row.addWidget(btn_export)
        row.addWidget(btn_import)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(etichetta(_("The file contains secret keys: keep it private."), "avviso"))
        lay.addStretch(1)
        color = temi.TEMA["secondario"]
        about = QLabel(f"bt-sync {__version__} · <a style='color:{color}' href='{PROJECT_URL}'>GitHub</a>"
                       " · GPL-3.0-or-later")
        about.setObjectName("nota")
        about.setOpenExternalLinks(True)
        lay.addWidget(about)


# ---------------------------------------------------- align all, undo
def _dialog_buttons(dialog, text):
    """[text] [Cancel]; returns the first one."""
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    ok = bb.addButton(text, QDialogButtonBox.ButtonRole.AcceptRole)
    bb.accepted.connect(dialog.accept)
    bb.rejected.connect(dialog.reject)
    dialog.layout().addWidget(bb)
    return ok


class AlignDialog(QDialog):
    """The copies that would put the same keys everywhere: one row for each
    device, with the system to copy from."""

    def __init__(self, win, rows, notes):
        super().__init__(win)
        self.rows = rows
        self.names = {s["id"]: s["name"] for s in win.state["systems"]}
        self.setWindowTitle(_("Align all the systems"))
        self.setMinimumSize(680, 420)
        lay = QVBoxLayout(self)
        lay.addWidget(etichetta(_(
            "The key of each device is copied from one system to all the others. The right "
            "one is that of the system where you paired the device last.")))
        self.table = QTableWidget(len(rows), 3)
        self.table.setHorizontalHeaderLabels([_("Device"), _("Copy from"), _("To")])
        self.table.verticalHeader().hide()
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(True)
        self.combos = []
        for n, row in enumerate(rows):
            item = QTableWidgetItem(("⚠  " if row["conflict"] else "") + row["name"])
            tip = row["mac"]
            if row["conflict"]:
                tip += "\n" + _("different keys")
                item.setForeground(QBrush(temi.colore("avviso")))
            item.setToolTip(tip)
            self.table.setItem(n, 0, item)
            combo = QComboBox()
            if row["suggested"] is None:
                combo.addItem(_("Choose…"), None)
            for s in row["sources"]:
                text = self.names[s["id"]]
                if row["conflict"] and s["time"]:
                    text += f"  ({fmt_time(s['time'])})"
                combo.addItem(text, s["id"])
            combo.setCurrentIndex(max(0, combo.findData(row["suggested"])))
            combo.setEnabled(combo.count() > 1)
            self.table.setCellWidget(n, 1, combo)
            self.table.setItem(n, 2, QTableWidgetItem())
            self.combos.append(combo)
            self._source_changed(n, row["sure"])
            combo.currentIndexChanged.connect(lambda _i, n=n: self._source_changed(n, True))
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        head.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.resizeRowsToContents()
        lay.addWidget(self.table, 1)
        if not all(r["sure"] for r in rows):
            lay.addWidget(etichetta("⚠ " + _(
                "For the devices without a tick the dates do not tell for certain which key is "
                "newer: choose the system where you paired them last, then tick them."),
                "avviso"))
        for note in notes:
            lay.addWidget(etichetta(note, "nota"))
        self.ok = _dialog_buttons(self, _("Copy the ticked ones"))
        self.table.itemChanged.connect(lambda _item: self._update_ok())
        self._update_ok()

    def _source_changed(self, n, tick):
        source = self.combos[n].currentData()
        targets = next((s["targets"] for s in self.rows[n]["sources"] if s["id"] == source), [])
        self.table.item(n, 2).setText(", ".join(self.names[t] for t in targets))
        item = self.table.item(n, 0)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable if source
                      else Qt.ItemFlag.ItemIsEnabled)
        item.setCheckState(Qt.CheckState.Checked if source and tick
                           else Qt.CheckState.Unchecked)

    def requests(self):
        return [r for n, row in enumerate(self.rows)
                if self.table.item(n, 0).checkState() == Qt.CheckState.Checked
                for r in align.requests(row, self.combos[n].currentData())]

    def _update_ok(self):
        self.ok.setEnabled(bool(self.requests()))


class UndoDialog(QDialog):
    """The changes made by bt-sync, the last one first."""

    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle(_("Undo a change"))
        self.setMinimumSize(560, 380)
        lay = QVBoxLayout(self)
        lay.addWidget(etichetta(_(
            "bt-sync saves the keys of a system before changing them. Choose the change to "
            "undo: you will see what is put back before anything is written.")))
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setWordWrap(True)
        names = {s["id"]: s["name"] for s in win.state["systems"]}
        kinds = {"copy": _("Copy to {systems}"), "delete": _("Deletion from {systems}"),
                 "import": _("Import into {systems}"), "restore": _("Undo on {systems}")}
        operations = {}
        for b in win.state.get("backups") or []:
            operations.setdefault(b["operation"], []).append(b)
        for backups in operations.values():
            first = backups[0]
            what = kinds.get(first["what"], _("Change to {systems}")).format(
                systems=", ".join(names[b["system"]] for b in backups))
            devices = sorted({d[2] for b in backups for d in b["devices"]})
            row = QListWidgetItem(f"{fmt_time(first['time'])} · {what}"
                                  + (f"\n     {', '.join(devices)}" if devices else ""))
            row.setData(ROLE, [b["id"] for b in backups])
            self.list.addItem(row)
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        lay.addWidget(self.list, 1)
        ok = _dialog_buttons(self, _("Continue…"))
        ok.setEnabled(self.list.count() > 0)

    def backups(self):
        return self.list.currentItem().data(ROLE)


class RestoreDialog(QDialog):
    """What undoing a change would do, device by device."""

    def __init__(self, win, plan):
        super().__init__(win)
        self.setWindowTitle(_("Undo a change"))
        self.setMinimumSize(560, 380)
        lay = QVBoxLayout(self)
        lay.addWidget(etichetta(_("Only the ticked devices change. The current keys are saved "
                                 "first, so this can be undone too.")))
        actions = {"add": _("the pairing is put back"),
                   "replace": _("goes back to the previous key"),
                   "remove": _("the pairing is removed: it was not there before")}
        self.list = QListWidget()
        self.list.setWordWrap(True)
        for i in plan:
            row = QListWidgetItem(f"{i['name']} · {i['system']}\n{actions[i['action']]}")
            row.setToolTip(i["mac"])
            row.setData(ROLE, [i["backup"], i["adapter"], i["mac"]])
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(Qt.CheckState.Checked if i["chosen"] else Qt.CheckState.Unchecked)
            self.list.addItem(row)
        lay.addWidget(self.list, 1)
        self.ok = _dialog_buttons(self, _("Put back"))
        self.list.itemChanged.connect(lambda _item: self.ok.setEnabled(bool(self.devices())))
        self.ok.setEnabled(bool(self.devices()))

    def devices(self):
        rows = [self.list.item(i) for i in range(self.list.count())]
        return [r.data(ROLE) for r in rows if r.checkState() == Qt.CheckState.Checked]


# ------------------------------------------------------------- window
class MainWindow(FinestraBase):
    def __init__(self, themes):
        super().__init__(themes, misura=(980, 800), minima=(720, 560))
        i18n.set_language(testi().code)
        self.state = None
        self._mtime = 0.0
        self._wait_since = None
        self._proc = None
        # what the two columns show: (system on the left, system on the right)
        self.pair = [{"id": "linux", "kind": "linux", "name": os_name(), "running": True,
                      "devices": {}, "problem": None}, None]
        self.scan_enabled = scan_units_enabled()
        self.icon = base_icon()
        self.setWindowIcon(self.icon)
        self.testata.logo.setPixmap(self.icon.pixmap(32, 32))
        self._build_ui()
        if self.tray:
            self._extend_tray_menu()
        self.poll(force=True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(POLL_MS)

    # ---- UI
    def _list(self):
        lst = QListWidget()
        lst.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        lst.setAlternatingRowColors(True)
        # long translations wrap instead of needing a horizontal scrollbar
        lst.setWordWrap(True)
        lst.setResizeMode(QListWidget.ResizeMode.Adjust)
        lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return lst

    @staticmethod
    def _box(title, widget):
        box = QGroupBox(title)
        lay = QVBoxLayout(box)
        lay.addWidget(widget)
        return box

    def _build_ui(self):
        root = self.corpo
        top = QHBoxLayout()
        self.status = etichetta("", "nota")
        self.btn_refresh = QPushButton(_("Refresh"))
        self.btn_refresh.setToolTip(_("Rescan all the systems now"))
        self.btn_refresh.clicked.connect(self.request_refresh)
        self.btn_align = QPushButton(_("Align all…"))
        self.btn_align.setToolTip(_("Copy the newest key of every device to all the systems. "
                                    "The list is shown first"))
        self.btn_align.clicked.connect(self.align_all)
        self.btn_undo = QPushButton(_("Undo…"))
        self.btn_undo.setToolTip(_("Put back the keys as they were before a change"))
        self.btn_undo.clicked.connect(self.undo_change)
        top.addWidget(self.status, 1)
        top.addWidget(self.btn_align)
        top.addWidget(self.btn_undo)
        top.addWidget(self.btn_refresh)
        root.addLayout(top)

        hint_row = QHBoxLayout()
        self.banner = etichetta("", "avviso")
        self.banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.banner.hide()
        self.btn_setup = QPushButton(_("Enable now"))
        self.btn_setup.clicked.connect(self.setup_scan)
        self.btn_setup.hide()
        hint_row.addWidget(self.banner, 1)
        hint_row.addWidget(self.btn_setup)
        root.addLayout(hint_row)

        mid = QHBoxLayout()
        self.left, self.right = self._list(), self._list()
        self.left.itemSelectionChanged.connect(lambda: self._selection_changed(self.left))
        self.right.itemSelectionChanged.connect(lambda: self._selection_changed(self.right))
        self.box_left = self._box("", self.left)
        self.pick_left = self._picker(self.box_left, 0)
        self.btn_del_left = self._delete_button(self.box_left, 0)
        mid.addWidget(self.box_left, 1)
        arrows = QVBoxLayout()
        arrows.addStretch(1)
        # in Arabic the first list is on the right
        mirrored = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        self.btn_l2r, self.btn_r2l = (QPushButton(a) for a in ("←→" if mirrored else "→←"))
        self.cap_l2r, self.cap_r2l = etichetta("", "nota"), etichetta("", "nota")
        for b, cap in ((self.btn_l2r, self.cap_l2r), (self.btn_r2l, self.cap_r2l)):
            b.setFixedSize(64, 56)
            cap.setFixedWidth(96)
            cap.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.btn_l2r.clicked.connect(lambda: self.sync(0))
        self.btn_r2l.clicked.connect(lambda: self.sync(1))
        for w in (self.btn_l2r, self.cap_l2r):
            arrows.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        arrows.addSpacing(18)
        for w in (self.btn_r2l, self.cap_r2l):
            arrows.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        arrows.addStretch(1)
        mid.addLayout(arrows)
        self.box_right = self._box("", self.right)
        self.pick_right = self._picker(self.box_right, 1)
        self.btn_del_right = self._delete_button(self.box_right, 1)
        mid.addWidget(self.box_right, 1)
        root.addLayout(mid, 3)

        self.sel_hint = etichetta()
        self.sel_hint.hide()
        root.addWidget(self.sel_hint)

        root.addWidget(etichetta(_("✔ in sync     → only on one system     "
                                   "⚠ different keys (★ = newer key)"), "nota"))
        self.notes = etichetta("", "nota")       # what the scan left out, e.g. a locked disk
        self.notes.hide()
        root.addWidget(self.notes)

        self.archive = self._list()
        arch_box = QGroupBox(_("Archive: never sync these and don't notify me"))
        ab = QHBoxLayout(arch_box)
        ab.addWidget(self.archive, 1)
        col = QVBoxLayout()
        btn_arch = QPushButton(_("Archive selected ↓"))
        btn_rest = QPushButton(_("↑ Restore selected"))
        btn_arch.clicked.connect(self.archive_selected)
        btn_rest.clicked.connect(self.restore_selected)
        col.addStretch(1)
        col.addWidget(btn_arch)
        col.addWidget(btn_rest)
        col.addStretch(1)
        ab.addLayout(col)
        root.addWidget(arch_box, 1)

        # ---- support (discreet footer)
        line = QFrame()
        line.setObjectName("line")
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        root.addWidget(line)
        support = QHBoxLayout()
        support.addStretch(1)
        msg = etichetta(_("Enjoying bt-sync? Buy me a 1UP!"), "nota", False)
        btn_support = QPushButton(_("Support me ☕"))
        btn_support.setToolTip(KOFI_URL)
        btn_support.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_support.clicked.connect(self.open_support)
        support.addWidget(msg)
        support.addWidget(btn_support)
        root.addLayout(support)
        self._update_captions()
        self._selection_changed(None)

    def _picker(self, box, side):
        """The menu above a list to choose its system (only with three or more)."""
        combo = QComboBox()
        combo.setToolTip(_("The system shown in this column"))
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(12)
        combo.hide()
        combo.activated.connect(lambda _index: self._system_chosen(side, combo.currentData()))
        box.layout().insertWidget(0, combo)
        return combo

    def _system_chosen(self, side, ident):
        if side == 1:
            impostazioni.imposta(right_system=ident)    # the left one starts as the running system
        self._choose_pair(**{"left" if side == 0 else "right": ident})
        self.refresh_lists()

    def _choose_pair(self, left=None, right=None):
        """Set the systems of the two columns: those asked for, or those already
        chosen, or the running one and the first of the others."""
        systems = self.state["systems"]
        by_id = {s["id"]: s for s in systems}
        old = [s["id"] if s else None for s in self.pair]
        a = by_id.get(left or old[0]) or systems[0]
        others = [s for s in systems if s is not a]
        b = by_id.get(right or impostazioni.leggi("right_system") or old[1])
        if b is None or b is a:
            b = next((s for s in others if not s["problem"]), others[0] if others else None)
        self.pair = [a, b]
        for combo, here, there in ((self.pick_left, a, b), (self.pick_right, b, a)):
            combo.clear()
            for s in systems:
                if s is not there:
                    combo.addItem(s["name"], s["id"])
            combo.setCurrentIndex(combo.findData(here["id"]) if here else -1)
            combo.setVisible(len(systems) > 2)
        self._update_captions()

    def _names(self):
        return [s["name"] if s else "" for s in self.pair]

    def _delete_button(self, box, side):
        b = QPushButton(_("Delete…"))
        b.clicked.connect(lambda: self.delete_selected(side))
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(b)
        box.layout().addLayout(row)
        return b

    def _update_captions(self):
        left, right = self._names()
        choice = self.state is not None and len(self.state["systems"]) > 2
        self.box_left.setTitle("" if choice else left)
        self.box_right.setTitle("" if choice else right)
        copy = _("Copy the selected devices from {source} to {target}")
        for btn, cap, source, target in ((self.btn_l2r, self.cap_l2r, left, right),
                                         (self.btn_r2l, self.cap_r2l, right, left)):
            cap.setText(_("to {system}").format(system=target) if target else "")
            btn.setToolTip(copy.format(source=source, target=target))
        for btn, name in ((self.btn_del_left, left), (self.btn_del_right, right)):
            btn.setToolTip(_("Delete the pairing of the selected devices from "
                             "{system}").format(system=name))

    def _extend_tray_menu(self):
        """The common menu (show, settings, exit) with the two entries of bt-sync."""
        menu = self.tray.contextMenu()
        settings = menu.actions()[1]
        for text, action in ((_("Refresh now"), self.request_refresh),
                             (_("Check for updates…"), lambda: self.cerca_aggiornamenti(False))):
            entry = menu.addAction(text)
            menu.removeAction(entry)
            menu.insertAction(settings, entry)
            entry.triggered.connect(lambda _on=False, action=action: action())
        self.tray.messageClicked.connect(self.mostra)

    def tema_cambiato(self):
        """The colors of the rows and of the arrows are those of the theme."""
        self.refresh_lists()
        self._selection_changed(None)

    def schede(self):
        return [(_("Devices"), DevicesTab(self))]

    @staticmethod
    def voci_opzioni():
        return [voce("notify", _("Show desktop notifications"))]

    def show_hint(self, text, setup=False):
        """Orange message under the title; setup=True adds the 'Enable now' button."""
        self.banner.setText(text or "")
        self.banner.setVisible(bool(text))
        self.btn_setup.setVisible(bool(text) and setup)

    def show_setup_hint(self):
        self.show_hint(_("The background scan is not enabled, so the device lists are "
                         "not updated."), setup=True)

    def setup_scan(self):
        self.run_helper(["setup"], b"", self._setup_done)

    def _setup_done(self, out, err, code):
        if code != 0:
            self._unexpected(out, err, code)
            return
        self.scan_enabled = True
        self.show_hint(None)
        self.status.setText(_("Background scan enabled."))
        self._wait_since = time.time()
        self.btn_refresh.setEnabled(False)
        QTimer.singleShot(90_000, self._refresh_timeout)

    # ---- updates
    def si_aggiorna(self):
        return True     # selfupdate knows what to do for every kind of installation

    def cerca_aggiornamenti(self, silenzioso):
        """Look for a new version on GitHub; silenzioso = automatic check at startup,
        which says nothing when there is no update or no network."""
        if self.cercando:
            return
        self.cercando = True
        if not silenzioso:
            self.status.setText(_("Checking GitHub for updates…"))
        self.lavora(selfupdate.check, lambda info: self._update_checked(info, None, silenzioso),
                    lambda error: self._update_checked(None, error, silenzioso))

    def _update_checked(self, info, error, quiet):
        self.cercando = False
        if quiet and (error or not info["available"]):
            return
        if not quiet:
            self.status.setText("")
            if not self.mostra():       # protected, and not authorized
                return
        title = _("Updates")
        if error:
            QMessageBox.warning(self, title, _("Cannot check for updates:") + "\n" + error)
            return
        if not info["available"]:
            QMessageBox.information(self, title, _("bt-sync is up to date (version {version}).")
                                    .format(version=info["installed"]))
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(_("Update available"))
        box.setText(_("bt-sync {latest} is available (installed: {installed}).")
                    .format(latest=info["latest"], installed=info["installed"]))
        if info["notes"]:
            box.setDetailedText(bullets(info["notes"]))
        if info["can_install"]:
            box.setInformativeText(_("Update now? The system will ask for the administrator "
                                     "password, then bt-sync restarts."))
            b_go = box.addButton(_("Update"), QMessageBox.ButtonRole.AcceptRole)
        else:
            box.setInformativeText(info["hint"])
            b_go = box.addButton(_("Open GitHub"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(b_go)
        box.exec()
        if box.clickedButton() is not b_go:
            return
        if not info["can_install"]:
            QDesktopServices.openUrl(QUrl(info["url"] or PROJECT_URL))
            return
        self.cercando = True
        self.status.setText(_("Downloading and installing the update…"))
        self.lavora(lambda: selfupdate.update(graphical=True),
                    lambda res: self._update_installed(res, None),
                    lambda error: self._update_installed(None, error))

    def _update_installed(self, res, error):
        self.cercando = False
        self.status.setText("")
        if error:
            QMessageBox.warning(self, _("Updates"), _("The update was not installed:")
                                + "\n" + error)
            return
        if not res["updated"]:
            return
        self.status.setText(_("Updated to bt-sync {version}: restarting…")
                            .format(version=res["latest"]))
        self.restart_app()

    def restart_app(self):
        """Start the new version once this one has quit (the single-instance
        socket must be free), in the tray if the window is hidden."""
        args = [] if self.isVisible() or not self.tray else ["--tray"]
        QProcess.startDetached("/bin/sh", ["-c", 'sleep 2; exec "$0" "$@" >/dev/null 2>&1',
                                           LAUNCHER] + args)
        dopo(self, 500, self.esci)

    def open_support(self):
        if QDesktopServices.openUrl(QUrl(KOFI_URL)):
            return
        r = QProcess.startDetached("xdg-open", [KOFI_URL])
        if not (r[0] if isinstance(r, tuple) else r):
            self.status.setText(_("Could not open the browser: {url}").format(url=KOFI_URL))

    # ---- state
    def poll(self, force=False):
        try:
            mtime = STATE.stat().st_mtime
        except OSError:
            if force:
                self.status.setText(_("No scan available yet"))
                if self.scan_enabled:
                    self.show_hint(_("The background scan has not run yet. If this "
                                     "persists, make sure it is enabled:") + "  " + ENABLE_CMD)
                else:
                    self.show_setup_hint()
            return
        if force or mtime != self._mtime:
            self._mtime = mtime
            st = load_state()
            if st:
                self.state = st
                self._choose_pair()
                self.refresh_lists()
                self.check_notifications()
                if self._wait_since and st.get("time", 0) >= self._wait_since - 1:
                    self._wait_since = None
                    self.btn_refresh.setEnabled(True)

    def active_items(self):
        """The differences between the running system and the others: [(key, item)].
        Those between two systems that are off are only shown in the window."""
        arch, st = impostazioni.leggi("archive"), self.state
        running = {s["id"] for s in st["systems"] if s["running"]}
        return [(f"{i['adapter']}|{i['mac']}|{i['kind']}|{i['action']}|{p['b']}", i)
                for p in st["pairs"] if p["a"] in running
                for i in p["items"] if f"{i['adapter']}|{i['mac']}" not in arch]

    def check_notifications(self):
        if self.state is None:
            return
        cur = dict(self.active_items())
        before = impostazioni.leggi("notified")
        notified = set(before)
        new = [k for k in cur if k not in notified]
        after = sorted((notified & set(cur)) | set(new))
        if after != before:
            impostazioni.imposta(notified=after)
        names = sorted({cur[k]["name"] for k in new})
        if self.tray:
            self.tray.setIcon(badge_icon(self.icon) if cur else self.icon)
            n = len({(i["adapter"], i["mac"]) for i in cur.values()})
            self.tray.setToolTip(
                NOME + ": " + (ngettext("{n} device to sync", "{n} devices to sync",
                                               n).format(n=n) if n
                                      else _("everything in sync")))
            if names and impostazioni.leggi("notify") and not self.isVisible():
                self.tray.showMessage(
                    NOME,
                    _("To sync: {devices}").format(devices=", ".join(names)),
                    QSystemTrayIcon.MessageIcon.Information, 10000)

    # ---- lists
    def refresh_lists(self):
        st = self.state
        if st is None:      # no scan has run yet
            return
        arch = impostazioni.leggi("archive")
        items_of_pair, a_side = self._pair_items()
        by_dev = {}
        for it in items_of_pair:
            by_dev.setdefault((it["adapter"], it["mac"]), []).append(it)
        a, b = self.pair
        two_linux = b is not None and a["kind"] == b["kind"] == "linux"

        for col, lst in enumerate((self.left, self.right)):
            here = "ab"[col ^ a_side]       # what the items call this column
            side, other = ((s or {}).get("devices", {})
                           for s in (self.pair[col], self.pair[1 - col]))
            selected = {i.data(ROLE)[0] + "|" + i.data(ROLE)[1] for i in lst.selectedItems()}
            lst.blockSignals(True)
            lst.clear()
            for ad, devs in sorted(side.items()):
                for mac, info in sorted(devs.items(), key=lambda kv: kv[1]["name"].lower()):
                    if f"{ad}|{mac}" in arch:
                        continue
                    items = by_dev.get((ad, mac), [])
                    acts = {i["action"] for i in items}
                    present_other = mac in other.get(ad, {})
                    newer, tip = None, ""
                    if "conflict" in acts:
                        conf = [i for i in items if i["action"] == "conflict"]
                        sides = {i.get("newer") for i in conf}
                        newer = sides.pop() if len(sides) == 1 else None
                        status, mark, color = "conflict", "⚠", "avviso"
                        txt = _("different keys")
                        if newer == here:
                            txt += " · ★ " + _("newer key")
                        elif newer:
                            txt += " · " + _("older key")
                        times = ("b_time", "a_time") if a_side else ("a_time", "b_time")
                        tip = "\n".join(
                            _("{kind} key changed on {system}: {time}, on {other}: "
                              "{other_time}").format(
                                kind="Classic" if i["kind"] == "classic" else "LE",
                                system=a["name"], time=fmt_time(i[times[0]]),
                                other=b["name"], other_time=fmt_time(i[times[1]]))
                            for i in conf)
                        if newer and two_linux:
                            tip += "\n" + _("The date is only a hint: Linux also updates it "
                                            "without a new pairing.")
                        if not newer:
                            tip += "\n" + _("Cannot tell which key is newer: copy from "
                                            "the system where you paired the device last.")
                    elif not present_other:
                        status, mark, color, txt = "only", "→", "secondario", _("only here")
                    elif acts:
                        status, mark, color, txt = "partial", "→", "secondario", _("partially synced")
                    else:
                        status, mark, color, txt = "sync", "✔", "ok", _("in sync")
                    row = QListWidgetItem(f"{mark}  {info['name']}\n     {mac} · "
                                          f"{kinds_text(info)} · {txt}")
                    row.setForeground(QBrush(temi.colore(color)))
                    if tip:
                        row.setToolTip(tip)
                    row.setData(ROLE, (ad, mac, status, info["name"], newer))
                    lst.addItem(row)
                    if f"{ad}|{mac}" in selected:
                        row.setSelected(True)
            lst.blockSignals(False)

        self.archive.clear()
        for key, v in sorted(arch.items(), key=lambda kv: kv[1]["name"].lower()):
            row = QListWidgetItem(f"{v['name']}\n     {v['mac']}")
            row.setData(ROLE, key)
            self.archive.addItem(row)

        unreadable = next((s for s in self.pair if s and s["problem"]), None)
        if not self.scan_enabled:
            self.show_setup_hint()
        elif st["error"]:
            self.show_hint("⚠ " + parts_text(st["error"]))
        elif unreadable:
            self.show_hint("⚠ " + _("Could not read {system}:").format(
                system=unreadable["name"]) + " " + parts_text(unreadable["problem"]))
        elif b and a["devices"] and b["devices"] and not set(a["devices"]) & set(b["devices"]):
            self.show_hint("⚠ " + _("{system} and {other} use different Bluetooth adapters "
                                    "(different adapter addresses): nothing can be "
                                    "synced.").format(system=a["name"], other=b["name"]))
        else:
            self.show_hint(None)
        self.notes.setText(parts_text(st["notes"]))
        self.notes.setVisible(bool(st["notes"]))
        self.status.setText(_("Last scan: {time}").format(time=time.strftime(
            "%H:%M:%S", time.localtime(st.get("time", 0)))))
        self._selection_changed(None)

    def _pair_items(self):
        """The differences between the two columns, and which one is their "a"
        (0 = left, 1 = right)."""
        ids = [s["id"] if s else None for s in self.pair]
        for p in self.state["pairs"]:
            if [p["a"], p["b"]] == ids:
                return p["items"], 0
            if [p["b"], p["a"]] == ids:
                return p["items"], 1
        return [], 0

    def _selection_changed(self, lst):
        """Enable the arrow of the list with a selection and suggest a direction."""
        if lst is not None:
            other = self.right if lst is self.left else self.left
            if lst.selectedItems() and other.selectedItems():
                other.blockSignals(True)
                other.clearSelection()
                other.blockSignals(False)
        busy = self._proc is not None
        self.btn_del_left.setEnabled(bool(self.left.selectedItems()) and not busy)
        self.btn_del_right.setEnabled(bool(self.right.selectedItems()) and not busy)
        self.btn_align.setEnabled(not busy and bool(self._align_rows()))
        self.btn_undo.setEnabled(not busy and bool(self.state and self.state.get("backups")))
        hint, good = None, False
        a_side = self._pair_items()[1] if self.state else 0
        for b, src, col in ((self.btn_l2r, self.left, 0), (self.btn_r2l, self.right, 1)):
            here = "ab"[col ^ a_side]
            sel = [i.data(ROLE) for i in src.selectedItems() if i.data(ROLE)[2] != "sync"]
            target = self.pair[1 - col]
            b.setEnabled(bool(sel) and not busy and target is not None
                         and not target["problem"])
            conf = [s for s in sel if s[2] == "conflict"]
            older = [s[3] for s in conf if s[4] and s[4] != here]
            suggested = bool(conf) and not older and all(s[4] == here for s in conf)
            b.setStyleSheet(arrow_style(suggested and not busy))
            if older:
                hint = "⚠ " + _("{devices}: the key on {system} is newer. You probably "
                                "want to copy in the other direction.").format(
                    devices=", ".join(older), system=self._names()[1 - col])
            elif suggested:
                hint, good = "✔ " + _("The selected key is the newer one: copying it is "
                                      "probably right."), True
        self.sel_hint.setText(hint or "")
        self.sel_hint.setStyleSheet(f"color:{temi.TEMA['ok' if good else 'avviso']};")
        self.sel_hint.setVisible(bool(hint))

    # ---- archive
    def archive_selected(self):
        archive = impostazioni.leggi("archive")
        for lst in (self.left, self.right):
            for it in lst.selectedItems():
                ad, mac, _status, name, _newer = it.data(ROLE)
                archive[f"{ad}|{mac}"] = {"name": name, "mac": mac}
        impostazioni.imposta(archive=archive)
        self.refresh_lists()
        self.check_notifications()

    def restore_selected(self):
        archive = impostazioni.leggi("archive")
        for it in self.archive.selectedItems():
            archive.pop(it.data(ROLE), None)
        impostazioni.imposta(archive=archive)
        self.refresh_lists()
        self.check_notifications()

    # ---- forced refresh
    def request_refresh(self):
        if not self.scan_enabled:
            self.scan_enabled = scan_units_enabled()   # maybe enabled from a terminal
            if not self.scan_enabled:
                self.show_setup_hint()
                return
        try:
            with open(TRIGGER, "w") as f:   # watched by bt-sync-scan.path
                f.write(f"{time.time()}\n")
        except OSError as e:
            self.status.setText(_("Cannot start a scan"))
            self.show_hint(_("Cannot request a scan ({error}). Try:").format(error=e)
                           + "  sudo systemd-tmpfiles --create bt-sync.conf  &&  "
                           + ENABLE_CMD)
            return
        self._wait_since = time.time()
        self.btn_refresh.setEnabled(False)
        self.status.setText(_("Scanning…"))
        QTimer.singleShot(90_000, self._refresh_timeout)

    def _refresh_timeout(self):
        if self._wait_since:
            self._wait_since = None
            self.btn_refresh.setEnabled(True)
            self.status.setText(_("The scan did not answer"))
            self.scan_enabled = scan_units_enabled()
            if not self.scan_enabled:
                self.show_setup_hint()
            else:
                self.show_hint(_("The scan service did not answer. Make sure it is "
                                 "enabled:") + "  " + ENABLE_CMD)

    # ---- running the root helper
    def run_helper(self, args, stdin, callback):
        """Run 'pkexec bt-sync <args>'; callback(stdout, stderr, exit code)."""
        if self._proc is not None:
            return
        p = QProcess(self)
        self._proc = p
        self.set_busy(True)
        p.finished.connect(lambda code, _st: self._helper_finished(p, code, callback))
        p.start("pkexec", [HELPER, "--lang", i18n.current()] + args)
        if not p.waitForStarted(5000):
            self._proc = None
            self.set_busy(False)
            QMessageBox.warning(self, NOME,
                                _("Could not start pkexec. Is polkit installed and is a "
                                  "polkit authentication agent running?"))
            return
        p.write(stdin)
        p.closeWriteChannel()

    def _helper_finished(self, p, code, callback):
        out = bytes(p.readAllStandardOutput()).decode(errors="replace").strip()
        err = bytes(p.readAllStandardError()).decode(errors="replace").strip()
        self._proc = None
        self.set_busy(False)
        if code in (126, 127) and not out:
            self.status.setText(_("Authentication cancelled or not authorized"))
            return
        callback(out, err, code)

    def _unexpected(self, out, err, code):
        QMessageBox.warning(self, NOME,
                            _("Unexpected answer from {helper} (exit code {code}).")
                            .format(helper=HELPER, code=code)
                            + "\n\n" + (err or out or "-"))

    def _last_json(self, out, err, code, keys):
        try:
            res = json.loads(out.splitlines()[-1])
            if all(k in res for k in keys):
                return res
        except (ValueError, IndexError, TypeError):
            pass
        self._unexpected(out, err, code)
        return None

    def set_busy(self, busy):
        if busy:
            self.status.setText(_("Working…"))
        self._selection_changed(None)

    # ---- sync
    def sync(self, col):
        """Copy the devices selected in a column (0 = left, 1 = right) to the other."""
        lst = (self.left, self.right)[col]
        sel = [i.data(ROLE) for i in lst.selectedItems() if i.data(ROLE)[2] != "sync"]
        source, target = self.pair[col], self.pair[1 - col]
        if not sel or not source or not target:
            return
        conflicts = [s for s in sel if s[2] == "conflict"]
        if conflicts:
            dest_side = "ab"[(1 - col) ^ self._pair_items()[1]]
            text = _("The keys of {devices} differ between the two systems.\n"
                     "The ones on {system} will be overwritten.").format(
                devices=", ".join(s[3] for s in conflicts), system=self._names()[1 - col])
            newer_lost = [s[3] for s in conflicts if s[4] == dest_side]
            if newer_lost:
                text += "\n\n⚠ " + _("Careful: for {devices} the key you are about to "
                                     "overwrite is the newer one.").format(
                    devices=", ".join(newer_lost))
            ok = QMessageBox.question(self, _("Overwrite the keys?"),
                                      text + "\n\n" + _("Continue?"))
            if ok != QMessageBox.StandardButton.Yes:
                return
        reqs = [{"adapter": s[0], "mac": s[1], "from": source["id"], "to": target["id"]}
                for s in sel]
        self.run_helper(["apply-json"], json.dumps({"requests": reqs}).encode(),
                        self._sync_done)

    # ---- align all
    def _align_rows(self):
        if self.state is None:
            return []
        return align.align_plan(self.state, {tuple(k.split("|")) for k in impostazioni.leggi("archive")})

    def align_all(self):
        rows = self._align_rows()
        if not rows:
            return
        notes = []
        for s in self.state["systems"]:
            if s["problem"] or s.get("locked"):
                notes.append(_("Left out: {system}.").format(system=s["name"]) + " "
                             + parts_text(s["problem"] or s["locked"]))
        if impostazioni.leggi("archive"):
            notes.append(_("The devices in the archive are left out."))
        dialog = AlignDialog(self, rows, notes)
        if dialog.exec():
            self.run_helper(["apply-json"], json.dumps({"requests": dialog.requests()}).encode(),
                            self._sync_done)

    # ---- undo
    def undo_change(self):
        dialog = UndoDialog(self)
        if dialog.exec():
            backups = dialog.backups()
            self._restore(backups, None,
                          lambda out, err, code: self._undo_planned(backups, out, err, code))

    def _restore(self, backups, devices, callback):
        self.run_helper(["restore-json"], json.dumps(
            {"backups": backups, "devices": devices}).encode(), callback)

    def _undo_planned(self, backups, out, err, code):
        res = self._last_json(out, err, code, ("plan", "errors"))
        if res is None:
            return
        self.poll(force=True)       # the status line no longer says "Working…"
        if res["errors"]:
            QMessageBox.warning(self, _("Undo a change"), bullets(res["errors"]))
        if not res["plan"]:
            if not res["errors"]:
                QMessageBox.information(self, _("Undo a change"), _(
                    "Nothing to undo: the keys are already as they were before this change."))
            return
        dialog = RestoreDialog(self, res["plan"])
        if dialog.exec():
            self._restore(backups, dialog.devices(), self._sync_done)

    # ---- delete
    def delete_selected(self, col):
        lst = (self.left, self.right)[col]
        sel = [i.data(ROLE) for i in lst.selectedItems()]
        if not sel:
            return
        system = self.pair[col]
        text = _("The pairing keys of {devices} will be deleted from {system}. The device "
                 "will have to be paired again there, or you can copy the key from the "
                 "other system.").format(devices=", ".join(s[3] for s in sel), system=system["name"])
        if system["kind"] == "windows":
            text += "\n\n" + _("Windows may still list the device in its Bluetooth "
                                 "settings: remove it there too if needed. A backup of "
                                 "the Windows registry is made first.")
        elif system["running"]:
            text += "\n\n" + _("Bluetooth will restart for a moment.")
        else:
            text += "\n\n" + _("A backup of its keys is made first.")
        box = QMessageBox(QMessageBox.Icon.Warning, _("Delete the pairing?"), text,
                          parent=self)
        b_del = box.addButton(_("Delete"), QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        if box.clickedButton() is not b_del:
            return
        reqs = [{"adapter": s[0], "mac": s[1], "system": system["id"]} for s in sel]
        self.run_helper(["delete-json"], json.dumps({"requests": reqs}).encode(),
                        self._sync_done)

    def _sync_done(self, out, err, code):
        res = self._last_json(out, err, code, ("ok", "errors"))
        if res is None:
            return
        if res["errors"]:
            text = ""
            if res["ok"]:
                text += _("Done:") + "\n" + bullets(res["ok"]) + "\n\n"
            text += _("Problems:") + "\n" + bullets(res["errors"])
            QMessageBox.warning(self, NOME, text)
        if res["ok"]:
            self.status.setText(_("Done:") + " " + "; ".join(res["ok"]))
        self.poll(force=True)

    # ---- key backup
    def export_keys(self):
        default = Path.home() / f"bt-sync-keys-{time.strftime('%Y%m%d')}.json"
        path = QFileDialog.getSaveFileName(self, _("Export pairing keys"), str(default),
                                           _("bt-sync key backup") + " (*.json)")[0]
        if path:
            self.run_helper(["export-keys"], b"",
                            lambda out, err, code: self._export_done(path, out, err, code))

    def _export_done(self, path, out, err, code):
        try:
            obj = json.loads(out)
            if obj.get("format") != KEYFILE_FORMAT:
                raise ValueError
        except (ValueError, AttributeError):
            self._unexpected(out, err, code)
            return
        n = sum(bool(d.get("classic")) + bool(d.get("le"))
                for devs in obj["adapters"].values() for d in devs.values())
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(out + "\n")
        except OSError as e:
            QMessageBox.warning(self, NOME,
                                _("Cannot write {path}: {error}").format(path=path, error=e))
            return
        QMessageBox.information(
            self, _("Export pairing keys"),
            ngettext("Exported {n} pairing key to:", "Exported {n} pairing keys to:", n)
            .format(n=n) + f"\n{path}\n\n"
            + _("The file contains secret keys: keep it private."))

    def import_keys(self):
        path = QFileDialog.getOpenFileName(self, _("Import pairing keys"), str(Path.home()),
                                           _("bt-sync key backup") + " (*.json)")[0]
        if not path:
            return
        try:
            data = Path(path).read_bytes()
            obj = json.loads(data) if len(data) <= MAX_KEYFILE else None
            if not isinstance(obj, dict) or obj.get("format") != KEYFILE_FORMAT:
                raise ValueError
        except (OSError, ValueError):
            QMessageBox.warning(self, _("Import pairing keys"),
                                _("This is not a valid bt-sync key backup file."))
            return
        self.run_helper(["import-keys", "--json", "--dry-run"], data,
                        lambda out, err, code: self._import_planned(data, out, err, code))

    def _import_planned(self, data, out, err, code):
        res = self._last_json(out, err, code, ("new", "same", "different", "errors"))
        if res is None:
            return
        title = _("Import pairing keys")
        if res["errors"]:
            QMessageBox.warning(self, title, bullets(res["errors"]))
            return
        notes = ""
        if res["missing_adapters"]:
            notes = "\n\n" + _("Skipped: these Bluetooth adapters are not on this "
                               "computer: {list}").format(
                list=", ".join(res["missing_adapters"]))
        new, different = res["new"], res["different"]
        if not new and not different:
            QMessageBox.information(self, title, ngettext(
                "Nothing to import: the {n} key in the file is already present.",
                "Nothing to import: the {n} keys in the file are already present.",
                len(res["same"])).format(n=len(res["same"])) + notes)
            return
        text = ""
        if new:
            text += ngettext("{n} new key will be imported:", "{n} new keys will be "
                             "imported:", len(new)).format(n=len(new)) + "\n" + bullets(new)
        if different:
            text += ("\n\n" if text else "") + ngettext(
                "{n} key is different from the one on this computer:",
                "{n} keys are different from the ones on this computer:",
                len(different)).format(n=len(different)) + "\n" + bullets(different)
        text += notes + "\n\n" + _("Bluetooth will restart for a moment.")
        box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=self)
        b_new = box.addButton(_("Import new keys only"),
                              QMessageBox.ButtonRole.AcceptRole) if new else None
        b_all = box.addButton(_("Import and overwrite"),
                              QMessageBox.ButtonRole.DestructiveRole) if different else None
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is None or clicked not in (b_new, b_all):
            return
        args = ["import-keys", "--json"] + (["--overwrite"] if clicked is b_all else [])
        self.run_helper(args, data, self._import_done)

    def _import_done(self, out, err, code):
        res = self._last_json(out, err, code, ("ok", "errors"))
        if res is None:
            return
        title = _("Import pairing keys")
        if res["errors"]:
            text = (_("Done:") + "\n" + bullets(res["ok"]) + "\n\n") if res["ok"] else ""
            QMessageBox.warning(self, title, text + _("Problems:") + "\n"
                                + bullets(res["errors"]))
        else:
            QMessageBox.information(self, title, _("Done:") + "\n" + bullets(res["ok"]))
        self.poll(force=True)


# ------------------------------------------------------------------- main
OLD_OPTIONS = {"autostart": "avvio", "close_to_tray": "chiudi_in_tray",
               "check_updates": "cerca_aggiornamenti", "language": "lingua"}


def main(args=None):
    args = list(sys.argv[1:] if args is None else args)
    if "--version" in args:
        print(f"bt-sync-gui {__version__}")
        return 0
    if "-h" in args or "--help" in args:
        print(__doc__.strip())
        return 0
    if "--options" in args:
        changes = [a.partition("=") for a in args[args.index("--options") + 1:]]
        return avvio.main(MainWindow, ["opzioni"] + [
            OLD_OPTIONS.get(key, key) + sep + value for key, sep, value in changes])
    return avvio.main(MainWindow, ["--impostazioni" if a == "--settings" else a for a in args])
