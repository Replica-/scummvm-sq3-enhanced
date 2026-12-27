"""Check verb-bar hotspot files: every noun must be a word the room's scripts know (from the briefs made by
room_nouns.py), boxes inside the picture; and draw each room's boxes over its picture for a look.
usage: check_rooms.py ROOMS_DIR BRIEFS_DIR PICS_DIR OUT_DIR [PHRASES.tsv]"""
import glob
import os
import re
import sys

from PIL import Image, ImageDraw

rooms_dir, briefs, pics, out = sys.argv[1:5]
phrases = sys.argv[5] if len(sys.argv) > 5 else None  # phrases.tsv: also warn about nouns no look sentence takes
os.makedirs(out, exist_ok=True)
LOOKS = {'look', 'examine', 'check', 'inspect', 'see', 'read', 'search', 'scan', 'peer', 'view', 'gaze', 'observe',
         'stare', 'at', 'in', 'into', 'inside', 'through', 'down', 'up', 'under', 'behind'}
lookable = {}  # script -> words a look sentence takes (verbs empty = a part of a nested look, "look[<at[bone]]")
regions = {}
if phrases:
    for line in open(phrases, encoding='utf-8', errors='replace'):
        p = line.rstrip('\n').split('\t')
        if len(p) >= 5:
            verbs = set(filter(None, p[2].split(',')))
            # "* file" takes any verb; a nested "look[<game]" lists its nouns among the verb words
            if not verbs or verbs & LOOKS or '*' in verbs or 'anyword' in verbs:
                lookable.setdefault(int(p[0]), set()).update(filter(None, p[3].split(',')))
            if verbs & LOOKS:
                lookable.setdefault(int(p[0]), set()).update(verbs)
    if os.path.exists(phrases + '.regions'):
        for line in open(phrases + '.regions', encoding='utf-8'):
            s, r = line.rstrip('\n').split('\t')
            regions[int(s)] = [int(x) for x in r.split(',')]
COLOURS = [(255, 64, 64), (64, 255, 64), (80, 160, 255), (255, 255, 64), (255, 64, 255), (64, 255, 255),
           (255, 160, 64), (255, 255, 255)]
problems = 0
for path in sorted(glob.glob(os.path.join(rooms_dir, 'room_*.txt'))):
    room = int(re.search(r'room_(\d+)', path).group(1))
    brief = os.path.join(briefs, 'brief_%03d.txt' % room)
    known = set()
    if os.path.exists(brief):
        for line in open(brief, encoding='utf-8'):
            m = re.match(r'  (.*)  \[[\d,]+\]$', line.rstrip('\n'))
            if m:
                known |= {w.strip() for w in m.group(1).split(',')}
    boxes = []
    for n, line in enumerate(open(path, encoding='utf-8'), 1):
        if line.startswith('#') or not line.strip():
            continue
        # "actor OBJECT LOOP words": names an actor by its object name and loop (Fester's hand, room 470)
        if line.startswith('actor '):
            if not re.fullmatch(r'actor \S+ -?\d+(:-?\d+)? \S+', line.strip()):
                print('room %d line %d: bad actor line %r' % (room, n, line.rstrip()))
                problems += 1
            continue
        p = line.split()
        try:
            l, t, r, b = map(int, p[:4])
            noun = p[4]
        except (ValueError, IndexError):
            print('room %d line %d: bad line %r' % (room, n, line.rstrip()))
            problems += 1
            continue
        # "@x,y": where Roger must stand to act on it (screen pixels)
        extra = p[5:]
        if extra and re.fullmatch(r'@\d+,\d+', extra[0]):
            sx, sy = map(int, extra[0][1:].split(','))
            if not (0 <= sx < 320 and 10 <= sy < 200):
                print('room %d line %d: stand spot %s outside the picture' % (room, n, extra[0]))
                problems += 1
            extra = extra[1:]
        # "!": the box wins over Roger standing (or riding) at that spot
        if extra and extra[0] == '!':
            extra = extra[1:]
        # "go=north": a way in the game takes only while he heads that way (walk or hand: there, then on)
        if extra and re.fullmatch(r'go=(north|south|east|west)', extra[0]):
            extra = extra[1:]
        if extra:
            print('room %d line %d: extra words after the noun %r' % (room, n, ' '.join(extra)))
            problems += 1
        # "key:X": a button on a keyboard-worked screen, pressed by any click; no words to check
        if noun.startswith('key:') or noun.startswith('say:'):
            boxes.append((l, t, r, b, noun))
            continue
        # several words for one thing ("head,droid"): each must be known; the first is what it is called
        for word in noun.split(','):
            if known and word not in known:
                print('room %d: "%s" is not a word this room knows' % (room, word))
                problems += 1
        noun = noun.split(',')[0]
        if phrases and not any(noun in lookable.get(s, ()) for s in [room] + regions.get(room, []) + [0]):
            print('room %d: no look sentence takes "%s" (the hand may still work)' % (room, noun))
        if not (0 <= l < r <= 320 and 10 <= t < b <= 200):
            print('room %d: box %d %d %d %d (%s) outside the picture or empty' % (room, l, t, r, b, noun))
            problems += 1
        boxes.append((l, t, r, b, noun))
    pic = os.path.join(pics, 'pic_%03d.png' % room)
    if not os.path.exists(pic):
        continue
    im = Image.open(pic).convert('RGB').resize((960, 600), Image.NEAREST)
    d = ImageDraw.Draw(im)
    # biggest first so the small (winning) boxes are drawn on top
    for i, (l, t, r, b, noun) in enumerate(sorted(boxes, key=lambda x: -(x[2] - x[0]) * (x[3] - x[1]))):
        c = COLOURS[i % len(COLOURS)]
        d.rectangle([l * 3, t * 3, r * 3 - 1, b * 3 - 1], outline=c, width=2)
        d.rectangle([l * 3 + 2, t * 3 + 2, l * 3 + 8 + 7 * len(noun), t * 3 + 15], fill=(0, 0, 0))
        d.text((l * 3 + 5, t * 3 + 3), noun, fill=c)
    im.save(os.path.join(out, 'room_%03d.png' % room))
print('%d problems' % problems)
