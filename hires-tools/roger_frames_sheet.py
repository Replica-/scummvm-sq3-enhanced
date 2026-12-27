"""Every walking frame, numbered, one sheet a version. usage: roger_frames_sheet.py OUTDIR"""
import sys

sys.argv = ['x', sys.argv[1]]
src = open('hires-tools/roger_compare.py', encoding='utf-8').read()
exec(src[:src.index("floor = ")])
K, CW, CH, LEFT = 4, 310, 640, 150
for n, p in SETS:
    im = Image.new('RGB', (LEFT + 8 * CW, 80 + 4 * CH), (84, 98, 108))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, im.width, 80), fill=(14, 17, 23))
    d.text((20, 40), n + ': all 28 walking frames', font=text(44), fill=(255, 196, 92), anchor='lm')
    for r, (l, name) in enumerate(((0, 'Right'), (1, 'Left'), (2, 'Front'), (3, 'Back'))):
        y = 80 + r * CH
        d.rectangle((0, y, im.width, y + CH - 4), fill=(84, 98, 108) if r % 2 else (76, 89, 99))
        d.text((20, y + CH // 2), name, font=text(38), fill=(240, 238, 226), anchor='lm')
        for c in range(COUNT[l]):
            s = up(cel(p, l, c), K)
            x = LEFT + c * CW + CW // 2
            im.paste(s, (x - s.width // 2, y + CH - 58 - s.height), s)
            d.text((x, y + CH - 30), str(c + 1), font=text(28), fill=(255, 196, 92), anchor='mm')
    im.save('%s/frames_%s.png' % (out, n.split()[0].lower()))
