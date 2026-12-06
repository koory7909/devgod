#!/usr/bin/env python3
"""랜선여행 제작 도구.

동선 JSON(trips/*.json) 하나로 아래를 한 번에 만든다.
  routes.json      정류장 사이 도로 경로 (온라인이면 OSRM, 아니면 직선 대체)
  timeline.json    장면별 시간표 (나레이션 길이에 맞춰 자동 계산)
  camera.csv       프레임별 카메라 경로 (KML LookAt 방식: 대상 좌표, 거리, 방향, 기울기)
  route.kml        Google Earth Pro에서 열어 볼 수 있는 경로 미리보기
  narration.md     나레이션 대본 (직접 고쳐 쓰는 용도)
  subtitles.srt    자막
  overlays/*.png   장소 이름 카드, 맛집 카드, 이동 정보, 출처 표기
  <id>.mp4         (--render) 배경 영상 + 오버레이 + 자막 + 음악/나레이션 합성

사용: python3 tools/lansun.py build nz-south [--render] [--placeholder]
"""
import argparse, csv, json, math, os, subprocess, sys, textwrap, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R_EARTH = 6371000.0

DEFAULT_CFG = {
    "fps": 30,
    "width": 1920,
    "height": 1080,
    "intro_sec": 8,
    "outro_sec": 8,
    "chars_per_sec": 5.5,      # 나레이션 속도 (공백 제외 글자 수 기준)
    "travel_range_m": 3000,    # 이동 중 카메라 거리
    "travel_tilt": 68,
    "stop_range_m": [4500, 2500],
    "stop_tilt": 62,
    "orbit_deg": 70,
    "max_turn_deg_per_sec": 25,
    "drive_kmh": 65,
    "attribution": "",           # Earth Studio가 렌더 시 출처를 자동으로 새겨 넣는다. 다른 소스를 쓸 때만 입력
    "font": "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "sub_font_name": "WenQuanYi Zen Hei",
}


# ---------- 지리 계산 ----------
def haversine(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R_EARTH * math.asin(math.sqrt(h))


def bearing(a, b):
    la1, la2, dlo = math.radians(a[0]), math.radians(b[0]), math.radians(b[1] - a[1])
    y = math.sin(dlo) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(dlo)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def angdiff(a, b):
    """b - a, -180..180"""
    return (b - a + 540) % 360 - 180


def smoothstep(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def great_circle(a, b, n=60):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = haversine(a, b) / R_EARTH
    if d < 1e-9:
        return [a, b]
    pts = []
    for i in range(n + 1):
        f = i / n
        A, B = math.sin((1 - f) * d) / math.sin(d), math.sin(f * d) / math.sin(d)
        x = A * math.cos(la1) * math.cos(lo1) + B * math.cos(la2) * math.cos(lo2)
        y = A * math.cos(la1) * math.sin(lo1) + B * math.cos(la2) * math.sin(lo2)
        z = A * math.sin(la1) + B * math.sin(la2)
        pts.append((math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x))))
    return pts


class Path:
    def __init__(self, pts):
        self.pts = pts
        self.cum = [0.0]
        for i in range(1, len(pts)):
            self.cum.append(self.cum[-1] + haversine(pts[i - 1], pts[i]))
        self.total = self.cum[-1]

    def at(self, s):
        s = max(0.0, min(self.total, s))
        lo, hi = 0, len(self.cum) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.cum[mid] <= s:
                lo = mid
            else:
                hi = mid
        seg = self.cum[hi] - self.cum[lo]
        f = 0 if seg == 0 else (s - self.cum[lo]) / seg
        a, b = self.pts[lo], self.pts[hi]
        return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)

    def heading(self, s, look=1500.0):
        a, b = self.at(s), self.at(s + look)
        if haversine(a, b) < 1:
            a, b = self.at(s - look), self.at(s)
        return bearing(a, b)


# ---------- 입출력 ----------
def load_trip(trip_id):
    with open(os.path.join(ROOT, "trips", trip_id + ".json"), encoding="utf-8") as f:
        return json.load(f)


