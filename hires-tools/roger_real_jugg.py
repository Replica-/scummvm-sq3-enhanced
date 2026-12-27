"""Juggernaut looks of Roger that are not cartoons, on roger_real.py's adult guides. usage: roger_real_jugg.py DIR   -> DIR/jugg.json"""
import json
import os
import sys

out = os.path.abspath(sys.argv[1]).replace('\\', '/')
SIDE = {'0_2': 'side profile view facing right, mid stride, walking', '2_0': 'front view facing the camera, walking towards the camera'}
WHO = ('of a 30 year old man with short blond hair, wearing a worn light grey work jumpsuit with purple sleeves, dark leather belt, black work boots, '
       'full body, natural adult proportions, natural face, %s, plain flat green screen background')
NEG = ('cartoon, anime, comic, illustration of a child, child, boy, toddler, big head, chibi, doll, toy, plastic, big eyes, black outlines, line art, '
       'cel shading, pixel art, pixelated, blocky, extra limbs, extra fingers, deformed, text, logo, watermark, frame, scenery, shadow on background')
LOOKS = {   # guide, denoise, start of the prompt, end of it
    'P01': ('guide', .60, 'photograph', 'film still, soft cool overhead light, 35mm, detailed cloth'),
    'P02': ('guide', .70, 'photograph', 'film still, soft cool overhead light, 35mm, detailed cloth'),
    'P03': ('guide', .66, 'realistic oil painting', 'visible form, soft edges, muted natural colours, cool light from above'),
    'P04': ('guide', .66, '1970s science fiction paperback cover painting', 'realistic gouache, dramatic cool top light, deep shadows'),
    'P05': ('guide', .68, 'dark cinematic photograph', 'grimy oil stained cloth, tired stubbled face, low key lighting, cold rim light'),
    'P06': ('guide', .66, 'realistic digital concept art painting', 'film production design, soft brushwork, moody light, muted colours'),
    'P07': ('guide', .66, 'realistic modern video game character render', 'detailed skin, cloth folds, leather, soft studio light'),
    'P08': ('guide', .66, '1980s science fiction film still', 'film grain, practical costume, cool fluorescent light, easygoing half smile'),
    'P09': ('guidebig', .62, 'realistic painting', 'clear readable face, soft cool light, muted natural colours'),
    'P10': ('guidebig', .66, 'photograph', 'digitised actor of a 1990s adventure game, clear face, soft even light'),
}
jobs = [dict(image='%s/%s_%s.png' % (out, g, f), out='%s/%s_%s.png' % (out, k, f), denoise=d, prompt=a + ' ' + WHO % v + ', ' + b)
        for k, (g, d, a, b) in LOOKS.items() for f, v in SIDE.items()]
json.dump(dict(neg=NEG, denoise=.66, seed=4242, cfg=5.0, steps=30, jobs=jobs), open(out + '/jugg.json', 'w'), indent=1)
print(len(jobs))
