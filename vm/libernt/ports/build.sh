#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p bin
python retrobarnt/theme.py "${1:?Supply absolute RetroBar source folder containing Themes and Resources}"
cc=${CC:-x86_64-w64-mingw32-gcc}
$cc -Os -s -Ibin -mwindows retrobarnt/bar.c -o bin/RetroBarNT.exe -lgdi32 -lshell32 -lole32 -luuid
$cc -Os -s -mwindows openshell-host/aligned.c -o bin/osprobe.exe -lole32
$cc -Os -s -mwindows clock/time7.c -o bin/time7.exe -lgdi32 -lcomctl32
(cd bin; sha256sum *.exe > SHA256SUMS)
