#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
cc=${CC:-x86_64-w64-mingw32-gcc}
cxx=${CXX:-x86_64-w64-mingw32-g++}
mkdir -p bin
$cxx -mwindows -static -Os -s panel.cpp -o bin/Panel7.exe -lgdi32 -lshell32 -lshlwapi
$cc -mwindows -Os -s src/glass.c -o bin/glass.exe -lshell32 -lole32 -luuid
$cc -mwindows -Os -s src/aligned.c -o bin/osprobe.exe -lole32
$cc -mwindows -Os -s src/time7.c -o bin/time7.exe -lgdi32 -lcomctl32
if [ $# -eq 0 ]; then
  echo 'SevenFrame skipped: pass an absolute path to a local ExplorerFrame.dll'
  exit 0
fi
python nav.py "$1"
$cxx -Ibin -mwindows -static -Os -s -DSEVEN_GUEST SevenFrame.wh.cpp -o bin/SevenFrame.exe -lcomctl32 -lgdi32