def load_cfg():
    cfg = dict(DEFAULT_CFG)
    p = os.path.join(ROOT, "config.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


def build_dir(trip_id):
    d = os.path.join(ROOT, "build", trip_id)
    os.makedirs(os.path.join(d, "overlays"), exist_ok=True)
    return d


def save_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


# ---------- 1. 경로 ----------
def fetch_osrm(a, b):
    url = ("https://router.project-osrm.org/route/v1/driving/"
           f"{a[1]},{a[0]};{b[1]},{b[0]}?overview=full&geometries=geojson")
    with urllib.request.urlopen(url, timeout=20) as r:
        j = json.load(r)
    coords = j["routes"][0]["geometry"]["coordinates"]
    return [(c[1], c[0]) for c in coords]


def step_routes(trip, bdir, offline=False):
    cache = os.path.join(bdir, "routes.json")
    if os.path.exists(cache):
        cached = json.load(open(cache, encoding="utf-8"))
        road_legs = {(l["from"], l["to"]) for l in trip["legs"] if l.get("mode") == "road"}
        straight_road = [r for r in cached if (r["from"], r["to"]) in road_legs and r["source"] != "osrm"]
        if offline or not straight_road:
            return cached
        print("  [경로] 저장된 직선 경로를 버리고 도로 경로를 다시 받는다")
    stops = {s["id"]: s for s in trip["stops"]}
    out = []
    for leg in trip["legs"]:
        a, b = stops[leg["from"]], stops[leg["to"]]
        pa, pb = (a["lat"], a["lon"]), (b["lat"], b["lon"])
        pts, source = None, "straight"
        if leg.get("mode") == "road" and not offline:
            try:
                pts, source = fetch_osrm(pa, pb), "osrm"
            except Exception as e:
                print(f"  [경로] {a['name_ko']}→{b['name_ko']} 도로 경로 실패, 직선 대체 ({type(e).__name__})")
        if pts is None:
            pts = great_circle(pa, pb)
        out.append({"from": leg["from"], "to": leg["to"], "source": source,
                    "points": [list(p) for p in pts]})
    save_json(cache, out)
    n_osrm = sum(1 for r in out if r["source"] == "osrm")
    print(f"  [경로] {len(out)}구간 (도로 {n_osrm}, 직선 {len(out) - n_osrm})")
    if n_osrm < len(out):
        print("  ※ 직선 구간이 있다. 인터넷이 되는 PC에서 build/<id>/routes.json을 지우고 다시 실행하면 도로를 받아온다.")
    return out


# ---------- 2. 시간표와 대본 ----------
def speak_sec(text, cfg):
    return max(1.0, len(text.replace(" ", "")) / cfg["chars_per_sec"])


def build_timeline(trip, routes, cfg):
    stops = trip["stops"]
    rmap = {(r["from"], r["to"]): Path([tuple(p) for p in r["points"]]) for r in routes}
    segs, t = [], 0.0

    def add(seg):
        nonlocal t
        seg["start"] = round(t, 3)
        t += seg["dur"]
        seg["end"] = round(t, 3)
        segs.append(seg)

    intro_text = f"{trip['title_ko']}. 지금부터 함께 떠나 볼까요?"
    add({"type": "intro", "dur": max(cfg["intro_sec"], speak_sec(intro_text, cfg) + 1.5),
         "stop": stops[0]["id"], "lines": [{"kind": "intro", "off": 0.8, "text": intro_text}]})

    for i, s in enumerate(stops):
        lines, off = [], 1.0
        arrive = f"{s['name_ko']}에 도착했습니다. {s['description_ko']}"
        lines.append({"kind": "desc", "off": off, "text": arrive})
        off += speak_sec(arrive, cfg) + 1.0
        food_start = off
        for f in s.get("food", []):
            txt = f"{f['name']}. {f['note']}."
            if not lines or lines[-1]["kind"] != "food":
                txt = f"{s['name_ko']}에서 들러 볼 만한 곳은 {txt}"
            lines.append({"kind": "food", "off": off, "text": txt})
            off += speak_sec(txt, cfg) + 0.6
        add({"type": "stop", "stop": s["id"], "day": s.get("day"),
             "dur": off + 1.2, "food_start": food_start if s.get("food") else None, "lines": lines})
        if i < len(stops) - 1:
            nxt = stops[i + 1]
            path = rmap[(s["id"], nxt["id"])]
            km = path.total / 1000
            mins = int(round(km / cfg["drive_kmh"] * 60 / 5.0) * 5)
            h, m = divmod(mins, 60)
            when = (f"{h}시간 " if h else "") + (f"{m}분" if m else "")
            txt = f"다음 목적지는 {nxt['name_ko']}. 약 {km:.0f}킬로미터, 차로 {when.strip() or '금방'} 걸립니다."
            dur = max(10.0, min(28.0, 6 + km * 0.05), speak_sec(txt, cfg) + 2.5)
            add({"type": "travel", "from": s["id"], "to": nxt["id"], "dur": dur, "km": round(km, 1),
                 "lines": [{"kind": "travel", "off": 1.0, "text": txt}]})

    outro = trip.get("ending", "다음 여행도 기대해 주세요.")
    add({"type": "outro", "dur": max(cfg["outro_sec"], speak_sec(outro, cfg) + 2.5),
         "stop": stops[-1]["id"], "lines": [{"kind": "outro", "off": 1.0, "text": outro}]})
    return {"total": round(t, 3), "segments": segs}


def write_narration(trip, tl, bdir):
    names = {s["id"]: s["name_ko"] for s in trip["stops"]}
    lines = [f"# {trip['title_ko']} 나레이션 대본", "",
             "자동 생성 초안. 직접 쓴 말투로 고쳐서 읽으면 수익화 심사에도 유리하다.", ""]
    for sg in tl["segments"]:
        mm, ss = divmod(int(sg["start"]), 60)
        label = {"intro": "오프닝", "outro": "엔딩"}.get(sg["type"])
        if sg["type"] == "stop":
            label = f"{names[sg['stop']]} (Day {sg['day']})"
        elif sg["type"] == "travel":
            label = f"이동: {names[sg['from']]} → {names[sg['to']]}"
        lines.append(f"## [{mm}:{ss:02d}] {label}")
        for ln in sg["lines"]:
            lines.append(ln["text"])
        lines.append("")
    open(os.path.join(bdir, "narration.md"), "w", encoding="utf-8").write("\n".join(lines))


def srt_time(x):
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def split_chunks(text, width=26):
    out = []
    for sent in [x.strip() for x in text.replace("? ", "?|").replace(". ", ".|").split("|") if x.strip()]:
        out.append("\n".join(textwrap.wrap(sent, width)) if len(sent) > width else sent)
    return out


def write_srt(tl, bdir, cfg):
    entries = []
    for sg in tl["segments"]:
        for k, ln in enumerate(sg["lines"]):
            t0 = sg["start"] + ln["off"]
            nxt = sg["start"] + (sg["lines"][k + 1]["off"] if k + 1 < len(sg["lines"]) else sg["dur"] - 0.3)
            t1 = min(nxt - 0.1, t0 + speak_sec(ln["text"], cfg) + 1.0)
            chunks = split_chunks(ln["text"])
            total = sum(len(c.replace("\n", "")) for c in chunks) or 1
            cur = t0
            for c in chunks:
                d = (t1 - t0) * len(c.replace("\n", "")) / total
                entries.append((cur, cur + d, c))
                cur += d
    with open(os.path.join(bdir, "subtitles.srt"), "w", encoding="utf-8") as f:
        for i, (a, b, c) in enumerate(entries, 1):
            f.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{c}\n\n")


# ---------- 3. 카메라 ----------
def build_camera(trip, routes, tl, cfg, bdir):
    stops = {s["id"]: s for s in trip["stops"]}
    rmap = {(r["from"], r["to"]): Path([tuple(p) for p in r["points"]]) for r in routes}
    fps = cfg["fps"]
    rows = []  # frame, t, lat, lon, range, heading_raw, tilt, seg
    prev_head = 0.0
    for si, sg in enumerate(tl["segments"]):
        n = max(1, int(round(sg["dur"] * fps)))
        for k in range(n):
            u = k / n
            if sg["type"] in ("intro", "outro"):
                s = stops[sg["stop"]]
                e = smoothstep(u if sg["type"] == "intro" else 1 - u)
                rng = 1.2e7 * (1 - e) ** 3 + cfg["stop_range_m"][0] * (1 - (1 - e) ** 3)
                tilt = cfg["stop_tilt"] * e
                lat, lon, head = s["lat"], s["lon"], prev_head + 20 * u
            elif sg["type"] == "stop":
                s = stops[sg["stop"]]
                e = smoothstep(u)
                rng = cfg["stop_range_m"][0] + (cfg["stop_range_m"][1] - cfg["stop_range_m"][0]) * e
                tilt = cfg["stop_tilt"]
                lat, lon = s["lat"], s["lon"]
                head = prev_head + cfg["orbit_deg"] * u
            else:
                p = rmap[(sg["from"], sg["to"])]
                dist = p.total * smoothstep(u * 1.0)
                lat, lon = p.at(dist)
                head = p.heading(dist)
                # 이동 중간에 카메라를 높이 띄워 빠른 속도가 어지럽지 않게 한다 (fly-to 연출)
                arc = math.sin(math.pi * u)
                peak = min(60000.0, max(10000.0, sg["km"] * 250.0))
                rng = cfg["travel_range_m"] + (peak - cfg["travel_range_m"]) * arc
                tilt = cfg["travel_tilt"] * (1 - 0.45 * arc)
            rows.append([len(rows) + 1, round(len(rows) / fps, 4), lat, lon, rng, head % 360, tilt, si])
        prev_head = rows[-1][5]
    # 방향 급회전 완화
    step = cfg["max_turn_deg_per_sec"] / fps
    h = rows[0][5]
    for r in rows:
        h = (h + max(-step, min(step, angdiff(h, r[5])))) % 360
        r[5] = h
    with open(os.path.join(bdir, "camera.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame", "time_s", "target_lat", "target_lon", "range_m", "heading_deg", "tilt_deg", "segment"])
        for r in rows:
            w.writerow([r[0], r[1], f"{r[2]:.6f}", f"{r[3]:.6f}", round(r[4], 1), round(r[5], 2), round(r[6], 1), r[7]])
    print(f"  [카메라] {len(rows)}프레임 ({len(rows) / fps / 60:.1f}분)")
    return rows


def write_kml(trip, routes, bdir):
    def coords(pts):
        return " ".join(f"{p[1]:.6f},{p[0]:.6f},0" for p in pts)
    k = ['<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
         f"<name>{trip['title_ko']}</name>"]
    for s in trip["stops"]:
        k.append(f"<Placemark><name>{s['name_ko']}</name><Point><coordinates>{s['lon']},{s['lat']},0</coordinates></Point></Placemark>")
    for r in routes:
        k.append(f"<Placemark><name>{r['from']}→{r['to']}</name><LineString><tessellate>1</tessellate>"
                 f"<coordinates>{coords(r['points'])}</coordinates></LineString></Placemark>")
    k.append("</Document></kml>")
    open(os.path.join(bdir, "route.kml"), "w", encoding="utf-8").write("".join(k))


# ---------- 4. 오버레이 ----------
def step_overlays(trip, tl, cfg, bdir):
    from PIL import Image, ImageDraw, ImageFont
    W, H = cfg["width"], cfg["height"]
    sc = H / 1080

    def font(px):
        return ImageFont.truetype(cfg["font"], int(px * sc))

    def panel(draw, box, fill=(12, 20, 28, 190)):
        draw.rounded_rectangle(box, radius=int(22 * sc), fill=fill)

    stops = {s["id"]: s for s in trip["stops"]}
    files = []

    def save(img, name, t0, t1):
        p = os.path.join(bdir, "overlays", name)
        img.save(p)
        files.append({"file": p, "t0": round(t0, 3), "t1": round(t1, 3)})

    for sg in tl["segments"]:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        if sg["type"] == "stop":
            s = stops[sg["stop"]]
            x0, y0 = int(70 * sc), int(70 * sc)
            panel(d, (x0, y0, x0 + int(720 * sc), y0 + int(210 * sc)))
            d.text((x0 + 36 * sc, y0 + 22 * sc), f"DAY {s['day']}", font=font(26), fill=(255, 205, 90, 255))
            d.text((x0 + 36 * sc, y0 + 62 * sc), s["name_ko"], font=font(64), fill=(255, 255, 255, 255))
            d.text((x0 + 36 * sc, y0 + 148 * sc), s["name_en"], font=font(30), fill=(200, 215, 225, 255))
            save(img, f"{sg['start']:07.2f}_stop_{s['id']}.png", sg["start"] + 0.5, sg["end"] - 0.5)
            foods = s.get("food", [])
            if foods and sg["food_start"] is not None:
                img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                d = ImageDraw.Draw(img)
                nf, wrap_w = font(26), 22
                rows = []
                for f in foods:
                    lines = textwrap.wrap(f["kind"] + " · " + f["note"], wrap_w)[:3]
                    rows.append((f["name"], lines))
                bw = int(760 * sc)
                bh = int(84 * sc) + sum(int((52 + 34 * len(ls) + 26) * sc) for _, ls in rows)
                bx, by = W - bw - int(70 * sc), int(70 * sc)
                panel(d, (bx, by, bx + bw, by + bh))
                d.text((bx + 34 * sc, by + 24 * sc), "맛집", font=font(32), fill=(255, 205, 90, 255))
                yy = by + 84 * sc
                for name, ls in rows:
                    d.text((bx + 34 * sc, yy), name, font=font(36), fill=(255, 255, 255, 255))
                    for j, ln in enumerate(ls):
                        d.text((bx + 34 * sc, yy + (52 + 34 * j) * sc), ln, font=nf, fill=(200, 215, 225, 255))
                    yy += (52 + 34 * len(ls) + 26) * sc
                save(img, f"{sg['start']:07.2f}_food_{s['id']}.png", sg["start"] + sg["food_start"] - 0.2, sg["end"] - 0.5)
        elif sg["type"] == "travel":
            a, b = stops[sg["from"]], stops[sg["to"]]
            txt = f"{a['name_ko']} → {b['name_ko']}   {sg['km']:.0f} km"
            tw = d.textlength(txt, font=font(40))
            panel(d, (int(70 * sc), int(70 * sc), int(70 * sc + tw + 72 * sc), int(70 * sc + 96 * sc)))
            d.text((int(106 * sc), int(92 * sc)), txt, font=font(40), fill=(255, 255, 255, 255))
            save(img, f"{sg['start']:07.2f}_travel_{a['id']}_{b['id']}.png", sg["start"] + 0.3, sg["end"] - 0.3)
        elif sg["type"] == "intro":
            txt = trip["title_ko"]
            f = font(76)
            tw = d.textlength(txt, font=f)
            panel(d, (int((W - tw) / 2 - 60 * sc), int(H * 0.72), int((W + tw) / 2 + 60 * sc), int(H * 0.72 + 140 * sc)))
            d.text(((W - tw) / 2, H * 0.72 + 28 * sc), txt, font=f, fill=(255, 255, 255, 255))
            save(img, f"{sg['start']:07.2f}_intro.png", sg["start"] + 1.0, sg["end"] - 0.5)
    if cfg["attribution"]:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        f = font(24)
        tw = d.textlength(cfg["attribution"], font=f)
        d.text((W - tw - 40 * sc, H - 54 * sc), cfg["attribution"], font=f, fill=(255, 255, 255, 220))
        save(img, "attribution.png", 0, tl["total"])
    save_json(os.path.join(bdir, "overlays.json"), files)
    print(f"  [오버레이] {len(files)}장")
    return files


# ---------- 5. 렌더 ----------
def step_render(trip_id, tl, overlays, cfg, bdir, args):
    W, H, fps = cfg["width"], cfg["height"], cfg["fps"]
    total = tl["total"] if not args.preview else min(args.preview, tl["total"])
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if args.frames:
        cmd += ["-framerate", str(fps), "-pattern_type", "glob", "-i", args.frames]
    else:
        cmd += ["-f", "lavfi", "-i", f"gradients=s={W}x{H}:r={fps}:speed=0.01:c0=0x16313f:c1=0x3b6b5a:duration={total}"]
    for o in overlays:
        cmd += ["-i", o["file"]]
    n_video = 1 + len(overlays)
    audio_inputs = []
    if args.voice:
        audio_inputs.append(("voice", args.voice))
    if args.music:
        audio_inputs.append(("music", args.music))
    for _, p in audio_inputs:
        cmd += ["-i", p]
    parts, last = [f"[0:v]scale={W}:{H},format=yuv420p[b0]"], "b0"
    for i, o in enumerate(overlays, 1):
        en = "" if o["t0"] == 0 and o["t1"] >= tl["total"] else f":enable='between(t,{o['t0']},{o['t1']})'"
        parts.append(f"[{last}][{i}:v]overlay=0:0:eof_action=repeat{en}[b{i}]")
        last = f"b{i}"
    style = f"FontName={cfg['sub_font_name']},FontSize=22,Outline=2,Shadow=0,MarginV=40,Alignment=2"
    parts.append(f"[{last}]subtitles=subtitles.srt:force_style='{style}'[v]")
    amap = []
    if audio_inputs:
        labels = []
        for j, (kind, _) in enumerate(audio_inputs):
            idx = n_video + j
            vol = 1.0 if kind == "voice" else 0.18
            parts.append(f"[{idx}:a]volume={vol},atrim=0:{total},apad[a{j}]")
            labels.append(f"[a{j}]")
        parts.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0[a]")
        amap = ["-map", "[a]"]
    cmd += ["-filter_complex", ";".join(parts), "-map", "[v]"] + amap
    cmd += ["-t", f"{total}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p"]
    if amap:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    out = f"{trip_id}{'_preview' if args.preview else ''}.mp4"
    cmd.append(out)
    print(f"  [렌더] {out} ({total:.0f}초) ...")
    subprocess.run(cmd, cwd=bdir, check=True)
    print(f"  [렌더] 완료: {os.path.join(bdir, out)}")


# ---------- 진입점 ----------
def main():
    ap = argparse.ArgumentParser(description="랜선여행 제작 도구")
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("trip")
    ap.add_argument("--render", action="store_true", help="mp4까지 합성")
    ap.add_argument("--frames", help="Earth Studio 렌더 이미지 glob (예: 'frames/*.png'). 없으면 임시 배경")
    ap.add_argument("--voice", help="나레이션 음성 파일")
    ap.add_argument("--music", help="배경음악 파일")
    ap.add_argument("--preview", type=float, help="앞 N초만 렌더")
    ap.add_argument("--offline", action="store_true", help="도로 경로를 받지 않고 직선 사용")
    args = ap.parse_args()

    cfg, trip, bdir = load_cfg(), load_trip(args.trip), build_dir(args.trip)
    print(f"== {trip['title_ko']} ==")
    routes = step_routes(trip, bdir, args.offline)
    tl = build_timeline(trip, routes, cfg)
    save_json(os.path.join(bdir, "timeline.json"), tl)
    print(f"  [시간표] {len(tl['segments'])}장면, 총 {tl['total'] / 60:.1f}분")
    write_narration(trip, tl, bdir)
    write_srt(tl, bdir, cfg)
    build_camera(trip, routes, tl, cfg, bdir)
    write_kml(trip, routes, bdir)
    overlays = step_overlays(trip, tl, cfg, bdir)
    if args.render:
        step_render(args.trip, tl, overlays, cfg, bdir, args)


if __name__ == "__main__":
    main()
