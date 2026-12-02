"""Write the SDXL batches for the room 1 background variations (8x tiles of the picture area).
usage: variants_jobs.py SCRATCH"""
import json
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import room_hd
import pixtools

S = sys.argv[1]
work = os.path.join(S, 'room2_hd')
var = os.path.join(S, 'variants')
os.makedirs(os.path.join(var, 'inputs'), exist_ok=True)

scene = ('interior of the junk hold of a derelict garbage freighter in space, heaps of rusty scrap metal and debris, '
         'a small crashed white and grey escape pod with a cyan glass window in the middle, a red cylindrical engine '
         'part on the left, blue machinery with two upright pipes in front, curved blue conduits on the right, '
         'blue metal walls with green and orange slime dripping, grey metal floor plates')
detail = ', intricate small details, scattered debris and specks, panel seams, rivets, sharp highlights'
neg = ('people, person, character, figure, text, letters, watermark, blurry, photo, photograph, 3d render, frame, border, '
       'smooth, simplified')

# Scale4x input: the original pixels rounded by the EPX scaler, then doubled to 8x
pic = Image.open('D:/development/sq3/pics/pic_002.png').convert('RGB')
area = pic.crop((0, room_hd.TOP, 320, 200))
s4 = pixtools.scale4x(area).resize((room_hd.W8, room_hd.H8), Image.NEAREST)
for tx, ty, x, y in room_hd.tiles():
    s4.crop((x, y, x + room_hd.TW, y + room_hd.TH)).save(os.path.join(var, 'inputs', 'scale4x_t%d%d.png' % (tx, ty)))

runs = {
    # batch name: (loras or None, [(run name, prompt, denoise, input prefix)])
    'juggernaut': (None, [
        ('j060', scene + ', hand-painted 2D point-and-click adventure game background, detailed, crisp' + detail, 0.60, 'bg'),
        ('jsnes', scene + ', 16-bit SNES era pixel art game background, crisp pixels, limited palette, detailed sprite work', 0.50, 'bg'),
        ('jvga', scene + ', 1990s Sierra VGA 256 colour hand-painted adventure game background, like King\'s Quest V' + detail, 0.50, 'bg'),
        ('s4x030', scene + ', 2D adventure game background, crisp' + detail, 0.30, 'scale4x'),
    ]),
    'pixelartxl': ([['pixel-art-xl.safetensors', 1.0]], [
        ('pxl050', 'pixel art, ' + scene + ', retro game background, crisp pixels', 0.50, 'bg'),
        ('pxl065', 'pixel art, ' + scene + ', retro game background, crisp pixels', 0.65, 'bg'),
    ]),
    'pixelartxl_light': ([['pixel-art-xl.safetensors', 0.6]], [
        ('pxlmix', 'pixel art, ' + scene + ', adventure game background' + detail, 0.55, 'bg'),
    ]),
    'redmond': ([['PixelArtRedmond-Lite64.safetensors', 1.0]], [
        ('red050', 'Pixel Art, PixArFK, ' + scene + ', game background', 0.50, 'bg'),
        ('red065', 'Pixel Art, PixArFK, ' + scene + ', game background', 0.65, 'bg'),
    ]),
}
for batch, (loras, items) in runs.items():
    jobs = []
    for name, prompt, denoise, src in items:
        for tx, ty, _, _ in room_hd.tiles():
            src_dir = os.path.join(work, 'inputs') if src == 'bg' else os.path.join(var, 'inputs')
            jobs.append({'image': os.path.join(src_dir, '%s_t%d%d.png' % (src, tx, ty)),
                         'out': os.path.join(var, name, 'bg_t%d%d.png' % (tx, ty)),
                         'prompt': prompt, 'denoise': denoise, 'seed': 777 + tx + 2 * ty})
    spec = {'neg': neg, 'denoise': 0.5, 'seed': 777, 'cfg': 5.0, 'steps': 30, 'jobs': jobs}
    if loras:
        spec['loras'] = loras
    json.dump(spec, open(os.path.join(var, 'batch_%s.json' % batch), 'w'), indent=1)
    print(batch, len(jobs), 'tiles')
