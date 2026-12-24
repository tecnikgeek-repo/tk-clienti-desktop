# -*- mode: python -*-
# PyInstaller: crea "tk-clienti.app" per macOS. Uso: pyinstaller --noconfirm --clean mac/tk-clienti-mac.spec
import os
import re

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
with open(os.path.join(ROOT, "tkclienti", "__init__.py"), encoding="utf-8") as fh:
    VERSION = re.search(r'VERSION = "(.+)"', fh.read()).group(1)

# cartella delle licenze preparata da build_mac.sh (tools_licenze.py); da sola, quella del repo
LICENZE = os.path.join(ROOT, "build", "licenze")
if not os.path.isdir(LICENZE):
    LICENZE = os.path.join(ROOT, "licenze")

a = Analysis(
    [os.path.join(ROOT, "run.py")],
    pathex=[ROOT],
    datas=[(LICENZE, "licenze"), (os.path.join(ROOT, "assets", "font"), os.path.join("assets", "font"))],
    hiddenimports=["certifi", "tkclienti.tk_licenza", "tkclienti.tk_licenza_qt", "tkclienti.tk_aggiornamento",
                   "tkclienti.sincronia", "tkclienti.tk_coppia", "tkclienti.tk_coppia_nuvola", "tkclienti.demo",
                   "tkclienti.sincro", "tkclienti._oauth", "tkclienti.vault"],
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore", "PySide6.QtMultimedia",
              "PySide6.QtPdf", "PySide6.QtNetwork"],
)

# componenti Qt non usati da un'app a widget
DROP = ("QtQuick", "QtQml", "QtVirtualKeyboard", "QtPdf", "libqpdf", "QtWebEngine", "Qt3D", "QtMultimedia",
        "QtNetwork", "QtOpenGL")
a.binaries = [b for b in a.binaries if not any(k in b[0] for k in DROP)]
a.datas = [d for d in a.datas if not any(k in d[0] for k in DROP)]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="tk-clienti", console=False, argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, name="tk-clienti")
app = BUNDLE(
    coll,
    name="tk-clienti.app",
    icon=os.path.join(ROOT, "assets", "tk-clienti.icns"),
    bundle_identifier="com.tecnikgeek.tkclienti",  # interno: non cambiarlo
    version=VERSION,
    info_plist={
        "CFBundleName": "tk-clienti",
        "CFBundleDisplayName": "tk-clienti",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "12.0",  # controllato da mac/controlla_macos_minimo.py
        "NSRequiresAquaSystemAppearance": True,
        "NSHumanReadableCopyright": "© 2026 Pietro De Filippis (TecnikGeek) - software libero AGPL-3.0",
        "LSApplicationCategoryType": "public.app-category.productivity",
    },
)
