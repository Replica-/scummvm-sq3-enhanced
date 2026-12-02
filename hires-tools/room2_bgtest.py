import json
import sys

S = sys.argv[1]
prompt = ('interior of the junk hold of a derelict garbage freighter in space, heaps of rusty scrap metal and debris, '
          'a small crashed white and grey escape pod with a cyan glass window in the middle, a red cylindrical engine '
          'part on the left, blue machinery with two upright pipes in front, curved blue conduits on the right, '
          'blue metal walls with green and orange slime dripping, grey metal floor plates, '
          'hand-painted 2D point-and-click adventure game background, 1990s Sierra VGA adventure art style, '
          'detailed, crisp, vibrant colours, sci-fi')
neg = ('people, person, character, figure, text, letters, watermark, pixelated, pixel art, dithering, blurry, '
       'photo, photograph, 3d render, frame, border')
jobs = [{'image': S + '/room2_in/bg.png', 'out': S + '/room2_bgtest/bg_b15_d%s.png' % d, 'prompt': prompt, 'denoise': float(d)}
        for d in ('0.5', '0.55')]
json.dump({'neg': neg, 'denoise': 0.5, 'seed': 777, 'cfg': 5.0, 'steps': 30, 'jobs': jobs, 'prompt': prompt},
          open(S + '/room2_bgtest.json', 'w'), indent=1)
print(len(jobs))
