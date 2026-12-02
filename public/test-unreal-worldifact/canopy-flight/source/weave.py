"""Generate a repeatable, physically scaled 32 mm square of ripstop for the wing."""
from pathlib import Path
import numpy as np
from PIL import Image

out = Path(__file__).resolve().parents[1] / 'models' / 'ram-air-canopy' / 'textures'
out.mkdir(parents=True, exist_ok=True)
n = 1024
y, x = np.mgrid[0:n, 0:n] / n
# Interleaved yarn axes, basketweave crossovers and doubled reinforcement yarns.
wx, wy = x * 96, y * 96
ridge = lambda t: np.cos(2 * np.pi * t)
over = 0.5 + 0.5 * np.cos(np.pi * wx) * np.cos(np.pi * wy)
h = .48 * (over * ridge(wx) + (1-over) * ridge(wy))
for axis in (x, y):
    dist = np.abs((axis * 6 + .5) % 1 - .5)
    h += .58 * np.exp(-(dist / .037)**2) + .27 * np.exp(-((dist - .056) / .023)**2)
grad = lambda a, ax: (np.roll(a, -1, ax) - np.roll(a, 1, ax)) / 2
v = np.dstack((-grad(h, 1)*1.7, -grad(h, 0)*1.7, np.ones_like(h)))
v /= np.linalg.norm(v, axis=2)[:, :, None]
Image.fromarray(np.uint8(np.clip((v * .5 + .5)*255, 0, 255))).save(out / 'nylon-normal.png')
rough = np.clip(.535 + h*.058, .41, .67)
Image.fromarray(np.uint8(rough * 255)).save(out / 'nylon-roughness.png')
