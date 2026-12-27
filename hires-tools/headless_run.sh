#!/bin/bash
# headless_run.sh NAME QUIT_MS KEYS [SLOT] : SQ3 without a window; shots in shots-rooms-NAME, log in results/run-NAME.log
# KEYS "ms:key;ms:key" (keys: see runScript in hires.cpp); SLOT: start from that save (-x). ART=0/1/2 picks the art set.
cd /d/development/sq3
export PATH="/d/development/msys64/ucrt64/bin:$PATH" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
export SCI_HIRES_DIR="${ARTDIR:-D:/development/sq3/hires-photo-sharp}" SCI_HIRES_SHOTS="D:/development/sq3/shots-rooms-$1"
export SCI_HIRES_SHOT_MS=${SHOT_MS:-2000} SCI_HIRES_QUIT_MS=$2 SCI_HIRES_KEYS="$3"
export SCI_HIRES_ART=${ART:-1} # always set, so a test never changes the player's own choice
EXTRA=""
[ -n "$4" ] && EXTRA="-x $4"
for try in 1 2 3; do
  rm -rf "shots-rooms-$1"; mkdir -p "shots-rooms-$1"
  timeout $(($2 / 1000 + 120)) build/scummvm.exe -d ${DBG:-1} --gfx-mode=surfacesdl --music-driver=null $EXTRA -p game sq3 > "results/run-$1.log" 2>&1
  ls "shots-rooms-$1" | grep -q shot && break
  echo "headless_run.sh: no shots, retrying" >&2
done
