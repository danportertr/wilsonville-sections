import pickle, json, re, io, os, warnings, math
warnings.filterwarnings('ignore')
import numpy as np
from collections import defaultdict
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.lib.colors import HexColor, white, black
from shapely.geometry import box, LineString, Polygon, MultiPolygon
from shapely.strtree import STRtree
import qrcode

URL = 'https://danportertr.github.io/wilsonville-sections/'
S = pickle.load(open('s2.pkl', 'rb')); T = pickle.load(open('s3.pkl', 'rb'))
homes = S['homes']; turfs = T['turfs']; nbhds = T['nbhds']
xy = np.array([[h['x'], h['y']] for h in homes], float)
D = json.load(open('../sections.json'))
colidx = {t['id']: t['c'] for t in D['turfs']}
PAL = ['#3b8ea5', '#e0a339', '#7a9e4a', '#c56b8a', '#8a6fc9', '#d9734e']
INK = HexColor('#1b2422'); MUTED = HexColor('#5d6b68'); ACC = HexColor('#0f6b5c')
sg = [(nm, t, g) for nm, t, g in S['street_geoms']]
stree = STRtree([g for _, _, g in sg])
ptree = STRtree([t['poly'] for t in turfs])
RIVER = S.get('river')
# property lines from step 5 (optional) and which section each home is in
LOTS = pickle.load(open('lots.pkl', 'rb')) if os.path.exists('lots.pkl') else []
ltree = STRtree([g for _, g in LOTS]) if LOTS else None
home_turf = {i: t['id'] for t in turfs for i in t['members']}
W, H = letter
M = 36

def pretty(s):
    s = re.sub(r'^(SW|NE|NW|SE) ', '', s)
    return ' '.join(w.capitalize() if not re.match(r'^\d', w) else w.lower() for w in s.split())

def numval(s):
    m = re.match(r'\d+', s); return int(m.group()) if m else 0

class Frame:
    def __init__(self, ext, x, y, w, h):
        x0, y0, x1, y1 = ext
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        s = min(w / (x1 - x0), h / (y1 - y0))
        self.s = s; self.cx, self.cy = cx, cy; self.fx, self.fy, self.fw, self.fh = x, y, w, h
        self.ext = (cx - w / 2 / s, cy - h / 2 / s, cx + w / 2 / s, cy + h / 2 / s)
    def p(self, X, Y):
        return self.fx + self.fw / 2 + (X - self.cx) * self.s, self.fy + self.fh / 2 + (Y - self.cy) * self.s

def path_lines(c, fr, geom):
    for g in getattr(geom, 'geoms', [geom]):
        pts = list(g.coords)
        if len(pts) < 2: continue
        pa = c.beginPath(); pa.moveTo(*fr.p(*pts[0]))
        for q in pts[1:]: pa.lineTo(*fr.p(*q))
        c.drawPath(pa, stroke=1, fill=0)

def path_poly(c, fr, geom, stroke=1, fill=1):
    for g in getattr(geom, 'geoms', [geom]):
        if g.is_empty: continue
        pa = c.beginPath()
        for ring in [g.exterior] + list(g.interiors):
            pts = list(ring.coords); pa.moveTo(*fr.p(*pts[0]))
            for q in pts[1:]: pa.lineTo(*fr.p(*q))
            pa.close()
        c.drawPath(pa, stroke=stroke, fill=fill, fillMode=1)

def halo_text(c, x, y, txt, font, size, angle=0, color=INK, align='center'):
    c.saveState(); c.translate(x, y); c.rotate(angle)
    c.setFont(font, size)
    tw = c.stringWidth(txt, font, size)
    ox = -tw / 2 if align == 'center' else 0
    c.saveState()
    t = c.beginText(ox, -size * 0.35); t.setFont(font, size); t.setTextRenderMode(1)
    c.setStrokeColor(white); c.setLineWidth(size * 0.35); c.setLineJoin(1)
    t.textOut(txt); c.drawText(t)
    c.restoreState()
    t2 = c.beginText(ox, -size * 0.35); t2.setFont(font, size); t2.setTextRenderMode(0)
    c.setFillColor(color); t2.textOut(txt); c.drawText(t2)
    c.restoreState()

