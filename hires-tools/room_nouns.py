"""Per-room noun briefs for drawing verb-bar hotspots (hires-tools/rooms/room_NNN.txt).
From SCI_DUMP_PHRASES output (phrases.tsv + phrases.tsv.regions): for each room with a picture, the
sentences its own script and its regions / locales understand, and the noun groups they name.
usage: room_nouns.py PHRASES.tsv PICS_DIR OUT_DIR"""
import os
import sys

tsv, pics, out = sys.argv[1:4]
rows = {}
for line in open(tsv, encoding='utf-8', errors='replace'):
    p = line.rstrip('\n').split('\t')
    if len(p) >= 5:
        rows.setdefault(int(p[0]), []).append(p)
regions = {}
if os.path.exists(tsv + '.regions'):
    for line in open(tsv + '.regions', encoding='utf-8'):
        s, r = line.rstrip('\n').split('\t')
        regions[int(s)] = [int(x) for x in r.split(',')]

rooms = sorted({s for s in list(rows) + list(regions) if s < 900 and s not in (0, 501, 503, 600, 690, 700, 701, 702, 703)
                and os.path.exists(os.path.join(pics, 'pic_%03d.png' % s))})
os.makedirs(out, exist_ok=True)
for room in rooms:
    lines = ['# Room %d: picture %s' % (room, os.path.join(pics, 'pic_%03d.png' % room))]
    groups = {}
    for script in [room] + regions.get(room, []):
        lines.append('')
        lines.append('## script %d%s' % (script, ' (the room)' if script == room else ' (region/locale)'))
        for p in rows.get(script, []):
            lines.append('  ' + p[1])
            for col in (3, 4):
                ws = [w for w in dict.fromkeys(p[col].split(',')) if w and w not in ('!*', 'noword')]
                if ws:
                    groups.setdefault(tuple(ws), set()).add(script)
    lines.append('')
    lines.append('## noun groups (any word of a group works; scripts)')
    for ws, ss in sorted(groups.items(), key=lambda kv: kv[0][0]):
        lines.append('  %s  [%s]' % (', '.join(ws), ','.join(map(str, sorted(ss)))))
    open(os.path.join(out, 'brief_%03d.txt' % room), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
print(len(rooms), 'rooms:', ' '.join(map(str, rooms)))
