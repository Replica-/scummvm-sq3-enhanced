"""Inputs and job list for the klein pixel art trial: Roger's walk (view 0) with blonde hair, and room 2.

usage: klein_prep.py OUTDIR        -> OUTDIR/in/*.png, OUTDIR/jobs.json   (then klein_run.py OUTDIR/jobs.json)
Loop 1 (left) is an exact mirror of loop 0 in the game, so only loops 0, 2 and 3 are rendered.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import room_hd
import roger_frames as rf
import roger_redraw as rr

SQ3 = 'D:/development/sq3/'
BLONDE, BLONDE_BROW = (236, 196, 104), (130, 88, 40)
FACING = {0: 'seen from the side, facing right, walking', 2: 'seen from the front, walking towards the viewer',
          3: 'seen from behind, walking away'}
ROGER = ('pixel art. Redraw this game character sprite as 16-bit adventure game pixel art, keeping exactly the same pose, '
         'proportions, position and size. A grown man in his thirties, space janitor, {f}: short golden blonde hair, '
         'natural skin, clean-shaven smooth face, light grey jumpsuit with magenta sleeves, black belt, black boots. '
         'Crisp dark outline, simple clean shading, plain flat green background')
ROOM = ('pixel art. Redraw this adventure game background as detailed 16-bit VGA pixel art, keeping exactly the same '
        'composition, every object in the same place, size and shape. The junk hold of a derelict garbage freighter in '
        'space: blue metal walls lit by lamps, with green and orange slime running down them, heaps of rusty brown '
        'scrap, a crashed white and grey escape pod with a cyan window in the middle, a red cylindrical engine part on '
        'the left, bent blue conduits on the right, blue machinery with two upright pipes in front, grey floor plates '
        'with cracks, black foreground. Rich shading, metal texture, no people, no text')


def blonde(im):
    """The canvas's Roger: blonde hair, and the face's dark red kept as brown only round the eyes. Below them
    (the jaw's shading) it becomes shaded skin: klein drew it as stubble in some frames."""
    raw = np.array(im)
    a = np.array(rf.calm_face(im)[0])
    a[np.all(a[..., :3] == rf.HAIR, -1), :3] = BLONDE
    brow = np.all(a[..., :3] == rf.BROW, -1)
    eyes = np.nonzero((np.all(raw[..., :3] == 0, -1) & (raw[..., 3] > 0))[:12])[0]  # black pixels in the head
    low = np.zeros_like(brow)
    low[(int(eyes.max()) if len(eyes) else 0) + 1:] = True
    a[brow, :3] = BLONDE_BROW
    a[brow & low, :3] = (222, 112, 84)
    return Image.fromarray(a, 'RGBA')


def main():
    out = os.path.abspath(sys.argv[1]).replace('\\', '/')
    os.makedirs(out + '/in', exist_ok=True)
    place = json.load(open(SQ3 + 'work-hair/in/view_000/placement.json'))
    jobs = []
    for n, p in sorted(place.items()):
        loop = int(n[5:7])
        if loop not in FACING:
            continue
        im = blonde(Image.open(SQ3 + 'work-hair/src/view_000/%s.png' % n).convert('RGBA'))
        s = p['scale']
        big = Image.new('RGBA', (p['w'] * s, p['h'] * s), rr.GREEN + (255,))
        big.alpha_composite(im.resize(big.size, Image.NEAREST))
        canvas = Image.new('RGB', (p['cw'], p['ch']), rr.GREEN)
        canvas.paste(big.filter(ImageFilter.GaussianBlur(s * 0.35)).convert('RGB'), (p['x'], p['y']))
        canvas.save('%s/in/%s.png' % (out, n))
        jobs.append({'image': '%s/in/%s.png' % (out, n), 'out': '%s/raw/%s.png' % (out, n),
                     'prompt': ROGER.format(f=FACING[loop])})
    pic = np.asarray(Image.open(SQ3 + 'pics-all/pic_002.png').convert('RGB'))[10:200]
    for tag, rgb in (('und', np.asarray(room_hd.undither(pic)).clip(0, 255).astype(np.uint8)), ('dith', pic)):
        big = np.asarray(Image.fromarray(rgb).resize((1280, 760), Image.NEAREST))
        Image.fromarray(np.pad(big, ((0, 8), (0, 0), (0, 0)), mode='edge')).save('%s/in/room2_%s.png' % (out, tag))
    for tag, src, strength in (('a', 'und', 0.8), ('b', 'dith', 0.8), ('c', 'und', 0.5)):
        jobs.append({'image': '%s/in/room2_%s.png' % (out, src), 'out': '%s/raw/room2_%s.png' % (out, tag),
                     'prompt': ROOM, 'strength': strength, 'exact': True})
    jobs.sort(key=lambda j: 'room2_' not in j['out'])  # the scene first
    json.dump(jobs, open(out + '/jobs.json', 'w'), indent=1)
    print(len(jobs), 'jobs')


if __name__ == '__main__':
    main()
