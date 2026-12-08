# Keyboard Flip

[![Tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Windows 10 / 11](https://img.shields.io/badge/Windows-10%20%2F%2011-0078d4)

**Typed in the wrong keyboard language? Fix it in one keystroke, or let it fix itself as you type.**

Select the text, press a shortcut, and Keyboard Flip converts it in place, like `hello` → `اثممخ` and back again. It is not a translator: it re-types the same key presses on another keyboard layout.

Free, open source, and runs fully offline. Windows 10 / 11.

![Keyboard Flip in action](docs/demo.gif)

## Download

1. Go to the [latest release](../../releases/latest).
2. Download **KeyboardFlip_Setup.exe** and run it.
   Or take **KeyboardFlip_Portable.zip**: unzip it anywhere (even a USB stick) and run `KeyboardFlip.exe`. Nothing is installed, and the settings stay in the `data` folder next to it.

If Windows shows *"Windows protected your PC"*, click **More info**, then **Run anyway**. The app is not code-signed yet, and all of the source is here for you to read. Each release lists the SHA-256 of its files in `SHA256SUMS.txt`.

## How it works

1. Select the text you typed in the wrong language. (Nothing selected? It converts the last word.)
2. Press your shortcut.
3. The text is replaced where it was, your keyboard switches to the right language, and whatever was on your clipboard (text, pictures or files) is put back.

Converted by mistake? Press the undo shortcut (up to 10 times in a row).

### Auto-fix while typing (optional)

Turn on **Settings → Typing → Auto-fix while typing** and you don't even need the shortcut: when you finish a word with Space and it only makes sense in your other keyboard language, it is retyped in that language and the keyboard is switched for you.

```
English keyboard on, you type:   lk hgfdj␣
it becomes:                       من البيت␣    (and the keyboard is now Arabic)
```

- It works between the keyboards installed in Windows that use different alphabets (Arabic, Russian, English, German, French, Spanish).
- It is careful: real words, names, abbreviations (`lol`, `idk`, `uk`...) and Franco-Arabic (`ana msh fahem`) are left alone, and short words are only fixed together with the word after them.
- Fixed a word that was right? Press the undo shortcut right away: it is put back and never fixed again.
- It is skipped in code editors, terminals, password fields and password managers, with Caps Lock on, and in programs you exclude.
- It is **off** by default. See [Privacy](#privacy) for what it looks at.

## Features

- **14 languages:** Arabic, English, German, French, Spanish, Russian (on by default) plus Turkish, Ukrainian, Persian, Hindi, Urdu, Italian, Portuguese, Greek (turn them on in the Keyboards tab)
- **Keyboard layouts:** choose the layout you type on (for example English US/UK, Arabic 101/102, Spanish Spain/Latin America)
- **Up to 10 conversion shortcuts**, each with its own key combination
- **Both ways:** one shortcut works in both directions. Between different alphabets it goes by the letters; between languages that share one (English ↔ German, English ↔ French...) it goes by real words
- **Switches the keyboard** to the language you converted into, so you can keep typing (can be turned off)
- **Auto-fix while typing** (off by default, see above)
- **Change letter case** with one shortcut: UPPER → Sentence case → lower
- **Snippets:** your saved texts (email, phone...) pasted from a small menu
- **Preview** the result before it replaces your text (off by default)
- **Double-tap Shift or Ctrl** to run a conversion (off by default)
- **Undo** up to 10 conversions, and a **History** tab (kept in memory only)
- **Convert the clipboard** from the tray menu, for places where shortcuts can't reach
- **Excluded programs:** never convert inside apps you choose
- **Back up your settings** to a file and load them on another PC
- **System tray app**, optional start with Windows, light / dark / Midnight / Sand themes, accent colors
- **Interface in 6 languages:** English, Arabic, German, French, Spanish, Russian
- **Command line** for scripts, on any OS: see [Command line](#command-line)
- **Private:** see [Privacy](#privacy)

### Default shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl` + `Alt` + `L` | English → Arabic |
| `Ctrl` + `Alt` + `K` | Arabic → English |
| `Ctrl` + `Alt` + `Z` | Undo the last conversion or auto-fix |
| `Ctrl` + `Alt` + `U` | Change letter case |
| `Ctrl` + `Alt` + `S` | Snippets menu |

You can change all of them inside the app.

## Privacy

- No telemetry, no account, and your text never leaves your computer.
- The program sends no data to other systems. The **only** optional exception is the update check: if you turn it on in Settings (it is **off** by default), it asks GitHub once a day for the latest version number and sends nothing else. It never downloads or installs anything by itself.
- **History** is kept in memory only. It is never written to disk and is gone when you quit.
- **Auto-fix** (off by default) looks only at the word you are typing and the two before it, in memory, and forgets them when you click, press Enter or use a shortcut. Nothing is saved or sent. The only thing it keeps is the list of words you told it not to fix (by undoing a fix), stored with your settings; you can clear it in Settings.
- The text Keyboard Flip puts on the clipboard for a moment is kept out of the Windows clipboard history (Win + V) and cloud clipboard.
- Your snippets and settings are stored in `%APPDATA%\KeyboardFlip\config.json` (in the `data` folder for the portable version).

## Command line

The converter also works without the app, on Windows, macOS or Linux:

```bash
python -m keyboardflip convert --from en --to ar "hello"        # اثممخ
python -m keyboardflip convert -f en -t ar --both-ways "اثممخ"  # hello
echo ghbdtn | python -m keyboardflip convert -f en -t ru         # привет
python -m keyboardflip layouts                                   # languages and layouts
```

Installed with `pip install .` it is also available as `kbflip` (and `pip install .[app]` adds the desktop app as `keyboard-flip`). The layouts marked *Windows only* in `kbflip layouts` are read from Windows itself.

## Run from source

Requires Windows and Python 3.10 or newer.

```bat
pip install -r requirements.txt
python main.py
```

Or double-click `run_dev.bat`.

## Build the installer

Double-click **`build.bat`**. It installs the build tools, builds `KeyboardFlip.exe` with PyInstaller, makes the portable zip, and creates the installer with Inno Setup (it installs Inno Setup with `winget` if needed).

The results are in `installer_output\`: `KeyboardFlip_Setup.exe` and `KeyboardFlip_Portable.zip`. The installer also creates the uninstaller (Settings → Apps → Keyboard Flip).

The version is written in one place only, `keyboardflip/__init__.py`; the build passes it to the installer and the exe. Leftovers from old script versions can be removed with `Remove_Old_Versions.bat`.

### Automatic releases on GitHub

Every push runs the **Tests** workflow (ruff, and the tests on Windows and Linux). When it passes on `main`, the **Release** workflow builds the installer and the portable zip on GitHub and publishes them as a release named after the version in `keyboardflip/__init__.py` (for example **1.2.0**, tag `v1.2.0`), with that version's notes from `CHANGELOG.md` and a `SHA256SUMS.txt`. If that version is released already, it does nothing.

So a new release is: raise the version, add its section to `CHANGELOG.md`, push. It is also the base for free code signing through SignPath (see below).

## Website

The site is in `website/` (plain HTML, English and Arabic, no build step). To host it on Vercel, import the repository and set **Root Directory** to `website`, with Framework Preset **Other** and no build command. `website/vercel.json` adds clean URLs and security headers.

## Code signing policy

Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

*(Signing is being set up. Until the first signed release, the installer is unsigned.)*

- **Team roles:** author, reviewer and approver: [@yousseifindx5](https://github.com/yousseifindx5) (project owner). Every release is approved manually before it is signed.
- **Built from source on GitHub:** signed files are only produced by `.github/workflows/release.yml` from the code in this repository.
- **Privacy:** see [Privacy](#privacy). The program sends no data to other systems unless you turn on the optional update check.

## Project structure

```
main.py                 entry point for the exe (calls keyboardflip.app)
keyboardflip/
  app.py                tray icon, single instance, starts the window
  engine.py             shortcut → copy → change → paste, undo, history, keyboard switching
  autofix.py            auto-fix while typing: when to fix a word, and the key watcher
  lexicon/              word lists + letter statistics per language (for auto-fix and "both ways")
  layouts.py            keyboard layouts and conversion logic
  textcase.py           UPPER / Sentence / lower cycle
  winapi.py             Windows API: hotkeys, clipboard, keys, keyboard hooks, layouts
  ui/                   main window (CustomTkinter), one file per page
  widgets.py            colors, themes, small widgets, toast, shortcut recorder
  popups.py             preview box, snippets menu, welcome tour
  cli.py                the command line (python -m keyboardflip ...)
  updates.py            optional update check
  config.py, i18n.py    settings and interface texts
  locales/              one file per interface language
  log.py                writes errors to error.log
tests/                  unit tests (most don't need Windows)
tools/build_helpers.py  version, exe version details, portable zip (used by the build)
assets/                 logo (icon.png, icon.ico)
docs/                   demo animation
website/                landing page (English + Arabic, deployed on Vercel)
build.bat, installer.iss, pyproject.toml, .github/workflows/
```

To add or fix a keyboard layout, see `keyboardflip/layouts.py`. To add an interface language, copy `keyboardflip/locales/en.py`, translate it, and add one line in `keyboardflip/i18n.py`. More in [CONTRIBUTING.md](CONTRIBUTING.md).

## Good to know

- Programs running as **Administrator** ignore Keyboard Flip unless you run it as Administrator too.
- The Arabic letters `لا` can be typed with one key or two, so Arabic → English picks the reading that looks most like English. It can be wrong on rare words.
- The extra languages read their key layout from Windows itself, so they work when that layout exists on your PC.
- Auto-fix only follows keys you type yourself. Text that another program types, or that you paste, is never changed.
- Settings are stored in `%APPDATA%\KeyboardFlip\config.json`. Errors are logged to `error.log` in the same folder (the About tab has a button that opens it).

## Contributing

Ideas, bug reports, and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Please open an [issue](../../issues) first for bigger changes, and report security problems as described in [SECURITY.md](SECURITY.md).

```bash
python -m unittest discover -s tests -v
ruff check .
```

If Keyboard Flip saves you time, a ⭐ on the repo is the nicest thank you.

## License

Keyboard Flip is free and open source, released under the [MIT License](LICENSE).

You are free to use, study, share, and modify it.
