"""Writes the Windows version resource (PyInstaller --version-file) for mobiCockpit.exe, from cockpit/__init__.py.

Usage: python tools/make_version_file.py <output file>
Why: the exe had an empty version resource. File properties, SmartScreen and SignPath Foundation's rules (product name and version
set on every signed binary, the same version in each build) all read it. docs/SIGNPATH_PLAN.md, work item 1.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCT = "mobiCockpit"
COMPANY = "TheRealKestryl"                      # the same publisher name the installer registers (tools/release.ps1, --packAuthors)
DESCRIPTION = "mobiCockpit - read-only Star Citizen companion dashboard"
COPYRIGHT = "MIT License. Unofficial: not affiliated with Cloud Imperium Games."


def read_version(root=ROOT):
    m = re.search(r'__version__\s*=\s*"(\d+)\.(\d+)\.(\d+)"', open(os.path.join(root, "cockpit", "__init__.py"), encoding="utf-8").read())
    if not m:
        raise ValueError("cannot read __version__ from cockpit/__init__.py")
    return tuple(int(x) for x in m.groups())


def build(version):
    """The text of the version file for a (major, minor, patch) tuple."""
    v4 = tuple(version) + (0,)
    dotted = ".".join(str(x) for x in version)
    strings = [("CompanyName", COMPANY), ("FileDescription", DESCRIPTION), ("FileVersion", dotted), ("InternalName", PRODUCT),
               ("LegalCopyright", COPYRIGHT), ("OriginalFilename", PRODUCT + ".exe"), ("ProductName", PRODUCT), ("ProductVersion", dotted)]
    rows = ",\n".join("        StringStruct(%r, %r)" % kv for kv in strings)
    return ("VSVersionInfo(\n  ffi=FixedFileInfo(filevers=%r, prodvers=%r, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),\n"
            "  kids=[\n    StringFileInfo([StringTable('040904B0', [\n%s\n    ])]),\n    VarFileInfo([VarStruct('Translation', [1033, 1200])])\n  ]\n)\n") % (v4, v4, rows)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: make_version_file.py <output file>")
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(build(read_version()))
