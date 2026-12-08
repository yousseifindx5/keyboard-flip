# Contributing to Keyboard Flip

Thanks for helping! Bug reports, ideas, translations and pull requests are all welcome.

## Reporting a bug

Open an [issue](../../issues/new/choose) and include:

- your Windows version and Keyboard Flip version (About tab),
- the keyboard layouts installed in Windows,
- the program you were typing in,
- what you expected and what happened instead,
- anything from `error.log` (About tab → *Open settings folder*). It contains error messages only, never the text you typed.

Security problems: please follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

## Setting up

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt ruff
python main.py
```

The converter, the auto-fix decisions and most of the engine are plain Python and are tested on any OS; only the window and the Windows API need Windows.

## Before sending a pull request

```bash
python -m unittest discover -s tests -v
ruff check .
```

- Keep changes focused: one fix or feature per pull request. For bigger changes, open an issue first so we can agree on the approach.
- Add or update tests for what you change. `tests/test_engine.py` shows how to run the engine against a fake Windows; `tests/test_autofix.py` feeds fake key presses to the auto-fix watcher.
- New interface text goes into **every** file in `keyboardflip/locales/` (the tests check that all languages have the same keys and placeholders). If you can't translate it, use the English text and say so in the pull request.
- Privacy is a feature: no network access, no telemetry, and nothing you type is written to disk. Pull requests that change this won't be merged.

## Common tasks

- **Add or fix a keyboard layout:** `keyboardflip/layouts.py` (`LAYOUT_INFO`, `LANGUAGES`, and a static table if the layout should work without Windows).
- **Add an interface language:** copy `keyboardflip/locales/en.py`, translate it, and add one line in `keyboardflip/i18n.py`.
- **Teach auto-fix new words:** add them to the word list in `keyboardflip/lexicon/<language>.py`. Common words, chat abbreviations and names protect against wrong fixes; run `tests/test_autofix.py` afterwards.
- **A page of the window:** `keyboardflip/ui/` has one file per page. Use `W.Label` instead of `ctk.CTkLabel`: it shows Arabic text right to left (Tk on Windows can't on its own). For a wrapped label beside buttons, `W.wrap_to(frame, label, most)` keeps it from running under them.

## Releasing (maintainers)

1. Set the version in `keyboardflip/__init__.py` and add it to `CHANGELOG.md` (with the date).
2. Update `website/changelog.html` and `website/ar/changelog.html`.
3. Push to `main`. When the Tests workflow passes, the Release workflow builds the installer and the portable zip and publishes the release (named after the version, tag `vX.Y.Z`, notes from `CHANGELOG.md`). A version that is already released is skipped.
