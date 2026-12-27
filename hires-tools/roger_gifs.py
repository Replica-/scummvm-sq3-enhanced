"""Walking gifs: B and C in four directions, and the three crossing the first scene. usage: roger_gifs.py OUTDIR"""
import sys

src = open('hires-tools/roger_compare.py', encoding='utf-8').read()
exec(src[:src.index('board = ')])


def save(frames, name, ms):
    mix = Image.new('RGB', (frames[0].width, frames[0].height * 2))
    mix.paste(frames[0], (0, 0))
    mix.paste(frames[len(frames) // 2], (0, frames[0].height))
    # half the colours for the figures, half for the picture
    figs = [np.asarray(cel(p, l, 2)) for _, p in SETS for l in (0, 2, 3)]
    px = np.concatenate([f[f[..., 3] > 0][:, :3] for f in figs])
    px = np.vstack([px, [(255, 196, 92)] * 200]).astype(np.uint8)
    one = Image.fromarray(px[:len(px) // 64 * 64].reshape(-1, 64, 3)).quantize(110, Image.Quantize.MAXCOVERAGE, kmeans=4).getpalette()[:330]
    two = mix.quantize(140, dither=Image.Dither.NONE).getpalette()[:420]
    pal = Image.new('P', (1, 1))
    pal.putpalette((one + two + [0] * 768)[:768])
    fs = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    fs[0].save(out + '/' + name, save_all=True, append_images=fs[1:], duration=ms, loop=0)


cw, ch = 330, 620
cell = floor.resize((cw, ch), Image.LANCZOS)
for n, p in SETS[1:]:
    base = Image.new('RGB', (4 * cw, ch + 44), (14, 17, 23))
    for l, name in enumerate(('Right', 'Left', 'Front', 'Back')):
        base.paste(cell, (l * cw, 44))
        ImageDraw.Draw(base).text((l * cw + cw // 2, 22), '%s: %s' % (n, name), font=text(26), fill=(255, 196, 92), anchor='mm')
    frames = []
    for t in range(24):
        im = base.copy()
        for l in range(4):
            stand(im, up(cel(p, l, t % COUNT[l]), 4), l * cw + cw // 2, ch + 10, 90)
        frames.append(im)
    save(frames, 'walk_%s.gif' % n.lower(), 110)

# across the scene at game size: 3 of the game's pixels a frame, 24 on the 2560 screen
x0, y0, w, h = 640, 900, 1280, 660
view = ROOM.crop((x0, y0, x0 + w, y0 + h))
frames = []
for t in range(40):
    im = view.copy()
    for i, (n, p) in enumerate(SETS):
        x = 60 + i * 170 + t * 20
        s = up(cel(p, 0, t % 8), 2)
        stand(im, s, x, 500, 62)
        ImageDraw.Draw(im).text((x, 530), n.split()[0], font=text(24), fill=(255, 196, 92), anchor='mm', stroke_width=3, stroke_fill=(0, 0, 0))
    frames.append(im)
save(frames, 'walk_scene.gif', 110)
