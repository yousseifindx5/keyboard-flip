# Security policy

## Supported versions

Security fixes go into the latest release. Please update before reporting.

## Reporting a vulnerability

Please **don't** open a public issue for a security problem. Use GitHub's private reporting instead:
**Security** tab → **Report a vulnerability** ([link](../../security/advisories/new)).

Include what an attacker could do, the steps to reproduce, and the version you tested. You'll get an answer within a week, and credit in the release notes if you'd like it.

## What Keyboard Flip does, so you can judge the risk

- It runs with your normal user rights (never as Administrator unless you start it that way).
- It registers global shortcuts and, when you turn on double-tap or auto-fix, a low-level keyboard hook. The hook only looks at keys while that feature is on; auto-fix keeps the current word and the two before it in memory and never writes what you type to disk.
- It reads and writes the clipboard only while a conversion runs, then puts back what was there.
- It makes no network connections, except the optional update check (off by default), which asks the GitHub API for the latest version number.
- Settings are stored in `%APPDATA%\KeyboardFlip\config.json` (or the `data` folder of the portable version).
