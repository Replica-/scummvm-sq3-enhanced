"""The game's own 2560x1440 view of a room with other paintings; nothing is installed.

usage: klein_preview.py WORKDIR PIC SLOT NAME=BIG_2560x1536.png ...     writes WORKDIR/full_NAME.png
The game reads a stand-in art folder of links; only the room's own two pictures in it are real files. The links are taken
down one by one afterwards (os.rmdir / os.unlink never touch what they lead to)."""
import _winapi
import glob
import os
import subprocess
import sys

from PIL import Image

SQ3 = 'D:/development/sq3/'
ART = SQ3 + 'hires-photo-sharp'


def link(src, dst, skip):
    os.mkdir(dst)
    for e in os.scandir(src):
        if e.name in skip:
            continue
        if e.is_dir():
            if '.' not in e.name and not e.name.startswith('pics-'):
                _winapi.CreateJunction(os.path.abspath(e.path), os.path.abspath(dst + '/' + e.name))
        else:
            os.link(e.path, dst + '/' + e.name)


def unlink(dst):
    for e in list(os.scandir(dst)):
        os.rmdir(e.path) if e.is_dir() else os.unlink(e.path)
    os.rmdir(dst)


if __name__ == '__main__':
    work, pic, slot = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    own = {'pic_%03d.png' % pic, 'pic_%03d_2x.png' % pic}
    art = '%s/stand-in-%s' % (work, os.getpid())
    link(ART, art, {'klein'})
    link(ART + '/klein', art + '/klein', own)
    try:
        for a in sys.argv[4:]:
            name, big = a.split('=')
            subprocess.run([sys.executable, SQ3 + 'hires-tools/klein_room_2x.py', big, str(pic), art + '/klein'], check=True)
            env = dict(os.environ, ARTDIR=os.path.abspath(art).replace('\\', '/'), ART='2', SHOT_MS='4300', SCI_HIRES_SHOT_FULL='1')
            subprocess.run(['C:/Program Files/Git/bin/bash.exe', SQ3 + 'hires-tools/headless_run.sh', 'prev' + name, '9500', '', slot], env=env, check=True)
            im = Image.open(sorted(glob.glob(SQ3 + 'shots-rooms-prev%s/full_*.png' % name))[-1]).convert('RGB')
            assert im.size == (2560, 1600), im.size
            im.crop((0, 80, 2560, 1520)).save('%s/full_%s.png' % (work, name))
            print('done', name, flush=True)
    finally:
        unlink(art + '/klein')
        unlink(art)