def draw_map(c, fr, focus=None, label_turfs=True, house_nums=False, street_font=6.5):
    x0, y0, x1, y1 = fr.ext
    vb = box(x0, y0, x1, y1)
    c.saveState()
    pa = c.beginPath(); pa.rect(fr.fx, fr.fy, fr.fw, fr.fh); c.clipPath(pa, stroke=0, fill=0)
    c.setFillColor(HexColor('#eef1ee')); c.rect(fr.fx, fr.fy, fr.fw, fr.fh, stroke=0, fill=1)
    if RIVER is not None:   # the Willamette, under everything else
        wv = RIVER.intersection(vb)
        if not wv.is_empty:
            c.setFillColor(HexColor('#c3dcea'))
            path_poly(c, fr, wv, stroke=0, fill=1)
            if focus is None:
                rp = wv.representative_point(); halo_text(c, *fr.p(rp.x, rp.y), 'WILLAMETTE RIVER', 'Helvetica-Oblique', 5.5, 0, HexColor('#4f7f99'))
    idx = stree.query(vb)
    minor = [sg[i] for i in idx if sg[i][1] not in (1110, 1300, 1400)]
    major = [sg[i] for i in idx if sg[i][1] in (1110, 1300, 1400)]
    c.setLineCap(1); c.setLineJoin(1)
    lw = max(2.2, min(6, fr.s * 32))
    for group, case, fill, w in ((minor, '#b9c2bf', '#ffffff', lw), (major, '#c9a64a', '#f6d98a', lw * 1.5)):
        c.setStrokeColor(HexColor(case)); c.setLineWidth(w + 1.2)
        for _, _, g in group: path_lines(c, fr, g)
        c.setStrokeColor(HexColor(fill)); c.setLineWidth(w)
        for _, _, g in group: path_lines(c, fr, g)
    # property lines: this section's lots darker, the neighbors' lighter
    if focus is not None and ltree is not None:
        c.setLineWidth(0.35)
        for mine, shade in ((False, '#c3cbc8'), (True, '#8d9995')):
            c.setStrokeColor(HexColor(shade))
            for j in ltree.query(vb):
                if (LOTS[j][0] == focus['id']) == mine: path_poly(c, fr, LOTS[j][1], fill=0)
    # turfs
    for j in ptree.query(vb):
        t = turfs[j]
        col = HexColor(PAL[colidx[t['id']] % 6])
        if focus is None:
            c.setFillColor(col); c.setFillAlpha(0.35); c.setStrokeColor(col); c.setStrokeAlpha(0.95); c.setLineWidth(0.7)
            path_poly(c, fr, t['poly'])
        elif t['id'] != focus['id']:
            c.setFillAlpha(0); c.setStrokeColor(MUTED); c.setStrokeAlpha(0.6); c.setLineWidth(0.6); c.setDash(2, 2)
            path_poly(c, fr, t['poly'], fill=0); c.setDash()
    c.setFillAlpha(1); c.setStrokeAlpha(1)
    if focus is not None:
        col = HexColor(PAL[colidx[focus['id']] % 6])
        c.setFillColor(col); c.setFillAlpha(0.18); c.setStrokeColor(col); c.setLineWidth(2)
        path_poly(c, fr, focus['poly']); c.setFillAlpha(1)
    # street labels
    placed = []
    best = {}
    for nm, tp, g in minor + major:
        if tp in (1121, 1122, 1123, 1800) or not nm: continue
        gi = g.intersection(vb.buffer(-30 / fr.s))
        for part in getattr(gi, 'geoms', [gi]):
            if part.is_empty or part.geom_type != 'LineString': continue
            pts = list(part.simplify(15).coords)
            for a, b in zip(pts, pts[1:]):
                L = math.dist(a, b)
                if nm not in best or L > best[nm][0]: best[nm] = (L, a, b, tp)
    for nm, (L, a, b, tp) in sorted(best.items(), key=lambda kv: -kv[1][0]):
        txt = pretty(nm).upper()
        fs = street_font + (1 if tp in (1110, 1300, 1400) else 0)
        tw = c.stringWidth(txt, 'Helvetica-Bold', fs)
        if L * fr.s < tw * 0.8: continue
        mx, my = fr.p((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if any(abs(mx - q[0]) < 45 and abs(my - q[1]) < 12 for q in placed): continue
        placed.append((mx, my))
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        if ang > 90: ang -= 180
        if ang < -90: ang += 180
        halo_text(c, mx, my, txt, 'Helvetica-Bold', fs, ang, color=HexColor('#47524f'))
    # homes
    if focus is not None:
        m = focus['members']
        # faded dots: homes in the sections next door
        r = max(1.6, min(3, fr.s * 14))
        c.setFillAlpha(0.4)
        for i in np.flatnonzero((xy[:, 0] > x0) & (xy[:, 0] < x1) & (xy[:, 1] > y0) & (xy[:, 1] < y1)):
            tid = home_turf.get(int(i))
            if tid is None or tid == focus['id']: continue
            c.setFillColor(HexColor(PAL[colidx[tid] % 6]))
            px, py = fr.p(*xy[i]); c.circle(px, py, r * 0.8, stroke=0, fill=1)
        c.setFillAlpha(1)
        c.setFillColor(HexColor(PAL[colidx[focus['id']] % 6])); c.setStrokeColor(INK); c.setLineWidth(0.5)
        r = max(1.6, min(3, fr.s * 14))
        for i in m:
            px, py = fr.p(*xy[i]); c.circle(px, py, r, stroke=1, fill=1)
        if house_nums:
            hp = []
            for i in sorted(m, key=lambda i: numval(homes[i]['num'])):
                px, py = fr.p(*xy[i])
                if any(abs(px - q[0]) < 17 and abs(py - q[1]) < 6 for q in hp + placed): continue
                hp.append((px, py))
                halo_text(c, px + r + 1, py, homes[i]['num'], 'Helvetica', 5, 0, INK, align='left')
    if label_turfs:
        for j in ptree.query(vb):
            t = turfs[j]
            if focus is not None and t['id'] == focus['id']: continue
            rp = t['poly'].representative_point()
            if not vb.contains(rp): continue
            px, py = fr.p(rp.x, rp.y)
            halo_text(c, px, py, t['id'], 'Helvetica-Bold', 7 if focus is None else 6.5, 0, INK if focus is None else MUTED)
    c.restoreState()
    c.setStrokeColor(HexColor('#c4ccc9')); c.setLineWidth(0.6); c.rect(fr.fx, fr.fy, fr.fw, fr.fh, stroke=1, fill=0)

def qr_img(data):
    q = qrcode.QRCode(border=1, box_size=6); q.add_data(data); q.make()
    b = io.BytesIO(); q.make_image().save(b, format='PNG'); b.seek(0)
    return ImageReader(b)

def footer(c, note):
    c.setFont('Helvetica', 6.5); c.setFillColor(MUTED)
    c.drawString(M, 22, 'Single-family lots: Oregon Metro RLIS, Nov 2026. Newer homes may be missing; apartments and condos excluded.')
    c.drawRightString(W - M, 22, note)

def turf_page(c, t):
    m = t['members']
    nstreets = len({homes[i]['street'] for i in m})
    # header
    c.setFillColor(INK); c.setFont('Helvetica-Bold', 28); c.drawString(M, H - M - 22, t['id'])
    c.setFont('Helvetica', 11); c.setFillColor(MUTED)
    c.drawString(M, H - M - 40, f"{t['nbhd']}  ·  {len(m)} homes  ·  {nstreets} street{'s' if nstreets > 1 else ''}")
    c.setFont('Helvetica', 8)
    c.drawString(M, H - M - 54, 'Volunteer: ______________________________    Date: ____________    Done: ____ / ' + str(len(m)))
    c.drawImage(qr_img(f'{URL}#{t["id"]}'), W - M - 62, H - M - 62, 62, 62)
    c.setFont('Helvetica', 6); c.drawRightString(W - M - 66, H - M - 8, 'Scan for the')
    c.drawRightString(W - M - 66, H - M - 16, 'live map')
    # list layout first to know height
    groups = defaultdict(list)
    for i in m: groups[homes[i]['street']].append(homes[i]['num'])
    order = sorted(groups, key=lambda s: -len(groups[s]))
    colw = (W - 2 * M - 2 * 12) / 3
    lines = []  # (kind, text|items)
    for st in order:
        nums = sorted(groups[st], key=numval)
        lines.append(('h', f'{pretty(st)}  ({len(nums)})'))
        for lab, arr in (('Odd', [n for n in nums if numval(n) % 2]), ('Even', [n for n in nums if not numval(n) % 2])):
            if not arr: continue
            step = max(36, max(c.stringWidth(n, 'Helvetica', 8) for n in arr) + 14)
            per = max(1, int((colw - 24) // step))
            for k in range(0, len(arr), per):
                lines.append(('r', (lab if k == 0 else '', arr[k:k + per], step)))
        lines.append(('g', None))
    LH = 11.5
    total = sum(LH if k != 'g' else 4 for k, _ in lines)
    list_h = min(max(total / 3 + 30, 150), 330)
    map_top = H - M - 70
    map_bot = M + 14 + list_h
    pts = xy[m]
    x0, y0 = pts.min(0) - 220; x1, y1 = pts.max(0) + 220
    fr = Frame((x0, y0, x1, y1), M, map_bot, W - 2 * M, map_top - map_bot)
    draw_map(c, fr, focus=t, house_nums=True)
    # scale bar
    ft = 500 if fr.s * 500 < 160 else 250
    bx, by = M + 8, map_bot + 8
    c.setFillColor(white); c.rect(bx - 3, by - 3, ft * fr.s + 40, 12, stroke=0, fill=1)
    c.setStrokeColor(INK); c.setLineWidth(1.2); c.line(bx, by + 2, bx + ft * fr.s, by + 2)
    c.setFont('Helvetica', 6.5); c.setFillColor(INK); c.drawString(bx + ft * fr.s + 4, by, f'{ft} ft')
    # list
    y = map_bot - 18; col = 0; x = M
    c.setFont('Helvetica-Bold', 9); c.setFillColor(ACC); c.drawString(M, y + 2, 'WALK LIST'); y -= 14
    top = y
    for kind, val in lines:
        need = LH if kind != 'g' else 4
        if kind == 'h': need = 2 * LH
        if y - need < M + 10:
            col += 1; x = M + col * (colw + 12); y = top
            if col > 2: break
        if kind == 'h':
            c.setFont('Helvetica-Bold', 8.5); c.setFillColor(INK); c.drawString(x, y, val); y -= LH
        elif kind == 'r':
            lab, arr, step = val
            c.setFont('Helvetica', 6.5); c.setFillColor(MUTED); c.drawString(x, y, lab)
            xx = x + 22
            c.setFont('Helvetica', 8); c.setFillColor(INK)
            for n in arr:
                c.setStrokeColor(MUTED); c.setLineWidth(0.5); c.rect(xx, y - 1, 6.5, 6.5, stroke=1, fill=0)
                c.drawString(xx + 9, y, n); xx += step
            y -= LH
        else:
            y -= 4
    footer(c, 'Gray lines: property lines. Faded dots: other sections.')

def overview_pages(c):
    c.setFillColor(INK); c.setFont('Helvetica-Bold', 22); c.drawString(M, H - M - 18, 'Wilsonville neighborhood sections')
    c.setFont('Helvetica', 10); c.setFillColor(MUTED)
    c.drawString(M, H - M - 34, f'{len(homes):,} single-family homes  ·  {len(turfs)} sections of about 50–90 homes  ·  {len(nbhds)} neighborhoods')
    fr = Frame((xy[:, 0].min() - 300, xy[:, 1].min() - 300, xy[:, 0].max() + 300, xy[:, 1].max() + 300), M, M + 210, W - 2 * M, H - 2 * M - 50 - 210)
    draw_map(c, fr, focus=None, label_turfs=True, street_font=5)
    y = M + 196; x = M; colw = (W - 2 * M) / 3
    c.setFont('Helvetica-Bold', 9); c.setFillColor(ACC); c.drawString(M, y, 'NEIGHBORHOODS'); y -= 14
    rows = [(n['name'], f"{n['homes']:,} homes", f"{n['turfs'][0]}–{n['turfs'][-1]}" if len(n['turfs']) > 1 else n['turfs'][0]) for n in nbhds]
    top = y
    ncol = max(3, math.ceil(len(rows) / 4)); colw = (W - 2 * M) / ncol   # 4 rows per column
    for k, (a, b, cc) in enumerate(rows):
        cx = M + (k // 4) * colw; cy = top - (k % 4) * 36
        c.setFont('Helvetica-Bold', 9); c.setFillColor(INK); c.drawString(cx, cy, a)
        c.setFont('Helvetica', 8 if ncol == 3 else 7); c.setFillColor(MUTED)
        c.drawString(cx, cy - 11, f"{b}  ·  section{'s' if '–' in cc else ''} {cc}")
    c.setFont('Helvetica', 8); c.setFillColor(MUTED)
    c.drawString(M, M + 40, 'Neighborhoods are split along I-5, the Willamette River and the main arterials; sections keep both sides of a street together where possible.')
    c.drawString(M, M + 28, f'Live map with a link for each section: {URL}')
    footer(c, 'Overview')

os.makedirs('../pdfs/sections', exist_ok=True)
allc = canvas.Canvas('../pdfs/Wilsonville_sections_all.pdf', pagesize=letter)
allc.setTitle('Wilsonville neighborhood sections')
overview_pages(allc); allc.showPage()
for t in turfs:
    turf_page(allc, t); allc.showPage()
    one = canvas.Canvas(f'../pdfs/sections/{t["id"]}.pdf', pagesize=letter); one.setTitle(f'Section {t["id"]}')
    turf_page(one, t); one.showPage(); one.save()
allc.save()
print('done')
