"""AI-upscale every image in assets/img with Real-ESRGAN x4plus (local, MPS), keeping names and aspect ratios.
usage: python3 upscale.py <weights.pth> [files...]"""
import sys, os, glob, numpy as np, torch
from PIL import Image, ImageFilter
from spandrel import ModelLoader
W = sys.argv[1]
IMG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'img')
dev = 'mps' if torch.backends.mps.is_available() else 'cpu'
model = ModelLoader().load_from_file(W).to(dev).eval().half()
SKIP = {'og-image.jpg','hero.jpg','seal.png','facade.png'}
import fnmatch
SKIPPAT = ['eng-*','r-*','logo-*','em-*']
BIG = {'facade.webp': 3840}
def sr(rgb):  # rgb uint8 HxWx3 -> x4
    t = torch.from_numpy(rgb.copy()).half().div(255).permute(2, 0, 1)[None]
    _, _, h, w = t.shape; T, P = 512, 16
    out = torch.zeros(1, 3, h * 4, w * 4)
    for y in range(0, h, T):
        for x in range(0, w, T):
            y0, x0 = max(0, y - P), max(0, x - P); y1, x1 = min(h, y + T + P), min(w, x + T + P)
            with torch.no_grad():
                o = model(t[:, :, y0:y1, x0:x1].to(dev)).float().cpu()
            oy, ox = (y - y0) * 4, (x - x0) * 4; th, tw = min(T, h - y) * 4, min(T, w - x) * 4
            out[:, :, y * 4:y * 4 + th, x * 4:x * 4 + tw] = o[:, :, oy:oy + th, ox:ox + tw]
    return (out[0].clamp(0, 1).permute(1, 2, 0).numpy() * 255 + .5).astype(np.uint8)
files = sys.argv[2:] or sorted(glob.glob(os.path.join(IMG, '*')))
for f in files:
    n = os.path.basename(f)
    if n in SKIP or any(fnmatch.fnmatch(n,p) for p in SKIPPAT) or not n.lower().endswith(('.jpg', '.png', '.webp')): continue
    im = Image.open(f); W0, H0 = im.size
    target = BIG.get(n) or (min(W0 * 2, 3200) if W0 >= 400 else W0 * 3)
    th = round(H0 * target / W0)
    src = im.convert('RGBA') if im.mode in ('RGBA', 'LA', 'P') and 'A' in im.convert('RGBA').getbands() else im.convert('RGB')
    has_a = src.mode == 'RGBA' and np.asarray(src)[..., 3].min() < 255
    base = src if max(W0, H0) <= 1600 else src.resize((round(W0 * 1600 / max(W0, H0)), round(H0 * 1600 / max(W0, H0))), Image.LANCZOS)
    rgb = np.asarray(base.convert('RGB'))
    up = Image.fromarray(sr(rgb)).resize((target, th), Image.LANCZOS)
    # keep natural grain: blend a little of a plain lanczos upscale back in for photos
    lz = base.convert('RGB').resize((target, th), Image.LANCZOS)
    up = Image.blend(up, lz, 0.25).filter(ImageFilter.UnsharpMask(radius=1.0, percent=35, threshold=2))
    if has_a:
        a = base.getchannel('A')
        a_up = a.resize((target, th), Image.LANCZOS)
        up = up.convert('RGBA'); up.putalpha(a_up)
    if n.endswith('.jpg'):
        up.convert('RGB').save(f, quality=90, optimize=True, progressive=True)
    elif n.endswith('.webp'):
        up.save(f, quality=90, method=6)
    else:
        up.save(f, optimize=True)
    print(n, (W0, H0), '->', up.size, os.path.getsize(f) // 1024, 'KB', flush=True)
