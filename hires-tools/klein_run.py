"""Run a list of FLUX.2 klein + pixel art LoRA edits in ComfyUI (klein_edit.json), one model load for all.

usage: klein_run.py JOBS.json      [{"image", "out", "prompt", "seed", "strength", "exact"}, ...]
"exact": use the image at its own size (sides must divide by 16) instead of scaling it to 1 MP.
Existing outputs are skipped. Waits (up to 25 min) for other sessions' GPU jobs, and stops the server only
if this run started it.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = 'C:/development/ComfyUI_windows_portable'
COMFY = os.path.expanduser('~/.claude/skills/comfyui/comfy.py')


def up():
    # somebody listening is enough: a busy server may take long to answer, and it is not ours to start or stop
    try:
        socket.create_connection(('127.0.0.1', 8188), timeout=5).close()
        return True
    except ConnectionRefusedError:
        return False
    except OSError:
        return True


def wait_ready(limit=2400):
    """Wait until the running server answers promptly (another session may have the GPU)."""
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            urllib.request.urlopen('http://127.0.0.1:8188/system_stats', timeout=8).read()
            return
        except Exception:
            time.sleep(10)
    sys.exit('the render server did not answer for %d s' % limit)


def free_mb():
    q = ['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits']
    return int(subprocess.check_output(q).split()[0])


def main():
    jobs = [j for j in json.load(open(sys.argv[1])) if not os.path.exists(j['out'])]
    mine = not up()
    if mine and jobs:
        t0, good = time.time(), 0
        while good < 3:
            good = good + 1 if free_mb() > 6500 else 0
            if time.time() - t0 > 1500:
                sys.exit('GPU still busy: %d MB free' % free_mb())
            time.sleep(4)
        print('GPU free after %d s' % (time.time() - t0), flush=True)
    tmp = tempfile.mkdtemp()
    try:
        for i, j in enumerate(jobs):
            t = time.time()
            if not mine:
                wait_ready()
            inp = 'sq3_klein_%d.png' % os.getpid()
            # a new name each time: ComfyUI would otherwise be free to reuse the last picture
            inp = inp.replace('.png', '_%d.png' % i)
            shutil.copy(j['image'], ROOT + '/ComfyUI/input/' + inp)
            sets = ['20.image=' + json.dumps(inp), '10.noise_seed=%d' % j.get('seed', 4242),
                    '4.strength_model=%s' % j.get('strength', 0.8), '5.text=' + json.dumps(j['prompt'])]
            if j.get('exact'):
                sets += ['22.pixels=["20",0]', '25.image=["20",0]']
            cmd = [sys.executable, COMFY, 'run', '--workflow', ROOT + '/workflows_api/klein_edit.json', '--out', tmp]
            for s in sets:
                cmd += ['--set', s]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            os.remove(ROOT + '/ComfyUI/input/' + inp)
            files = [l for l in r.stdout.splitlines() if l.endswith('.png')]
            if not files:
                sys.exit('failed: ' + r.stdout + r.stderr)
            os.makedirs(os.path.dirname(j['out']), exist_ok=True)
            shutil.move(files[-1], j['out'])
            print(os.path.basename(j['out']), '%.0f s' % (time.time() - t), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if mine and jobs:
            subprocess.run([sys.executable, COMFY, 'stop'])


if __name__ == '__main__':
    main()
