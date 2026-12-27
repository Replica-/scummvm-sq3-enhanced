"""Roger frames through FLUX.2 klein 4B + pixel art LoRA (ComfyUI klein_edit.json), one frame per canvas.
usage: klein_roger.py OUTDIR SEED STRENGTH NAME[,NAME...]
Waits (up to 25 min) for other sessions' GPU jobs, stops the server only if this run started it."""
import json, os, shutil, subprocess, sys, time, urllib.request

ROOT = 'C:/development/ComfyUI_windows_portable'
COMFY = os.path.expanduser('~/.claude/skills/comfyui/comfy.py')
SRC = 'D:/development/sq3/work-hair/in/view_000/'
FACING = {0: 'seen from the side, facing right, walking', 1: 'seen from the side, facing left, walking',
          2: 'seen from the front, walking towards the viewer', 3: 'seen from behind, walking away'}
PROMPT = ('pixel art. Redraw this game character sprite as detailed 16-bit adventure game pixel art, keeping exactly the '
          'same pose, proportions, position and size. A young man, space janitor, {f}: short brown hair, natural skin, '
          'light grey jumpsuit with magenta sleeves, black boots. Crisp dark outline, clean shading, '
          'plain flat green background')


def up():
    try:
        urllib.request.urlopen('http://127.0.0.1:8188/system_stats', timeout=5).read()
        return True
    except Exception:
        return False


def free_mb():
    return int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits']).split()[0])


out, seed, strength, names = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(',')
mine = not up()
if mine:
    t0 = time.time()
    good = 0
    while good < 3:  # free for three checks running: not just a gap between two of their takes
        good = good + 1 if free_mb() > 6500 else 0
        if time.time() - t0 > 1500:
            sys.exit('GPU still busy: %d MB free' % free_mb())
        time.sleep(4)
    print('GPU free after %d s' % (time.time() - t0), flush=True)
try:
    for n in names:
        t = time.time()
        inp = 'sq3_roger_%s.png' % n
        shutil.copy(SRC + n + '.png', ROOT + '/ComfyUI/input/' + inp)
        r = subprocess.run([sys.executable, COMFY, 'run', '--workflow', ROOT + '/workflows_api/klein_edit.json',
                            '--out', out + '/tmp', '--set', '20.image="%s"' % inp, '--set', '10.noise_seed=' + seed,
                            '--set', '4.strength_model=' + strength,
                            '--set', '5.text=' + json.dumps(PROMPT.format(f=FACING[int(n[5:7])]))],
                           capture_output=True, text=True, timeout=400)
        files = [l for l in r.stdout.splitlines() if l.endswith('.png')]
        if not files:
            sys.exit('failed: ' + r.stdout + r.stderr)
        shutil.move(files[-1], '%s/%s.png' % (out, n))
        print(n, '%.0f s' % (time.time() - t), flush=True)
finally:
    if mine:
        subprocess.run([sys.executable, COMFY, 'stop'])
