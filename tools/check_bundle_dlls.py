"""Check that a PyInstaller Windows build carries every DLL its binaries import.

A build made under Wine can pass its self-test while a DLL is missing, because Wine
supplies some DLLs (zlib1.dll, for example) that a real Windows PC does not have.
This script reads the import tables of every .dll/.pyd/.exe in the bundle and lists
each imported DLL that is neither bundled nor part of Windows.

    python tools/check_bundle_dlls.py dist/battery-BMS-Analyzer.exe
    python tools/check_bundle_dlls.py dist-onedir/battery-BMS-Analyzer

Exit status 1 when something is missing.  Needs pefile (pip install pefile) and,
for a single-file exe, PyInstaller.
"""
import os
import sys
import tempfile

import pefile

WINDOWS = {
    "kernel32", "advapi32", "user32", "gdi32", "shell32", "ole32", "oleaut32", "comctl32",
    "comdlg32", "ws2_32", "netapi32", "userenv", "imm32", "crypt32", "bcrypt", "bcryptprimitives",
    "secur32", "rpcrt4", "shlwapi", "version", "winmm", "setupapi", "hid", "cfgmgr32", "iphlpapi",
    "psapi", "dbghelp", "msvcrt", "ntdll", "winspool.drv", "mpr", "wtsapi32", "powrprof", "msimg32",
    "uxtheme", "dwmapi", "winhttp", "wininet", "ncrypt", "urlmon", "normaliz", "propsys", "msi",
    "cabinet", "wintrust", "winusb", "dnsapi", "credui", "oleacc", "oledlg", "odbc32", "shcore",
    "usp10", "gdiplus", "opengl32", "glu32", "d3d9", "win32u",
}
# win32ui.pyd (Pythonwin) is bundled by the pywin32 hook but never imported by the app.
KNOWN_UNUSED = {("mfc140u.dll", "win32ui.pyd")}


def _pe_files(root):
    for folder, _dirs, files in os.walk(root):
        for name in files:
            if name.lower().endswith((".dll", ".pyd", ".exe")):
                yield os.path.join(folder, name)


def _base(path):
    return path.replace("\\", "/").split("/")[-1].lower()


def missing(root):
    files = list(_pe_files(root))
    bundled = {_base(p) for p in files}
    found = {}
    for path in files:
        pe = pefile.PE(path, fast_load=True)
        pe.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
        for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
            for entry in getattr(pe, attr, []):
                dll = entry.dll.decode().lower()
                stem = dll[:-4] if dll.endswith(".dll") else dll
                if dll in bundled or stem in WINDOWS or dll.startswith(("api-ms-win-", "ext-ms-")):
                    continue
                if (dll, _base(path)) in KNOWN_UNUSED:
                    continue
                found.setdefault(dll, set()).add(_base(path))
    return found


def _extract(exe, out):
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(exe)
    for name in archive.toc:
        data = archive.extract(name)
        if data is None or not name.lower().endswith((".dll", ".pyd")):
            continue
        target = os.path.join(out, name.replace("\\", "/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as handle:
            handle.write(data)


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    target = argv[1]
    with tempfile.TemporaryDirectory() as work:
        root = target
        if os.path.isfile(target):
            _extract(target, work)
            root = work
        result = missing(root)
    for dll, users in sorted(result.items()):
        print("MISSING", dll, "needed by", ", ".join(sorted(users)))
    if result:
        return 1
    print("All imported DLLs are bundled or part of Windows:", target)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
