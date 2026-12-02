import sys, os, glob, csv, collections, re, zipfile
from PIL import Image, ImageChops
SRC, CSVF, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
photos = {}
for f in glob.glob(os.path.join(SRC, '*')):
    m = re.search(r'_([A-Z0-9-]+)\.(png|jpg)$', f)
    if m: photos[m.group(1)] = f
share = {  # model -> photo model (from 사진목록.md)
 'AR60F13C13WS':'AR60F07C11WS','AR60F16C14WS':'AR60F07C11WS',
 'SW09GK1WAS':'SW07GK1WES','SW11GK1WAS':'SW07GK1WES','SW13GK1WAS':'SW07GK1WES','SW16FK1WBS':'SW07GK1WES',
 'SQ09GK1WES':'SW07GK1WES','SQ11GK1WES':'SW07GK1WES','SQ13GK1WAS':'SW07GK1WES','SQ16GK1WAS':'SW07GK1WES',
 'SQ07GJ3WES':'SW07GJ1WAS','SQ09GJ1WAS':'SW07GJ1WAS','SQ10GJ1WAS':'SQ06GJ1WFS',
 'DARP-0091GAWSD':'DARP-0071GAWSD','DARP-0121GAWSD':'DARP-0071GAWSD','DARP-0141GAWSD':'DARP-0071GAWSD','DARP-0161GAWSD':'DARP-0071GAWSD',
 'CSV-Q096B':'CSV-Q076B','CSV-Q097A':'CSV-Q077A','CSV-Q136B':'CSV-Q077A','DARB-0061GAWSD':'DARB-0062GDWSD'}
def load(model):
    im = Image.open(photos[share.get(model, model)])
    im = im.convert('RGBA'); bg = Image.new('RGBA', im.size, (255,255,255,255)); bg.alpha_composite(im); im = bg.convert('RGB')
    d = ImageChops.difference(im, Image.new('RGB', im.size, (255,255,255))).convert('L').point(lambda p: 255 if p > 14 else 0)
    return im.crop(d.getbbox())
def square(ims, size=1000, pad=70, gap=40):
    canvas = Image.new('RGB', (size, size), 'white')
    w = size - 2*pad
    scaled = [im.resize((w, int(im.height*w/im.width)), Image.LANCZOS) for im in ims]
    total = sum(s.height for s in scaled) + gap*(len(scaled)-1)
    if total > size - 2*pad:
        k = (size-2*pad-gap*(len(scaled)-1)) / sum(s.height for s in scaled)
        scaled = [s.resize((int(s.width*k), int(s.height*k)), Image.LANCZOS) for s in scaled]
        total = sum(s.height for s in scaled) + gap*(len(scaled)-1)
    y = (size-total)//2
    for s in scaled:
        canvas.paste(s, ((size-s.width)//2, y)); y += s.height + gap
    return canvas
rows = list(csv.DictReader(open(CSVF, encoding='utf-8-sig')))
os.makedirs(OUT, exist_ok=True)
missing = set()
# per-model option images
md = os.path.join(OUT, '모델별'); os.makedirs(md, exist_ok=True)
for r in rows:
    model = r['옵션값'].split(' ', 1)[1]
    try: square([load(model)]).save(os.path.join(md, f"{r['옵션값'].replace(' ','_')}.jpg"), quality=92)
    except KeyError: missing.add(model)
# per-product main image: one photo per brand (cheapest of each brand), max 3
groups = collections.OrderedDict()
for r in rows: groups.setdefault((r['상품번호'], r['상품명(예시)']), []).append(r)
rd = os.path.join(OUT, '대표이미지'); os.makedirs(rd, exist_ok=True)
for (no, name), rs in groups.items():
    seen = collections.OrderedDict()
    for r in sorted(rs, key=lambda r: int(r['실제 판매가'])):
        b, m = r['옵션값'].split(' ', 1)
        if b not in seen and (share.get(m, m) in photos): seen[b] = m
    pri={'삼성':0,'LG':1,'캐리어':2,'마이디어':3}
    pick = [seen[b] for b in sorted(seen,key=lambda b:pri.get(b,9))][:3]
    label = re.search(r'(\d+평) 벽걸이 에어컨 (\S+)', name).group(0).replace(' 벽걸이 에어컨 ', '_')
    square([load(m) for m in pick]).save(os.path.join(rd, f"{int(no):02d}_{label}.jpg"), quality=92)
print('missing', missing)
