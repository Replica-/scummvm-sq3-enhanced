"""Run a 1x de-dither model (e.g. DitherDeleterV3-Smooth) over original pictures, keeping their size.
Run with ComfyUI's Python (has torch + spandrel). The model file is loaded weights-only (no pickled code).
usage: dedither.py MODEL.pth OUT_DIR PIC.png [PIC.png ...]"""
import os
import sys

import numpy as np
import torch
from PIL import Image
from spandrel import ModelLoader

model_path, out_dir = sys.argv[1], sys.argv[2]
os.makedirs(out_dir, exist_ok=True)
state = torch.load(model_path, map_location='cpu', weights_only=True)
if isinstance(state, dict) and 'params_ema' in state:
    state = state['params_ema']
elif isinstance(state, dict) and 'params' in state:
    state = state['params']
desc = ModelLoader().load_from_state_dict(state)
print('model:', desc.architecture.name, 'scale', desc.scale)
model = desc.model.cuda().eval()
for p in sys.argv[3:]:
    img = np.asarray(Image.open(p).convert('RGB')).astype(np.float32) / 255
    # pad by reflection so the edges get context, then crop back
    pad = 16
    x = np.pad(img, ((pad, pad), (pad, pad), (0, 0)), mode='reflect')
    t = torch.from_numpy(x).permute(2, 0, 1)[None].cuda()
    with torch.no_grad():
        y = model(t)[0].clamp(0, 1).permute(1, 2, 0).cpu().numpy()
    s = desc.scale
    y = y[pad * s:(pad + img.shape[0]) * s, pad * s:(pad + img.shape[1]) * s]
    Image.fromarray((y * 255).round().astype(np.uint8)).save(os.path.join(out_dir, os.path.basename(p)))
    print('done', os.path.basename(p))
