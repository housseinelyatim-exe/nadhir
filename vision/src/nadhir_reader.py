# nadhir_reader.py : python nadhir_reader.py image.jpg
# Reads an image and returns a JSON in the dashboard format:
#   dials : dial_id, value, unit, confidence, status, message
#   lamps : lamp_id, state, confidence, status        (on / off, no colour)
# Models: G.pt (dial), K.pt (4 points), B.pt (lamps), in the folder given by NADHIR_MODELS.
import json, math, os, sys
from datetime import datetime, timezone
from pathlib import Path
import cv2, numpy as np

MODELS_DIR = Path(os.environ.get('NADHIR_MODELS', 'models'))
SITE_ID = 'site-01'

# Calibration: one dial = one entry. Without 'roi' (region [x1, y1, x2, y2] in pixels),
# dials are matched from left to right.
# Example: DIALS = [{'dial_id': 'oil_temp', 'vmin': 0, 'vmax': 120, 'unit': 'C', 'roi': None}]
DIALS = []
# Example: LAMPS = [{'lamp_id': 'alarm_red', 'roi': None}]
LAMPS = []
DEFAULT_DIAL = {'vmin': 0.0, 'vmax': 100.0, 'unit': '%', 'clockwise': True, 'a_min': 135.0, 'a_max': 45.0}

DIAL_OK, DIAL_UNCERTAIN = 0.6, 0.3      # dial confidence thresholds
LAMP_OK, LAMP_UNCERTAIN = 0.5, 0.3      # lamp confidence thresholds
USE_HSV_CHECK = False                   # True: cross-check on/off with brightness (confidence x 0.7 if they disagree)
END_TOL_DEG = 8.0                      # tolerance (degrees) at both ends of the scale

_M = {}
def models():
    if not _M:
        from ultralytics import YOLO
        for k in 'GKB':
            p = MODELS_DIR / (k + '.pt')
            if not p.exists():
                raise FileNotFoundError(str(p) + ' not found (environment variable NADHIR_MODELS = ' + str(MODELS_DIR) + ')')
            _M[k] = YOLO(str(p))
    return _M

# ---------- dials ----------
def quality_ok(crop):
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    bright, blur = g.mean(), cv2.Laplacian(g, cv2.CV_64F).var()
    return (35 < bright < 240) and blur > 15

def ang(c, p):
    # angle in degrees, clockwise on screen (y points down), between 0 and 360
    return math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) % 360

def frac_from_angles(a_t, a_min, a_max, clockwise=True):
    # needle position between 0 (min) and 1 (max); True if it is outside the scale
    d = (lambda a, b: (b - a) % 360) if clockwise else (lambda a, b: (a - b) % 360)
    sweep, pos = d(a_min, a_max), d(a_min, a_t)
    if sweep < 30:
        return None, True
    if pos <= sweep:
        return pos / sweep, False
    if pos - sweep <= END_TOL_DEG:          # slightly beyond max: tolerance, not a dead zone
        return 1.0, False
    if 360 - pos <= END_TOL_DEG:            # slightly before min (e.g. needle at 0): same
        return 0.0, False
    gap = 360 - sweep   # dead zone: snap to the nearest end of the scale
    return (0.0 if (pos - sweep) > gap / 2 else 1.0), True

def best_points(res, names):
    pts = {}
    for b in res.boxes:
        n, c = names[int(b.cls)], float(b.conf)
        x1, y1, x2, y2 = b.xyxy[0].tolist()
        if n not in pts or c > pts[n][2]:
            pts[n] = ((x1 + x2) / 2, (y1 + y2) / 2, c)
    return pts

def needle_hough(crop, c):
    h, w = crop.shape[:2]
    s = min(h, w)
    g = cv2.createCLAHE(2.0, (8, 8)).apply(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY))
    edges = cv2.Canny(cv2.GaussianBlur(g, (5, 5), 0), 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 40, minLineLength=int(0.25 * s), maxLineGap=8)
    best = None
    for x1, y1, x2, y2 in (np.asarray(lines).reshape(-1, 4) if lines is not None else []):
        L = math.hypot(x2 - x1, y2 - y1)
        dist = abs((y2 - y1) * c[0] - (x2 - x1) * c[1] + x2 * y1 - y2 * x1) / (L + 1e-6)
        if dist > 0.08 * s:
            continue
        far1 = math.hypot(x1 - c[0], y1 - c[1]) > math.hypot(x2 - c[0], y2 - c[1])
        if best is None or L > best[0]:
            best = (L, (x1, y1) if far1 else (x2, y2))
    return None if best is None else (best[1], min(1.0, best[0] / (0.45 * s)))

