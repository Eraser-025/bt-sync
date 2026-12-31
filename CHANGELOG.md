# Changelog

## 1.7.1

- **Cambio di tema molto più veloce**, anche dalla galleria.
- **La scelta del tema** si apre in un pannello a tre colonne, divise per famiglia e con i colori di ogni tema: prima l'elenco usciva dallo schermo.
- Dopo un aggiornamento l'app cerca subito i temi nuovi, senza aspettare il giorno dopo.

## 1.7.0

- **Galleria dei temi** con le figure (Impostazioni → Aspetto): un clic e il tema si vede su tutta l'app, che intanto si continua a usare.
- **Editor dei temi**: premi un pezzo della finestra e ne cambi il colore; si scelgono anche forma dei pulsanti, caratteri, sfondo e testata. Avvisa se una scritta si legge male e sa correggerla. Un tema fatto in un'app vale per tutte.
- **Temi rifatti** perché somiglino al nome: Acqua, Cielo limpido, Aurora boreale, Magma viola, Allerta rossa, Ambra, Fosfori verdi, Orizzonte e Vetro nero.
- **45 temi nuovi** che arrivano da soli: primi anni 2000, vetro colorato, fantascienza e videogiochi.

## 1.6.4

- **Nove temi in più**: Aurora boreale, Orizzonte, Y2K cromato, Y2K olografico, Alieno, Vetro Vista, Cielo limpido, Vetro nero e Acqua. Alcuni cambiano anche la forma di pulsanti e pannelli, non solo i colori.
- **I temi nuovi arrivano da soli**, come le lingue: una volta al giorno, o subito da Impostazioni → Aspetto → «Cerca adesso». Si può spegnere.
- Cambiando tema l'app non rischia più di chiudersi di colpo.

## 1.6.3

- Corretto: cambiando tema l'app poteva chiudersi di colpo.

## 1.6.2

- Aggiornata la base comune delle app (finestre, impostazioni, temi, lingue).

## 1.6.1

- **Closing no longer crashes**: on some systems (seen on Debian 13) the program could crash
  right while closing.
- Updated the common base of our apps (windows, settings, themes).

## 1.6.0

- **New look, with themes**: Cyberpunk (the default), Cyberpunk light, four more, and the
  colors of your desktop for those who prefer them (⚙ → *Appearance*). The theme can
  change by itself with the time of day or with the system, and you can create your own.
- **Protection** (off by default): opening the window can ask for a password, a FIDO2
  security key such as a YubiKey, or both.
- The settings are in one window with tabs. Your choices are kept; a new language is used
  from the next time you open the app.
- The window remembers its size and position, and a second launch always brings up the
  one already open.
- In Arabic the copy arrows point the right way.
- The packages also install the Qt plugin for SVG icons.

## 1.5.2

- German: the whole app now addresses you in the same informal way.

## 1.5.1

- New translations now come from a public place that holds only the language files:
  no GitHub account is needed to receive them.

## 1.5.0

- **Portuguese (Portugal) and Arabic**: the app is now in eleven languages.
- **New and corrected translations arrive by themselves** from GitHub, once a day,
  without waiting for a new version. You can turn it off.
- **Add a language** (⚙ → *More languages…*): it is translated by the AI service you
  choose (Gemini, Groq, Mistral, DeepL and others) with your own key, which stays in
  the keyring of your desktop. You can save the language to a file.
- Installing from source no longer needs `gettext`.

## 1.4.0

- **Align all…**: copies the newest key of every device to all the systems at
  once. The list is shown first: for each device you can change the system to
  copy from, or leave it out. When the dates do not tell for certain which key is
  newer, the device is not ticked and the choice is yours.
- **Undo…**: puts back the keys as they were before a copy, a deletion or an
  import, on all the systems that change touched. You see what changes first, and
  an undo can be undone too. On Windows only the Bluetooth keys go back, never the
  rest of the registry.
- The keys of the running Linux are now backed up too before every change.
- Copying to one system from several others makes one backup and restarts
  Bluetooth only once.
- Terminal: new commands `bt-sync align`, `bt-sync backups` and
  `bt-sync restore`.

