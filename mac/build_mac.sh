#!/bin/bash
# Crea dist/tk-clienti-<versione>-mac-<arch>.dmg. Da eseguire su un Mac (o sul runner macOS di GitHub).
# Uso: bash mac/build_mac.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
ARCH="$(uname -m)"
PY="${PYTHON:-python3}"
VERSION="$($PY -c "import re;print(re.search(r'VERSION = \"(.+)\"', open('tkclienti/__init__.py').read()).group(1))")"
echo "== tk-clienti $VERSION per macOS ($ARCH)"

$PY -m venv .venv-mac
# shellcheck disable=SC1091
source .venv-mac/bin/activate
python -m pip install --quiet --upgrade pip
python -m pip install --quiet "pyside6-essentials==6.9.3" certifi pyinstaller

# accesso a Google Drive: tkclienti/_oauth.py lo scrive il workflow dal segreto TK_CLIENTI_OAUTH (mai nel repo)
[ -f tkclienti/_oauth.py ] || { echo "MANCA tkclienti/_oauth.py (client OAuth desktop)"; exit 1; }

echo "== test del motore (file uguali all'app per telefono, due dispositivi, coppia con tk-note)"
QT_QPA_PLATFORM=offscreen python tests/test_core.py
echo "== test della sincronizzazione con Google Drive"
python tests/test_sincro.py
echo "== test della coppia con tk-note attraverso Google"
python tests/test_coppia_nuvola.py

echo "== icona"
python tools_make_icon.py --iconset
QT_QPA_PLATFORM=offscreen python mac/margine_icona.py assets/tk-clienti.iconset
iconutil -c icns assets/tk-clienti.iconset -o assets/tk-clienti.icns

echo "== app"
rm -rf build dist
# testi delle licenze (AGPL + componenti inclusi + COMPONENTI.txt): lo spec li mette in Contents/Resources/licenze
python tools_licenze.py "$ROOT/build/licenze" mac
pyinstaller --noconfirm --clean mac/tk-clienti-mac.spec
APP="dist/tk-clienti.app"
# PyInstaller 6 mette i dati in Contents/Resources (con un collegamento in Contents/Frameworks)
for f in COPYING-AGPL-3.0.txt COMPONENTI.txt LGPL-3.0.txt; do
    [ -f "$APP/Contents/Resources/licenze/$f" ] || [ -f "$APP/Contents/Frameworks/licenze/$f" ] \
        || { echo "MANCA licenze/$f NELL'APP"; exit 1; }
done
# Qt 6.9 e non più nuovo: è l'ultimo che va su macOS 12 (dal 6.10 serve macOS 13)
python mac/controlla_macos_minimo.py "$APP"
codesign --force --deep --sign - "$APP"

echo "== selftest"
SHOT="$ROOT/dist/selftest-$ARCH.png"
run_selftest() {
    "$APP/Contents/MacOS/tk-clienti" --selftest "$SHOT" &
    local pid=$!
    for _ in $(seq 1 120); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 1
    done
    kill "$pid" 2>/dev/null || true
}
run_selftest
if [ ! -f "$ROOT/dist/selftest-$ARCH-esito.txt" ]; then
    echo "   finestra non disponibile, riprovo in modalità offscreen"
    export QT_QPA_PLATFORM=offscreen
    run_selftest
    unset QT_QPA_PLATFORM
fi
SHOT="$ROOT/dist/selftest-$ARCH-home.png"
ESITO="$ROOT/dist/selftest-$ARCH-esito.txt"
[ -f "$ESITO" ] || { echo "SELFTEST FALLITO: l'app non si avvia"; exit 1; }
[ "$(cat "$ESITO")" = "OK" ] || { echo "SELFTEST FALLITO: $(cat "$ESITO")"; exit 1; }
echo "   selftest OK (tutte le schermate, file collegati e PDF compresi)"

echo "== dmg"
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applicazioni"
cp "mac/Come installare tk-clienti.pdf" "$STAGE/"  # guida con i passi, da librerie/guida_installa.py ... mac
cp mac/LEGGIMI.txt "$STAGE/Leggimi - primo avvio.txt"
DMG="dist/tk-clienti-$VERSION-mac-$ARCH.dmg"
for tentativo in 1 2 3 4; do
    if hdiutil create -volname "tk-clienti $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$DMG"; then
        break
    fi
    echo "   hdiutil occupato, riprovo ($tentativo)"
    sleep 6
    [ "$tentativo" = "4" ] && { echo "CREAZIONE DMG FALLITA"; exit 1; }
done
rm -rf "$STAGE"
echo "== Creato $DMG ($(du -h "$DMG" | cut -f1))"

if [ "${SKIP_UPDATE_TEST:-0}" != "1" ]; then
    echo "== test aggiornamento automatico"
    TESTAPP="$HOME/Applications/tk-clienti.app"
    mkdir -p "$HOME/Applications"
    rm -rf "$TESTAPP"
    cp -R "$APP" "$TESTAPP"
    BEFORE="$(stat -f %i "$TESTAPP/Contents/Info.plist")"
    COPY="$(mktemp -d)/tk-clienti-test.dmg"
    cp "$DMG" "$COPY"
    SHA="$(shasum -a 256 "$COPY" | cut -d' ' -f1)"
    MANIFEST="$(mktemp -d)/tk-clienti.json"
    SIZE="$(stat -f %z "$COPY")"
    printf '{"version":"99.0.0","notes":["test"],"mac-%s":{"url":"file://%s","sha256":"%s","size":%s}}' "$ARCH" "$COPY" "$SHA" "$SIZE" > "$MANIFEST"
    # aggiornamenti firmati: chiave usa e getta solo per questo test (la vera resta sul PC di Pietro)
    read -r SEME PUB <<< "$(python mac/firma_aggiornamenti.py prova)"
    TK_FIRMA_SEME_PROVA="$SEME" python mac/firma_aggiornamenti.py firma --slug tk-clienti "$MANIFEST"
    TK_AGGIORNAMENTI_PROVA="$PUB" "$TESTAPP/Contents/MacOS/tk-clienti" --update-test "file://$MANIFEST" --no-relaunch
    AFTER="$BEFORE"
    for _ in $(seq 1 120); do
        if [ -f "$TESTAPP/Contents/Info.plist" ]; then
            AFTER="$(stat -f %i "$TESTAPP/Contents/Info.plist" 2>/dev/null || echo "$BEFORE")"
            [ "$AFTER" != "$BEFORE" ] && break
        fi
        sleep 1
    done
    cat "$HOME/Library/Application Support/tk-clienti/aggiornamento.log" 2>/dev/null || true
    if [ "$AFTER" = "$BEFORE" ] || [ ! -x "$TESTAPP/Contents/MacOS/tk-clienti" ]; then
        echo "TEST AGGIORNAMENTO FALLITO"
        exit 1
    fi
    rm -rf "$TESTAPP"
    echo "   aggiornamento OK (bundle sostituito)"
fi
