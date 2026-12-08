# Changelog

## 1.2.0 (2026-12-09)

**New**
- **Auto-fix while typing** (off by default): a word that only makes sense in your other keyboard language is retyped in that language when you press Space, and the keyboard is switched for you (`lk hgfdj` → `من البيت`). It works between the keyboards installed in Windows, leaves real words, names, abbreviations and Franco-Arabic alone, and skips code editors, terminals and password fields. The undo shortcut puts a wrong fix back and remembers never to fix that word again.
- **The keyboard switches** to the language you converted into, so you can keep typing (Settings → Typing; on by default).
- **Both ways between languages that share an alphabet** (English ↔ German, English ↔ French, English ↔ Spanish...): the direction is chosen by real words, using word lists for English, Arabic, Russian, German, French and Spanish.
- **Convert the clipboard** from the tray menu, and turn auto-fix on or off there too.
- The notification appears **next to the text cursor** in programs that report it, with rounded corners and a fade.
- **Back up your settings** to a file and load them on another PC (Settings → Backup).
- **Portable version** (`KeyboardFlip_Portable.zip`): no installation, settings kept next to the program.
- **Command line** (`python -m keyboardflip convert ...`, or `kbflip` when installed with pip) that works on any OS, and a `pyproject.toml`.
- "Report a problem" button in the About tab. The keyboards installed in Windows are marked in the Keyboards tab.
- The installer is available in English, German, French, Spanish and Russian.

**Fixed**
- The clipboard is put back exactly as it was after a conversion: pictures, copied files and formatting too, not only text. An empty clipboard now stays empty instead of keeping the converted text.
- Reading a keyboard layout could remove that layout from your Windows language list if you had it installed.
- Your own Keyboard Flip window is recognised reliably (by process, not by program name), also when the exe is renamed.
- A conversion stuck for 20 seconds can no longer paste over a newer one, or unlock it.
- If the settings can't be saved (disk full, no permission), you are told and the reason goes to `error.log`, which no longer grows without limit.
- Arabic interface: sentences with an English word, a key name or a number in them are shown in the right order, full stops are on the correct side, and long descriptions wrap before the buttons beside them instead of being cut off.

**Privacy**
- The history is now kept in memory only and never written to disk (1.1 kept it in a file while the program ran).
- The text Keyboard Flip puts on the clipboard for a moment is kept out of the Windows clipboard history (Win + V).

**For developers**
- The version is written in one place (`keyboardflip/__init__.py`); the build passes it to the installer and to the exe's version details.
- The window code is split into one file per page (`keyboardflip/ui/`).
- CI runs `ruff`, the tests on Linux and Windows (Python 3.10 and 3.13, including real Windows API checks and building the window), and an optional end-to-end test. Dependabot keeps the dependencies up to date.
- Releases include the portable zip and `SHA256SUMS.txt`, and the tag must match the version.
- New: CONTRIBUTING.md, SECURITY.md, issue and pull request templates, .editorconfig.

## 1.1.0 (2026-11-04)

**New**
- 8 new languages: Turkish, Ukrainian, Persian, Hindi, Urdu, Italian, Portuguese, Greek (off by default; turn them on in the Keyboards tab).
- **Change letter case** shortcut (`Ctrl+Alt+U`): UPPER CASE, then Sentence case, then lower case, one step per press.
- **Snippets**: save texts (email, phone, address...) with a title and paste them from a small menu (`Ctrl+Alt+S`). Stored only on your PC.
- **Preview before replacing** (off by default): shows the result first, Enter applies, Esc cancels.
- **Double-tap Shift or Ctrl** to run one conversion (off by default).
- **Undo up to 10 conversions** in a row.
- **History** tab with your recent conversions (saved on your PC only while the program runs and deleted when you quit it completely; can be turned off or cleared).
- First-run **welcome tour** with a box to try it in.
- Accent colors, new **Midnight** and **Sand** themes.
- New logo and a sharper taskbar icon. The Arabic interface is mirrored right-to-left. Choose programs to skip with a Browse window.
- Interface now in English, Arabic, German, French, Spanish and Russian.
- Optional **update check** (off by default). It only asks GitHub for the latest version number.
- Releases can be built on GitHub and code-signed with SignPath (see the README).

**Website**: Arabic version, changelog page, animated demo.

## 1.0.0

First public release: 6 languages, up to 10 shortcuts, undo, excluded programs, tray app, light/dark themes, English and Arabic interface.
