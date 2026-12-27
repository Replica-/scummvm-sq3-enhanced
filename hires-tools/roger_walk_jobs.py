"""Jobs for the whole walk in one of roger_looks.py's klein looks. usage: roger_walk_jobs.py LOOK DIR"""
import json
import os
import shutil
import sys

look, dst = sys.argv[1], os.path.abspath(sys.argv[2]).replace('\\', '/')
sys.argv = ['x', 'jobs', 'results/roger-looks']
src = open('hires-tools/roger_looks.py', encoding='utf-8').read()
exec(src[:src.index('klein = [')])
FACING = {0: VIEW['0_2'], 2: VIEW['2_0'], 3: 'seen from behind, walking away from the viewer, only the back of his head visible'}
strength, prompt = KLEIN[look]
if __name__ == '__main__':
    os.makedirs(dst, exist_ok=True)
    jobs = []
    for l, n in ((0, 8), (2, 6), (3, 6)):
        for c in range(n):
            f = '%d_%d' % (l, c)
            o = '%s/raw_%s.png' % (dst, f)
            if os.path.exists('%s/%s_%s.png' % (out, look, f)) and not os.path.exists(o):
                shutil.copy('%s/%s_%s.png' % (out, look, f), o)
            jobs.append(dict(image=SRC % f, out=o, prompt=prompt % (WHO, FACING[l]) + KEEP, seed=4242, strength=strength, exact=True))
    json.dump(jobs, open(dst + '/jobs.json', 'w'), indent=1)
    print(len(jobs), 'jobs,', sum(os.path.exists(j['out']) for j in jobs), 'already painted')
