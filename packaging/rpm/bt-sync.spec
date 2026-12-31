# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
#
# RPM package for Fedora, Fedora Atomic desktops (Bazzite, Silverblue,
# Kinoite...) and openSUSE. One package, built on Fedora, serves them all: where
# the names of the dependencies differ, both are accepted.
Name:           bt-sync
Version:        1.7.1
Release:        1%{?dist}
Summary:        Sync Bluetooth pairing keys between Linux and Windows or other Linux
License:        GPL-3.0-or-later AND OFL-1.1
URL:            https://github.com/Eraser-025/bt-sync
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  make
BuildRequires:  desktop-file-utils
BuildRequires:  systemd-rpm-macros

Requires:       python3
# Fedora: python3-pyqt6, openSUSE: python3-PyQt6
Requires:       (python3-pyqt6 or python3-PyQt6)
# The SVG icons (arrows and ticks of the themes, icon of the app)
Requires:       (qt6-qtsvg or libQt6Svg6)
Requires:       python3-hivex
Requires:       bluez
Requires:       polkit
Requires:       util-linux
# openSUSE ships these outside polkit and util-linux
Requires:       (pkexec or /usr/bin/pkexec)
Requires:       /usr/bin/lsblk
Requires:       /usr/bin/findmnt
# openSUSE blocks the ntfs3 kernel module (suse-module-tools): the Windows
# partition can only be mounted with ntfs-3g
Requires:       (ntfs-3g if suse-module-tools)
Requires:       xdg-utils
Requires:       systemd
Recommends:     ntfs-3g
# Opening the app with a security key. Fedora: fido2-tools, openSUSE: libfido2-utils
Recommends:     (fido2-tools or libfido2-utils)
# Fedora: qt6-qttranslations, openSUSE: qt6-translations
Recommends:     (qt6-qttranslations or qt6-translations)

%description
bt-sync reads the Bluetooth pairing keys of the systems installed on the
computer (Linux distributions and Windows), shows the differences and copies
the keys in the direction you choose, so that your devices work on all of them
without pairing them again. It includes a tray app, a background scan and a backup of
the pairing keys.

%prep
%autosetup

%build
%make_build

%install
%make_install PREFIX=%{_prefix}
# README is shipped with %%doc below
rm -rf %{buildroot}%{_docdir}/%{name}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{name}.desktop

%post
%systemd_post bt-sync-scan.timer bt-sync-scan.path
%tmpfiles_create %{name}.conf

%preun
%systemd_preun bt-sync-scan.timer bt-sync-scan.path bt-sync-scan.service

%postun
%systemd_postun bt-sync-scan.service

%files
%license LICENSE
%doc README.md
%{_bindir}/bt-sync
%{_bindir}/bt-sync-gui
%{_prefix}/lib/bt-sync/
%{_unitdir}/bt-sync-scan.service
%{_unitdir}/bt-sync-scan.timer
%{_unitdir}/bt-sync-scan.path
%{_tmpfilesdir}/%{name}.conf
%config(noreplace) %{_sysconfdir}/bt-sync.conf
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
%{_datadir}/polkit-1/actions/io.github.eraser025.btsync.policy

%changelog
* Thu Dec 31 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.7.1-1
- cambio di tema più veloce, scelta su tre colonne

* Thu Dec 31 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.7.0-1
- galleria ed editor dei temi, temi rifatti e 45 nuovi

* Thu Dec 31 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.6.4-1
- Nove temi in più: Aurora boreale, Orizzonte, Y2K cromato, Y2K olografico, Alieno, Vetro Vi

* Tue Dec 29 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.6.3-1
- Corretto: cambiando tema l'app poteva chiudersi di colpo.

* Tue Dec 29 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.6.2-1
- Aggiornata la base comune delle app (finestre, impostazioni, temi, lingue).

* Tue Dec 29 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.6.1-1
- Closing no longer crashes: on some systems (seen on Debian 13) the program could crash

* Tue Dec 29 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.6.0-1
- new look with themes, protection and one settings window

* Mon Dec 28 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.5.2-1
- German: one informal form of address everywhere.

* Mon Dec 28 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.5.1-1
- New translations come from a public place, no account needed

* Mon Dec 28 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.5.0-1
- Portuguese and Arabic; new translations from GitHub; add your own language

* Sun Dec 27 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.4.0-1
- Align all the systems at once; undo a copy, a deletion or an import

* Sun Dec 27 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.3.1-1
- The same package now installs on openSUSE Tumbleweed and Leap 16

* Sun Dec 27 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.3.0-1
- Copy keys between any two installed systems, also between Linux distributions

* Thu Dec 24 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.2.1-1
- Unexpected errors are shown and logged instead of closing the app; see CHANGELOG.md

* Sun Dec 20 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.2.0-1
- Closing the window can quit the app; settings readable from Eraser Launcher

* Sun Dec 20 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.1.2-1
- Internal code clean-up

* Sun Dec 20 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.1.1-1
- Message boxes are never narrower than their title

* Tue Dec 01 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.1.0-1
- Check for updates at startup and install them from the app

* Tue Dec 01 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.0.4-1
- Read LE keys of Secure Connections pairings stored as peripheral keys

* Mon Nov 09 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.0.3-1
- Show a clear error when the Qt bindings are missing or broken

* Mon Nov 02 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.0.2-1
- Delete the pairing of a device from Linux or Windows
- Fix reading LE keys without optional registry values (IRK, KeyLength)

* Mon Nov 02 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.0.1-1
- Settings dialog: text is never cut, in any language or font size

* Mon Nov 02 2026 Eraser-025 <349610023+Eraser-025@users.noreply.github.com> - 1.0.0-1
- First release