def read_dial(img, box, gconf, calib):
    x1, y1, x2, y2 = [int(v) for v in box]
    m = int(0.1 * max(x2 - x1, y2 - y1))
    crop = img[max(0, y1 - m):y2 + m, max(0, x1 - m):x2 + m]
    out = {'box': [x1, y1, x2, y2], 'value': None, 'confidence': 0.0,
           'status': 'REJECTED', 'message': 'check needed', 'method': None}
    if crop.size == 0 or not quality_ok(crop):
        return out
    pts = best_points(models()['K'].predict(crop, imgsz=640, conf=0.15, verbose=False)[0], models()['K'].names)
    cw = calib['clockwise']
    if {'center', 'tip', 'min', 'max'} <= set(pts):
        c, t, lo, hi = pts['center'], pts['tip'], pts['min'], pts['max']
        conf = float(np.mean([p[2] for p in (c, t, lo, hi)] + [gconf]))
        frac, dead = frac_from_angles(ang(c, t), ang(c, lo), ang(c, hi), cw)
        method = 'keypoints'
    else:   # fallback: Hough line + calibrated angles
        c = pts['center'] if 'center' in pts else (crop.shape[1] / 2, crop.shape[0] / 2)
        r = needle_hough(crop, c)
        if r is None:
            return out
        conf, method = r[1] * 0.7, 'hough'
        frac, dead = frac_from_angles(ang(c, r[0]), calib['a_min'], calib['a_max'], cw)
    if frac is None:
        return out
    if conf >= DIAL_OK and not dead and method == 'keypoints':
        status = 'OK'
    else:
        status = 'UNCERTAIN' if conf >= DIAL_UNCERTAIN else 'REJECTED'
    if status != 'REJECTED':
        msg = ''
        if status == 'UNCERTAIN':
            msg = 'needle outside scale' if dead else ('approximate reading' if method == 'hough' else 'low confidence')
        out.update(value=round(calib['vmin'] + frac * (calib['vmax'] - calib['vmin']), 2), message=msg)
    out.update(confidence=round(conf, 2), status=status, method=method)
    return out

