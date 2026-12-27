#!/bin/bash
# klein_preview.sh VERSION BIG.png PIC SLOT OUT.png : the game's own 2560x1440 view of a room with another painting, nothing installed.
# (its art folder is a hard-linked copy; the room's pictures are unlinked before the new ones are written)
cd /d/development/sq3
A=results/klein-junkbay/art_$1; P=$(printf 'pic_%03d' $3)
[ -d $A ] || cp -al hires-photo-sharp $A || exit 1
rm -f $A/klein/$P.png $A/klein/${P}_2x.png
python hires-tools/klein_room_2x.py $2 $3 $A/klein || exit 1
ARTDIR="D:/development/sq3/$A" ART=2 SHOT_MS=4300 SCI_HIRES_SHOT_FULL=1 bash hires-tools/headless_run.sh prev$1 9500 "" $4
python -c "
import sys,glob
from PIL import Image
f=sorted(glob.glob('shots-rooms-prev$1/full_*.png'))[-1]
im=Image.open(f).convert('RGB'); assert im.size==(2560,1600)
im.crop((0,80,2560,1520)).save('$5'); print('$5')"
