"""Upscale with a ComfyUI upscale model on the CPU, so a busy GPU is left alone.

usage (ComfyUI's python_embeded): cpu_upscale.py MODEL IN.png OUT.png
"""
import sys
import numpy as np
import torch
import spandrel
from PIL import Image

torch.set_num_threads(4)
model = spandrel.ModelLoader(device='cpu').load_from_file(sys.argv[1]).eval()
a = np.asarray(Image.open(sys.argv[2]).convert('RGB')).astype(np.float32) / 255
with torch.inference_mode():
    out = model(torch.from_numpy(a.copy()).permute(2, 0, 1)[None])[0]
out = (out.clamp(0, 1).permute(1, 2, 0).numpy() * 255).round().astype(np.uint8)
Image.fromarray(out).save(sys.argv[3])
print(sys.argv[3], out.shape)
