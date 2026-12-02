import json
import sys

S = sys.argv[1]
spec = json.load(open(S + '/room2_bgtest.json'))
base = spec['prompt']
neg_scene = spec['neg']
neg_person = 'text, letters, watermark, pixelated, pixel art, dithering, blurry, photo, photograph, 3d render, frame, border, extra limbs, deformed'
roger = ', a small young man with brown hair in a light grey jumpsuit with magenta sleeves climbing out of the escape pod'
cels = json.load(open(S + '/room2_in/cels.json'))
jobs = [{'image': S + '/room2_in/bg.png', 'out': S + '/room2_out/bg.png', 'prompt': base}]
for c in cels:
    j = {'image': S + '/room2_in/%s.png' % c['name'], 'out': S + '/room2_out/%s.png' % c['name']}
    if c['view'] == 11:
        j['prompt'] = base + roger
        j['neg'] = neg_person
    else:
        j['prompt'] = base
    jobs.append(j)
json.dump({'neg': neg_scene, 'denoise': 0.5, 'seed': 777, 'cfg': 5.0, 'steps': 30, 'jobs': jobs}, open(S + '/room2_jobs.json', 'w'), indent=1)
print(len(jobs), 'jobs')
