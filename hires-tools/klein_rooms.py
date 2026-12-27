"""Room pictures repainted by klein in the junk bay's painted style, from the current clean 1280x800 art.

usage: klein_rooms.py prep OUTDIR [PIC...]      inputs and OUTDIR/jobs.json (then klein_run.py OUTDIR/jobs.json)
       klein_rooms.py install OUTDIR DST PIC=RAW.png ...   (upscaled 2x on the CPU, then pic_NNN_2x.png + pic_NNN.png)
Each prompt names what is in the picture and where: anything named that isn't there gets invented.
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

SQ3 = 'D:/development/sq3/'
STYLE = ('Repaint this picture as a sharp, richly detailed hand-painted adventure game background. Keep exactly the same '
         'composition: every object, line and patch of colour stays in the same place with the same size and shape. '
         'Natural, slightly dark colours instead of the neon ones: %s. Fine metal texture, panel seams, rivets, light '
         'scratches, soft lamp light and shading, thin dark outlines, solid black areas stay solid black. No new objects, no text, no people')
WALL = ('a tall wall of ribbed metal panels painted steel blue, clearly blue, thin red vertical pipes, a group of straight thin grey '
        'horizontal pipes, a straight pale teal handrail below them')
ROOMS = {
    3: 'grey cracked floor slabs, rusty brown scrap heaps behind, a grey round wrecked fighter with a blue spoked round window at '
       'the left, a dusty plum coloured crate in front of it, a white rocket with red fins standing nose down in the middle, a big teal '
       'flying saucer hull with the black letters JUP half buried behind it at the right, dark steel blue machine parts, dark foreground',
    4: 'grey cracked floor slabs, rusty brown scrap heaps behind, a big teal green flying saucer hull at the left edge with rust streaks, '
       'a dusty plum coloured stepped metal arch in the middle, a mossy green metal arm lying at the top, a dark plum conveyor '
       'tower with round holes at the right, a small teal ring frame lower right, dark foreground',
    5: 'steel blue wall with green and orange slime streaks under white ceiling lamps at the top left, rusty brown scrap slope at the '
       'right, a broken open tube shaped ship hull in the middle, blue steel outside, dull red inside, pale teal rims, grey cracked floor, '
       'dark blue black foreground with a large beast skull at the right and bones',
    6: 'the inside of a long round ship tube seen from the side, rust red painted metal walls with pipes and slotted vents, a few thin bright green wires at the left of the middle, plain smooth red metal panel at the right, all around it black',
    7: 'rusty brown scrap ridge under a steel blue wall with lamps, a broken tube shaped hull, blue outside and dull red inside with teal '
       'rims at the left, grey cracked floor, a giant robot head in front at the right with grey steel face, dusty plum sides and a green diamond '
       'on the forehead, green and red metal pieces beside it, teal scrap at the lower left',
    8: 'dark rubble floor strewn with small coloured scrap, brown scrap heaps behind, a white round space pod with a dark window at the '
       'left, a long grey crashed spaceship in the middle, a structure of yellow balls joined by red and green rods, a large grey '
       'hydraulic foot with a blue spring at the top right, dark tyres along the bottom',
    9: WALL + ', a dark plum conveyor tower with round holes at the lower right with a brown beam beside it',
    10: WALL + ', the straight pipes turning downwards at the right, a brown beam and a red open metal hopper at the bottom, small scrap',
    11: WALL + ', a huge engine block hanging, painted dusty plum purple with a dark steel front, in the middle, a pale teal rail curving round it at the right',
    12: WALL + ', a leaning pale teal steel girder at the left',
    13: 'the view through dark steel window posts into a brightly lit machine room painted light teal, grey control cabinets with small lamps at the left, '
        'consoles in the middle, dull red wall panels at the back, black above and below',
    14: 'the cabin of a small spaceship, grey steel frame, round open hatch in the middle with the blue cockpit seat behind it, dusty plum '
        'wall panels, two grey seats at the left, a console with dark screens at the right, dark floor gratings, blue ribbed ceiling panels',
    15: 'a dark cave like chamber in the bottom of a scrap ship lit by blue light shafts, dark blue floor, heaps of rubble in the light, '
        'a green round metal machine in the middle with teal and plum boxes behind it, a dark beam across, red wires, black jagged foreground',
    20: 'the long outside hull of a huge space freighter, painted steel blue, clearly blue, with pale blue crossed girders, receding to the right, a bright magenta '
        'purple nebula behind it at the right, black space with many small white stars',
}


def prep(out, pics, tags='a'):
    os.makedirs(out + '/in', exist_ok=True)
    jobs = []
    for p in pics:
        a = np.asarray(Image.open(SQ3 + 'hires-photo-sharp/pic_%03d.png' % p).convert('RGB'))[40:]
        im = np.zeros((768, 1280, 3), np.uint8)
        im[:760] = a
        im[760:] = a[-1:]
        f = '%s/in/pic_%03d.png' % (out, p)
        Image.fromarray(im).save(f)
        prompt = STYLE % ROOMS[p]
        if 'letters' in prompt:
            prompt = prompt.replace('no text', 'no other text')
        for tag in tags:
            jobs.append({'image': f, 'out': '%s/raw/pic_%03d_%s.png' % (out, p, tag), 'seed': 4242 + 77 * (ord(tag) - 97),
                         'prompt': prompt, 'strength': 0.0, 'exact': True})
    json.dump(jobs, open(out + '/jobs.json', 'w'), indent=1)
    print(len(jobs), 'jobs')


def install(out, dst, args):
    comfy = 'C:/development/ComfyUI_windows_portable/'
    for a in args:
        p, raw = a.split('=')
        big = '%s/pic_%03d_2560.png' % (out, int(p))
        if not os.path.exists(big) or os.path.getmtime(big) < os.path.getmtime(raw):
            subprocess.run([comfy + 'python_embeded/python.exe', SQ3 + 'hires-tools/cpu_upscale.py',
                            comfy + 'ComfyUI/models/upscale_models/2x-AnimeSharpV3.safetensors', raw, big], check=True)
        subprocess.run([sys.executable, SQ3 + 'hires-tools/klein_room_2x.py', big, p, dst], check=True)


if __name__ == '__main__':
    if sys.argv[1] == 'prep':
        pics = [int(p) for p in sys.argv[3:] if p.isdigit()]
        prep(sys.argv[2], pics or sorted(ROOMS), (['a'] + [p for p in sys.argv[3:] if not p.isdigit()])[-1])
    else:
        install(sys.argv[2], sys.argv[3], sys.argv[4:])
