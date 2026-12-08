"""Small helpers for build.bat and the release workflow.

    python tools/build_helpers.py version                 prints the version (from keyboardflip/__init__.py)
    python tools/build_helpers.py version-file OUT.txt    writes the version resource PyInstaller puts in the exe
    python tools/build_helpers.py portable DIST OUT.zip   zips the built program as the portable version
    python tools/build_helpers.py check-tag v1.2.0        fails if a release tag doesn't match the version
    python tools/build_helpers.py notes OUT.md            writes this version's CHANGELOG.md section (release text)
"""
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def version():
    with open(os.path.join(ROOT, "keyboardflip", "__init__.py"), encoding="utf-8") as f:
        return re.search(r'__version__ = "([^"]+)"', f.read()).group(1)


def version_tuple(text):
    numbers = [int(n) for n in re.findall(r"\d+", text)[:4]]
    return tuple(numbers + [0] * (4 - len(numbers)))


VERSION_RESOURCE = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Keyboard Flip'),
      StringStruct('FileDescription', 'Keyboard Flip'),
      StringStruct('FileVersion', '{text}'),
      StringStruct('InternalName', 'KeyboardFlip'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'KeyboardFlip.exe'),
      StringStruct('ProductName', 'Keyboard Flip'),
      StringStruct('ProductVersion', '{text}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""

PORTABLE_NOTE = """Keyboard Flip - portable version

Run KeyboardFlip.exe. Nothing is installed: your settings are kept in the "data" folder
next to it, so you can carry this folder on a USB stick.

Keep this file: it is what tells Keyboard Flip to run as the portable version.
"""


def write_version_file(path):
    text = version()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(VERSION_RESOURCE.format(nums=version_tuple(text), text=text))


def make_portable(dist, out):
    """dist is the folder PyInstaller made (dist/KeyboardFlip); the zip holds it plus portable.txt."""
    if not os.path.isfile(os.path.join(dist, "KeyboardFlip.exe")):
        raise SystemExit("KeyboardFlip.exe not found in " + dist)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    top = "KeyboardFlip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for folder, _dirs, files in os.walk(dist):
            for name in files:
                full = os.path.join(folder, name)
                z.write(full, os.path.join(top, os.path.relpath(full, dist)))
        z.writestr(top + "/portable.txt", PORTABLE_NOTE)


def release_notes():
    """The CHANGELOG.md section of the current version, without its heading."""
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        text = f.read()
    match = re.search(r"^## %s\b.*?\n(.*?)(?=^## |\Z)" % re.escape(version()), text, re.M | re.S)
    if not match:
        raise SystemExit("CHANGELOG.md has no section for %s" % version())
    return match.group(1).strip() + "\n"


def main(argv):
    if argv[:1] == ["version"]:
        print(version())
    elif argv[:1] == ["version-file"] and len(argv) == 2:
        write_version_file(argv[1])
    elif argv[:1] == ["portable"] and len(argv) == 3:
        make_portable(argv[1], argv[2])
    elif argv[:1] == ["check-tag"] and len(argv) == 2:
        if argv[1].lstrip("v") != version():
            raise SystemExit("Tag %s does not match the version %s in keyboardflip/__init__.py" % (argv[1], version()))
    elif argv[:1] == ["notes"] and len(argv) == 2:
        with open(argv[1], "w", encoding="utf-8") as f:
            f.write(release_notes())
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
