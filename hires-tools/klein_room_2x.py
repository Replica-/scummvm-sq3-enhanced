"""A 2560x1536 room painting -> pic_NNN_2x.png (as shown, 2560x1600) and pic_NNN.png (its 1280x800 half).

usage: klein_room_2x.py PAINTING.png PICID DST_SET
"""
import sys
import numpy as np
from PIL import Image

raw, pic, dst = sys.argv[1], int(sys.argv[2]), sys.argv[3]
im = Image.open(raw).convert('RGB')
assert im.size == (2560, 1536), im.size
full = Image.new('RGB', (2560, 1600))
full.paste(im.crop((0, 0, 2560, 1520)), (0, 80))
full.save('%s/pic_%03d_2x.png' % (dst, pic))
full.resize((1280, 800), Image.BOX).save('%s/pic_%03d.png' % (dst, pic))
print('pic', pic)