## 1.3.1

- bt-sync can now be installed on **openSUSE** Tumbleweed and Leap 16, with the
  same `.rpm` as Fedora. Everything it needs there is installed with it,
  including `pkexec` and the NTFS driver used to read the Windows partition.

## 1.3.0

- **Any two systems, not only Linux and Windows.** bt-sync now finds the other
  Linux distributions installed on the computer and copies keys between any two
  systems, in both directions, even when neither of them is running. It also
  works on computers without Windows.
- With three or more systems, a menu above each list chooses the system to show.
  With two systems the window is the same as before.
- Copies between two Linux systems keep all the details of the pairing.
- Before writing to another Linux its keys are backed up in
  `/var/lib/bt-sync/backups`; nothing is written to a hibernated system.
- Encrypted disks that are locked are reported in the window.
- Copying a key from Windows no longer mounts the Windows partition read-write.
- Terminal: new command `bt-sync systems`; `status` and `apply` accept
  `--between SYSTEM SYSTEM`, and `delete` the name of any system.

## 1.2.1

- An unexpected error no longer closes the app without a word: it is shown in a
  message and written to `~/.config/bt-sync/errors.log`.
- Pressing "Archive selected" before the first scan no longer crashes the app.
- Importing a key backup reports every failure in the window.

## 1.2.0

- New setting: **Closing the window keeps the app in the tray** (on, as before).
  Turned off, closing the window quits the app.
- `bt-sync-gui --settings` opens the window on the settings; `bt-sync-gui
  --options` reads and changes the simple settings from other programs
  (Eraser Launcher uses it). An open window follows the changes at once.

## 1.1.2

- Internal clean-up and settings for the code checkers; nothing changes in use.

## 1.1.1

- Message boxes with a short text are no longer narrower than their title, and
  dialogs can no longer get smaller than the texts they contain.

## 1.1.0

- **Updates from inside the app.** Every time bt-sync starts it checks GitHub
  for a newer version and asks whether to install it (can be turned off in
  the settings). *Check for updates…* is also in the tray menu and in the
  settings, and `bt-sync-gui --check-update` / `--update` work in a terminal.
  `.deb` and `.rpm` packages are downloaded from the latest release, checked
  against its `SHA256SUMS` file and installed with the system password
  dialog; source installations are updated with `bt-sync-update`.
- `bt-sync-update` is now part of the repository: it installs or updates
  bt-sync from source to `/usr/local`, and with `--graphical` asks for the
  password only once, with the system dialog.
- Releases now include a `SHA256SUMS` file.

## 1.0.4

- LE devices paired with Secure Connections (for example recent Logitech
  keyboards) are now seen on the Linux side: BlueZ stores their key as a
  peripheral key (`PeripheralLongTermKey` / `SlaveLongTermKey`) instead of
  `LongTermKey`, and bt-sync ignored it.
- Copying a key to such a device now replaces the key in those sections,
  with no stale copy of the old key left behind.

## 1.0.3

- When the Qt bindings for Python are missing or broken, `bt-sync-gui` now
  prints what is wrong and shows a notification, instead of silently doing
  nothing when launched from the menu.

## 1.0.2

- New **Delete…** button under each list (and `bt-sync delete`): removes the
  pairing of the selected devices from Linux or from Windows. A backup of the
  Windows registry is made first.
- Fix: the Windows scan failed when an LE device had no IRK, KeyLength or
  AddressType value in the registry.

## 1.0.1

- Settings dialog: the text of the key backup section is never cut, in any
  language, font size or display scaling.

## 1.0.0

First release.

- Sync Bluetooth Classic and LE pairing keys between Linux (BlueZ) and Windows,
  in both directions, from a tray app or the command line.
- Suggests the copy direction when the keys differ (★ = newer key).
- Export/import of the Linux pairing keys (key backup).
- Translations: English, Italian, German, Spanish, French, Brazilian
  Portuguese, Russian, Simplified Chinese, Japanese.
- Packages for Arch (AUR), Debian/Ubuntu/Mint (.deb) and Fedora/Bazzite (.rpm).