# ---------- lamps (on / off, no colour) ----------
def lamp_on_hsv(crop):
    if crop.size == 0:
        return None
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, w = hsv.shape[:2]
    core = hsv[h // 4:3 * h // 4, w // 4:3 * w // 4].reshape(-1, 3)
    if core.shape[0] < 4:
        return None
    colored = (core[:, 1] > 90) & (core[:, 2] > 140)
    white = core[:, 2] > 235
    return bool(colored.mean() > 0.15 or white.mean() > 0.25)

def read_lamp(img, det):
    on, conf = det['label'] == 'lamp_on', det['conf']
    if USE_HSV_CHECK:
        x1, y1, x2, y2 = [int(v) for v in det['box']]
        hsv_on = lamp_on_hsv(img[max(0, y1):y2, max(0, x1):x2])
        if hsv_on is not None and hsv_on != on:
            conf *= 0.7
    status = 'OK' if conf >= LAMP_OK else ('UNCERTAIN' if conf >= LAMP_UNCERTAIN else 'REJECTED')
    return {'state': None if status == 'REJECTED' else ('on' if on else 'off'),
            'confidence': round(conf, 2), 'status': status}

# ---------- matching detections <-> configuration ----------
def _assign(dets, cfgs):
    # Returns a list of (config or None, detection or None): configs first, then detections without a config.
    pairs, used_d, used_c = {}, set(), set()
    for j, c in enumerate(cfgs):                       # 1) by region of interest
        r = c.get('roi')
        if not r:
            continue
        for i, d in enumerate(dets):
            cx, cy = (d['box'][0] + d['box'][2]) / 2, (d['box'][1] + d['box'][3]) / 2
            if i not in used_d and r[0] <= cx <= r[2] and r[1] <= cy <= r[3]:
                pairs[j] = i; used_d.add(i); used_c.add(j); break
    rest_d = sorted((i for i in range(len(dets)) if i not in used_d), key=lambda i: dets[i]['box'][0])
    rest_c = [j for j, c in enumerate(cfgs) if j not in used_c and not c.get('roi')]
    for i, j in zip(rest_d, rest_c):                   # 2) left -> right order
        pairs[j] = i; used_d.add(i); used_c.add(j)
    out = [(cfgs[j], dets[pairs[j]] if j in pairs else None) for j in range(len(cfgs))]   # 3) configs without a detection
    out += [(None, dets[i]) for i in rest_d if i not in used_d]                           # 4) detections without a config
    return out

def _inside(a, b):
    # Fraction of box a's area that lies inside box b
    w = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    area = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
    return w * h / area

def _boxes(res, names=None, with_label=False):
    out = []
    for b in res.boxes:
        d = {'box': [float(v) for v in b.xyxy[0].tolist()], 'conf': float(b.conf)}
        if with_label:
            d['label'] = names[int(b.cls)]
        out.append(d)
    return out

# ---------- reading an image ----------
def read_image_debug(src, timestamp=None):
    # Returns (reading in the dashboard format, debug info: boxes, method)
    img = src if isinstance(src, np.ndarray) else cv2.imread(str(src))
    if img is None:
        raise ValueError('unreadable image: ' + str(src))
    m = models()
    gd = _boxes(m['G'].predict(img, conf=0.3, verbose=False)[0])
    ld = _boxes(m['B'].predict(img, conf=0.3, verbose=False)[0], m['B'].names, with_label=True)
    # The lamp model also fires on round dial faces ("lamp_off"). A lamp box lying mostly inside a
    # detected dial is that dial, not a lamp: without this, a dial could take the alarm_red slot.
    ld = [l for l in ld if not any(_inside(l['box'], g['box']) > 0.6 for g in gd)]

    dials, dbg_d, extra = [], [], len(DIALS)
    for cfg, det in _assign(gd, DIALS):
        if cfg is None:
            extra += 1
        did = cfg.get('dial_id', 'dial_%d' % (DIALS.index(cfg) + 1)) if cfg else 'dial_%d' % extra
        calib = dict(DEFAULT_DIAL, **{k: v for k, v in (cfg or {}).items() if k in DEFAULT_DIAL})
        raw = read_dial(img, det['box'], det['conf'], calib) if det else \
              {'box': None, 'value': None, 'confidence': 0.0, 'status': 'REJECTED', 'message': 'check needed', 'method': None}
        dials.append({'dial_id': did, 'value': raw['value'], 'unit': calib['unit'],
                      'confidence': raw['confidence'], 'status': raw['status'], 'message': raw['message']})
        dbg_d.append({'dial_id': did, 'box': raw['box'], 'method': raw['method']})

    lamps, dbg_l, extra = [], [], len(LAMPS)
    for cfg, det in _assign(ld, LAMPS):
        if cfg is None:
            extra += 1
        lid = cfg.get('lamp_id', 'lamp_%d' % (LAMPS.index(cfg) + 1)) if cfg else 'lamp_%d' % extra
        r = read_lamp(img, det) if det else {'state': None, 'confidence': 0.0, 'status': 'REJECTED'}
        lamps.append({'lamp_id': lid, 'state': r['state'], 'confidence': r['confidence'], 'status': r['status']})
        dbg_l.append({'lamp_id': lid, 'box': det['box'] if det else None, 'conf': det['conf'] if det else 0.0})

    ts = timestamp or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return {'timestamp': ts, 'site_id': SITE_ID, 'dials': dials, 'lamps': lamps}, {'dials': dbg_d, 'lamps': dbg_l}

def read_image(src, timestamp=None):
    return read_image_debug(src, timestamp)[0]

def median_value(readings):
    # median of 5 successive readings; fewer than 3 valid readings: no value
    v = [r['value'] for r in readings if r['status'] != 'REJECTED' and r['value'] is not None]
    return float(np.median(v)) if len(v) >= 3 else None

def read_sequence(images):
    # reads 5 successive images and smooths each dial with the median (fewer than 3 valid readings: check needed)
    reads = [read_image(i) for i in images]
    last = reads[-1]
    for d in last['dials']:
        vals = [x for r in reads for x in r['dials'] if x['dial_id'] == d['dial_id']]
        med = median_value(vals)
        if med is None:
            d.update(value=None, status='REJECTED', message='check needed')
        else:
            d['value'] = round(med, 2)
            if d['status'] == 'REJECTED':
                d.update(status='UNCERTAIN', message='last image unreadable')
    return last

if __name__ == '__main__':
    print(json.dumps(read_image(sys.argv[1]), indent=2, ensure_ascii=False))
