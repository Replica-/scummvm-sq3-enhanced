"""img2img many images in one Fooocus process (the model loads once).

usage (Fooocus python): sd_batch.py JOBS.json
JOBS.json: {"neg": "...", "denoise": 0.5, "seed": 4242, "cfg": 5.0, "steps": 30,
            "jobs": [{"image": "in.png", "out": "out.png", "prompt": "..."}]}
Existing outputs are skipped, so a rerun continues where it stopped.
"""
import json
import os
import sys

FOOOCUS = 'C:/development/fooocus/Fooocus_win64_2-5-0/Fooocus'
spec = json.load(open(sys.argv[1]))
jobs = [j for j in spec['jobs'] if not os.path.exists(j['out'])]
print('%d jobs to run' % len(jobs), flush=True)
if not jobs:
    sys.exit()

sys.argv = [sys.argv[0]]
sys.path.insert(0, FOOOCUS)
os.chdir(FOOOCUS)
import numpy as np
from PIL import Image
from modules import config
config.update_files()
from modules.patch import PatchSettings, patch_settings, patch_all
patch_all()
import modules.default_pipeline as pipeline
import modules.core as core

if 'loras' in spec:
    # e.g. [["pixel-art-xl.safetensors", 1.0]] - replaces Fooocus's default LoRAs for this batch
    pipeline.refresh_everything(refiner_model_name='None', base_model_name=config.default_base_model_name,
                                loras=[tuple(l) for l in spec['loras']], vae_name=config.default_vae)
    print('LoRAs:', spec['loras'], flush=True)
patch_settings[os.getpid()] = PatchSettings(sharpness=2.0, adaptive_cfg=7.0)
neg =pipeline.clip_encode(texts=[spec['neg']], pool_top_k=1)
cond_cache = {}
for j in jobs:
    if j['prompt'] not in cond_cache:
        cond_cache[j['prompt']] = pipeline.clip_encode(texts=[j['prompt']], pool_top_k=1)
    src = Image.open(j['image']).convert('RGB')
    w, h = max(64, round(src.width / 64) * 64), max(64, round(src.height / 64) * 64)
    src = np.asarray(src.resize((w, h), Image.LANCZOS))
    latent = core.encode_vae(vae=pipeline.final_vae, pixels=core.numpy_to_pytorch(src))
    job_neg = neg
    if 'neg' in j:
        if j['neg'] not in cond_cache:
            cond_cache[j['neg']] = pipeline.clip_encode(texts=[j['neg']], pool_top_k=1)
        job_neg = cond_cache[j['neg']]
    img = pipeline.process_diffusion(positive_cond=cond_cache[j['prompt']], negative_cond=job_neg,
                                     steps=spec['steps'], switch=spec['steps'], width=w, height=h,
                                     image_seed=j.get('seed', spec['seed']), callback=None, sampler_name='dpmpp_2m_sde_gpu',
                                     scheduler_name='karras', latent=latent, denoise=j.get('denoise', spec['denoise']),
                                     tiled=False, cfg_scale=spec['cfg'], disable_preview=True)[0]
    os.makedirs(os.path.dirname(j['out']), exist_ok=True)
    Image.fromarray(img).save(j['out'])
    print(j['out'], flush=True)
print('DONE', flush=True)
