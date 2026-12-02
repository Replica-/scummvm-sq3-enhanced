"""Merge 8x tile results for the background and every in-place cel, then install with room_install.py.
usage: room_hd_install.py WORK RESULT_DIR HIRES_DIR PIC_ID"""
import json
import os
import subprocess
import sys

work, result_dir, hires_dir, pic_id = sys.argv[1:5]
here = os.path.dirname(os.path.abspath(__file__))
merged = os.path.join(work, 'merged')
os.makedirs(merged, exist_ok=True)
layout = json.load(open(os.path.join(work, 'layout.json')))
cels = []
for name, info in layout.items():
    subprocess.check_call([sys.executable, '-I', os.path.join(here, 'room_hd.py'), 'merge', work, result_dir, name,
                           os.path.join(merged, name + '.png')])
    if name != 'bg':
        cels.append(dict(info, name=name))
inputs = os.path.join(work, 'inputs')
json.dump(cels, open(os.path.join(inputs, 'cels.json'), 'w'), indent=1)
subprocess.check_call([sys.executable, '-I', os.path.join(here, 'room_install.py'), inputs, merged, hires_dir, pic_id])
