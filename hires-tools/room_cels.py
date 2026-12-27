"""Which cels each room picture shows, from every test log so far: ROOM: VIEW(cels) ... usage: room_cels.py MAXPIC"""
import collections
import glob
import re
import sys
rooms = collections.defaultdict(lambda: collections.defaultdict(set))
for f in glob.glob('results/run-*.log') + glob.glob('results/**/*.log'):
    pic = None
    for l in open(f, errors='replace'):
        m = re.search(r'HiRes: picture (\d+)( \(added\))?', l)
        if m:
            pic = pic if m[2] else int(m[1])
            continue
        m = re.search(r'HiRes: cel view (\d+) loop (\d+) cel (\d+) at (\S+) (\S+)', l)
        if m and pic is not None:
            rooms[pic][int(m[1])].add((int(m[2]), int(m[3])))
for p in sorted(rooms):
    if p <= int(sys.argv[1]):
        print(p, ' '.join('%d(%d)' % (v, len(c)) for v, c in sorted(rooms[p].items())))
