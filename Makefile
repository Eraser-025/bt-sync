# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
#
#   make DESTDIR=/tmp/pkg install         # what the distro packages do (PREFIX=/usr)
#   sudo make PREFIX=/usr/local install   # manual install (also on Bazzite/Silverblue)
#   sudo make PREFIX=/usr/local uninstall

VERSION     := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' btsync/__init__.py)
PREFIX      ?= /usr
BINDIR      ?= $(PREFIX)/bin
LIBDIR      ?= $(PREFIX)/lib/bt-sync
DATADIR     ?= $(PREFIX)/share
SYSCONFDIR  ?= /etc
DESTDIR     ?=

# systemd and tmpfiles.d only look in /usr/lib or /etc: when installing
# somewhere else (/usr/local, which is the only writable choice on immutable
# systems such as Bazzite) use /etc.
ifeq ($(PREFIX),/usr)
UNITDIR     ?= /usr/lib/systemd/system
TMPFILESDIR ?= /usr/lib/tmpfiles.d
else
UNITDIR     ?= /etc/systemd/system
TMPFILESDIR ?= /etc/tmpfiles.d
endif
POLKITDIR   ?= $(DATADIR)/polkit-1/actions

FIXPATH      = sed 's|/usr/bin/|$(BINDIR)/|g'

.PHONY: all install uninstall clean check

all:
	@:   # nothing to build: the translations are ready in btsync/lang

check: all
	python3 -m py_compile btsync/*.py && rm -rf btsync/__pycache__
	python3 -B -c "import ast, pathlib; [ast.parse(f.read_text(encoding='utf-8')) for f in pathlib.Path('btsync/base').glob('*.py')]"
	test "$$(cat VERSION)" = "$(VERSION)"
	desktop-file-validate data/bt-sync.desktop
	sh -n bt-sync-update

install: all
	install -Dm755 bt-sync     $(DESTDIR)$(BINDIR)/bt-sync
	install -Dm755 bt-sync-gui $(DESTDIR)$(BINDIR)/bt-sync-gui
	install -Dm644 -t $(DESTDIR)$(LIBDIR) VERSION
	install -Dm644 -t $(DESTDIR)$(LIBDIR)/btsync btsync/*.py btsync/icona.svg btsync/programma.json
	install -Dm644 -t $(DESTDIR)$(LIBDIR)/btsync/base btsync/base/*.py
	install -Dm644 -t $(DESTDIR)$(LIBDIR)/btsync/base/temi btsync/base/temi/*.json
	install -Dm644 -t $(DESTDIR)$(LIBDIR)/btsync/base/fonts btsync/base/fonts/*
	install -Dm644 -t $(DESTDIR)$(LIBDIR)/btsync/lang btsync/lang/*.json
	install -dm755 $(DESTDIR)$(UNITDIR) $(DESTDIR)$(POLKITDIR)
	$(FIXPATH) data/bt-sync-scan.service > $(DESTDIR)$(UNITDIR)/bt-sync-scan.service
	$(FIXPATH) data/io.github.eraser025.btsync.policy \
		> $(DESTDIR)$(POLKITDIR)/io.github.eraser025.btsync.policy
	chmod 644 $(DESTDIR)$(UNITDIR)/bt-sync-scan.service \
		$(DESTDIR)$(POLKITDIR)/io.github.eraser025.btsync.policy
	install -Dm644 data/bt-sync-scan.timer $(DESTDIR)$(UNITDIR)/bt-sync-scan.timer
	install -Dm644 data/bt-sync-scan.path  $(DESTDIR)$(UNITDIR)/bt-sync-scan.path
	install -Dm644 data/bt-sync.tmpfiles   $(DESTDIR)$(TMPFILESDIR)/bt-sync.conf
	test -e $(DESTDIR)$(SYSCONFDIR)/bt-sync.conf || \
		install -Dm644 data/bt-sync.conf $(DESTDIR)$(SYSCONFDIR)/bt-sync.conf
	install -Dm644 data/bt-sync.desktop    $(DESTDIR)$(DATADIR)/applications/bt-sync.desktop
	install -Dm644 btsync/icona.svg        $(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/bt-sync.svg
	install -Dm644 README.md               $(DESTDIR)$(DATADIR)/doc/bt-sync/README.md

uninstall:
	rm -f $(DESTDIR)$(BINDIR)/bt-sync $(DESTDIR)$(BINDIR)/bt-sync-gui \
		$(DESTDIR)$(UNITDIR)/bt-sync-scan.service \
		$(DESTDIR)$(UNITDIR)/bt-sync-scan.timer \
		$(DESTDIR)$(UNITDIR)/bt-sync-scan.path \
		$(DESTDIR)$(TMPFILESDIR)/bt-sync.conf \
		$(DESTDIR)$(POLKITDIR)/io.github.eraser025.btsync.policy \
		$(DESTDIR)$(DATADIR)/applications/bt-sync.desktop \
		$(DESTDIR)$(DATADIR)/icons/hicolor/scalable/apps/bt-sync.svg
	rm -f $(DESTDIR)$(DATADIR)/locale/*/LC_MESSAGES/bt-sync.mo
	rm -rf $(DESTDIR)$(LIBDIR) $(DESTDIR)$(DATADIR)/doc/bt-sync
	@echo "Kept $(SYSCONFDIR)/bt-sync.conf and /var/lib/bt-sync (backups of the Windows registry)."

clean:
	rm -rf build btsync/__pycache__
