#!/usr/bin/env python3
"""
에피소드 JSON 하나로 유튜브 쇼츠 영상(1080x1920) + 썸네일 + 업로드용 메타데이터를 만든다.
TTS 없이 자막(텍스트 애니메이션) + 직접 합성한 배경음으로 구성 → 저작권 문제 없음.

사용법:
    python3 make_video.py episodes/ep001_money_rules.json
결과:
    output/<에피소드id>/video.mp4, thumbnail.png, metadata.json
"""
import json
import math
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FONT_DIR = ROOT / "fonts"
W, H = 1080, 1920
FPS = 30

THEMES = {
    "money": {"bg1": (12, 20, 38), "bg2": (6, 60, 70), "accent": (255, 200, 40), "text": (255, 255, 255), "sub": (170, 200, 215)},
    "dark":  {"bg1": (16, 16, 22), "bg2": (55, 20, 70), "accent": (255, 90, 120), "text": (255, 255, 255), "sub": (200, 190, 215)},
    "fresh": {"bg1": (10, 40, 35), "bg2": (20, 90, 60), "accent": (140, 255, 170), "text": (255, 255, 255), "sub": (190, 225, 205)},
    # 동양풍: 먹색 배경 + 한지색 글자 + 주홍 강조, 명조체, 한지 질감
    "saju":  {"bg1": (22, 19, 17), "bg2": (52, 32, 26), "accent": (238, 104, 74), "text": (246, 238, 220), "sub": (196, 182, 158),
              "family": "Serif", "grain": True},
}

_font_cache = {}


FAMILY = "Sans"  # 테마의 family 로 build()에서 바뀜 (Sans / Serif)


def font(weight, size):
    key = (FAMILY, weight, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(str(FONT_DIR / f"Noto{FAMILY}KR-{weight}.otf"), size)
    return _font_cache[key]


# ---------- 유틸 ----------
def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def wrap(draw, text, fnt, max_w):
    """한글은 글자 단위, 공백 우선으로 줄바꿈. '\n'은 강제 줄바꿈."""
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            trial = (cur + " " + word).strip()
            if draw.textlength(trial, font=fnt) <= max_w:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in word:  # 단어 자체가 길면 글자 단위로 자름
                if draw.textlength(cur + ch, font=fnt) <= max_w:
                    cur += ch
                else:
                    lines.append(cur)
                    cur = ch
        lines.append(cur)
    return lines


def make_background(theme, ep=None):
    """세로 그라디언트 + 은은한 원형 광원. 한 번만 만들고 재사용.
    saju 테마: 한지 질감(grain), 큰 한자 워터마크(ep["watermark"]), 붉은 낙관(ep["seal"])."""
    y = np.linspace(0, 1, H)[:, None]
    c1, c2 = np.array(theme["bg1"]), np.array(theme["bg2"])
    grad = (c1 * (1 - y) + c2 * y)[:, None, :].repeat(W, axis=1)
    yy, xx = np.mgrid[0:H, 0:W]
    glow = np.exp(-(((xx - W * 0.8) ** 2) + ((yy - H * 0.2) ** 2)) / (2 * 420 ** 2))
    grad = grad + glow[..., None] * np.array(theme["accent"]) * 0.18
    if theme.get("grain"):
        rng = np.random.default_rng(7)
        fiber = rng.normal(0, 1, (H // 4, W // 4))
        fiber = np.kron(fiber, np.ones((4, 4)))[:H, :W]  # 거친 한지 결
        grad = grad + (fiber * 3.5 + rng.normal(0, 2.5, (H, W)))[..., None]
    img = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGB")
    ep = ep or {}
    d = ImageDraw.Draw(img)
    if ep.get("watermark"):
        fw = ImageFont.truetype(str(FONT_DIR / "NotoSerifKR-Black.otf"), 560)
        wm = ep["watermark"]
        col = blend(theme["bg2"], theme["text"], 0.06)
        # 세로쓰기
        y = 380
        for ch in wm:
            d.text(((W - d.textlength(ch, font=fw)) / 2, y), ch, font=fw, fill=col)
            y += 600
    if ep.get("seal"):
        fs = ImageFont.truetype(str(FONT_DIR / "NotoSerifKR-Black.otf"), 46)
        x0, y0, sz = W - 90 - 108, 100, 108
        d.rounded_rectangle((x0, y0, x0 + sz, y0 + sz), 10, fill=(178, 38, 30))
        d.rounded_rectangle((x0 + 7, y0 + 7, x0 + sz - 7, y0 + sz - 7), 6, outline=(240, 215, 190), width=2)
        seal = ep["seal"]
        for i, ch in enumerate(seal[:2]):
            d.text((x0 + (sz - d.textlength(ch, font=fs)) / 2, y0 + 2 + i * 48), ch, font=fs, fill=(250, 232, 210))
    return img


def draw_text_block(draw, lines, fnt, y, color, fill_alpha=1.0, center=True, x=90, line_gap=1.28):
    size = fnt.size
    for ln in lines:
        w = draw.textlength(ln, font=fnt)
        tx = (W - w) / 2 if center else x
        col = tuple(int(c * fill_alpha) for c in color)
        draw.text((tx, y), ln, font=fnt, fill=col, stroke_width=0)
        y += int(size * line_gap)
    return y


_emoji_cache = {}


def emoji_img(ch, size):
    """컬러 이모지를 RGBA 이미지로 (Noto Color Emoji는 109px 고정이라 렌더 후 리사이즈)."""
    key = (ch, size)
    if key not in _emoji_cache:
        f = ImageFont.truetype(str(FONT_DIR / "NotoColorEmoji.ttf"), 109)
        im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10, 10), ch, font=f, embedded_color=True)
        im = im.crop(im.getbbox())
        _emoji_cache[key] = im.resize((size, int(size * im.height / im.width)), Image.LANCZOS)
    return _emoji_cache[key]


def ease_back(t):
    """살짝 튀어 오르는 등장 효과."""
    t = max(0.0, min(1.0, t))
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def fmt_short(n):
    return f"{n / 1e8:.1f}억" if n >= 1e8 else f"{n / 1e4:,.0f}만"


def blend(c1, c2, a):
    return tuple(int(x * (1 - a) + y * a) for x, y in zip(c1, c2))


def draw_icons(img, icons, t, y=330, size=150):
    """이모지 아이콘이 통통 튀며 등장."""
    n = len(icons)
    gap = 40
    total = n * size + (n - 1) * gap
    x = (W - total) // 2
    for i, ch in enumerate(icons):
        s = ease_back((t - 0.15 - i * 0.18) / 0.45)
        if s > 0.02:
            bob = math.sin((t + i) * 2.2) * 8  # 둥둥 떠 있는 느낌
            e = emoji_img(ch, max(4, int(size * s)))
            img.paste(e, (x + (size - e.width) // 2, int(y + (size - e.height) / 2 + bob)), e)
        x += size + gap


def draw_coin(d, cx, cy, gold, dark):
    w, h, th = 130, 40, 14
    d.ellipse((cx - w / 2, cy, cx + w / 2, cy + h), fill=dark)
    d.rectangle((cx - w / 2, cy + h / 2 - th, cx + w / 2, cy + h / 2), fill=dark)
    d.ellipse((cx - w / 2, cy - th, cx + w / 2, cy - th + h), fill=gold)
    d.ellipse((cx - w / 2 + 18, cy - th + 7, cx + w / 2 - 18, cy - th + h - 7), outline=dark, width=3)


def draw_coins(d, t, dur, theme, base_y=1450, piles=5, per_pile=7, start_y=1040):
    """동전이 하나씩 떨어져 쌓이는 애니메이션. 바닥 base_y."""
    gold = theme["accent"]
    dark = blend(gold, (60, 40, 0), 0.45)
    spacing = 175
    x0 = W // 2 - spacing * (piles - 1) / 2
    total = piles * per_pile
    window = max(0.5, dur - 1.2)
    for k in range(total):
        pile, level = k % piles, k // piles
        start = 0.3 + window * k / total
        dt = t - start
        if dt < 0:
            break
        target = base_y - 40 - level * 16
        y = min(target, start_y + 0.5 * 4000 * dt ** 2)  # 본문 아래(start_y)에서 중력 낙하
        draw_coin(d, x0 + pile * spacing + (level % 2) * 4, y, gold, dark)


def draw_chart(d, chart, t, dur, theme, top=640, bottom=1240, left=130, right=950):
    """선 그래프(line) 또는 막대 그래프(bars). 시간에 따라 그려진다."""
    acc, txt, sub = theme["accent"], theme["text"], theme["sub"]
    colors = {"accent": acc, "text": txt, "sub": sub}
    series = chart.get("series", [])
    vmax = max(max(s["values"]) for s in series) * 1.12 if series else 1
    p = ease_out((t - 0.4) / max(0.8, dur * 0.6))
    grid = blend(theme["bg1"], sub, 0.25)
    for i in range(5 if chart["kind"] != "timeline" else 0):
        gy = bottom - (bottom - top) * i / 4
        d.line((left, gy, right, gy), fill=grid, width=2)
    fl = font("Bold", 38)

    if chart["kind"] == "line":
        xs = chart["x"]
        n = len(xs)
        px = lambda i: left + (right - left) * i / (n - 1)
        py = lambda v: bottom - (bottom - top) * v / vmax
        # x축 라벨 (몇 개만)
        step = chart.get("x_label_every", 1)
        for i in range(0, n, step):
            s = str(xs[i])
            d.text((px(i) - d.textlength(s, font=fl) / 2, bottom + 18), s, font=fl, fill=sub)
        # 범례
        lx = left
        for s in series:
            c = colors.get(s.get("color", "accent"), acc)
            d.rounded_rectangle((lx, top - 90, lx + 40, top - 76), 6, fill=c)
            d.text((lx + 52, top - 112), s["name"], font=fl, fill=c)
            lx += 70 + d.textlength(s["name"], font=fl) + 40
        head = p * (n - 1)
        for s in series:
            c = colors.get(s.get("color", "accent"), acc)
            vals = s["values"]
            pts = [(px(i), py(vals[i])) for i in range(int(head) + 1)]
            if int(head) < n - 1:  # 마지막 구간은 보간
                f = head - int(head)
                i = int(head)
                pts.append((px(i + f), py(vals[i] + (vals[i + 1] - vals[i]) * f)))
            if len(pts) >= 2:
                d.line(pts, fill=c, width=10, joint="curve")
            hx, hy = pts[-1]
            d.ellipse((hx - 14, hy - 14, hx + 14, hy + 14), fill=c)
            i, f = int(head), head - int(head)
            val = vals[i] if i >= n - 1 else vals[i] + (vals[i + 1] - vals[i]) * f
            lab = fmt_short(val) if val > 0 else "0"
            fv = font("Black", 46)
            lw = d.textlength(lab, font=fv)
            ly = hy + 18 if s.get("label_below") else hy - 64
            d.text((min(hx + 22, right + 100 - lw), ly), lab, font=fv, fill=c)

    elif chart["kind"] == "timeline":
        # 날짜 타임라인: 사건(events)이 차례로 찍히고, 마지막에 마커(marker)가 떨어진다
        ly = (top + bottom) // 2
        lp = ease_out((t - 0.3) / 0.8)
        d.line((left - 30, ly, left - 30 + (right - left + 60) * lp, ly), fill=sub, width=6)
        hl = chart.get("highlight")  # 강조 구간 [시작pos, 끝pos, 문구]
        if hl:
            ah = ease_out((t - chart.get("highlight_at", 3.0)) / 0.5)
            if ah > 0:
                x1, x2 = left + (right - left) * hl[0], left + (right - left) * hl[1]
                d.rectangle((x1, ly - 16, x2, ly + 16), fill=blend(theme["bg1"], acc, 0.55 * ah))
        fl_ = font("Black", 50)
        fs_ = font("Medium", 36)
        for i, ev in enumerate(chart["events"]):
            ae = ease_back((t - 0.6 - i * 0.55) / 0.45)
            if ae <= 0.02:
                continue
            x = left + (right - left) * ev["pos"]
            c = colors.get(ev.get("color", "text"), txt)
            r = 16 * ae
            d.ellipse((x - r, ly - r, x + r, ly + r), fill=c)
            up = ev.get("side", "up") == "up"
            al = min(1, ae)
            cc = blend(theme["bg1"], c, al)
            sc = blend(theme["bg1"], sub, al)
            lw = d.textlength(ev["label"], font=fl_)
            sw = d.textlength(ev.get("sub", ""), font=fs_)
            if up:
                d.line((x, ly - 24, x, ly - 70), fill=cc, width=3)
                d.text((x - lw / 2, ly - 150), ev["label"], font=fl_, fill=cc)
                d.text((x - sw / 2, ly - 205), ev.get("sub", ""), font=fs_, fill=sc)
            else:
                d.line((x, ly + 24, x, ly + 70), fill=cc, width=3)
                d.text((x - lw / 2, ly + 80), ev["label"], font=fl_, fill=cc)
                d.text((x - sw / 2, ly + 145), ev.get("sub", ""), font=fs_, fill=sc)
        mk = chart.get("marker")
        if mk:
            t0 = chart.get("marker_at", 2.6)
            if t >= t0:
                x = left + (right - left) * mk["pos"]
                drop = min(1.0, (t - t0) / 0.35)
                py_ = ly - 26 - (1 - drop) ** 2 * 300
                pin = [(x, py_ + 26), (x - 26, py_ - 14), (x + 26, py_ - 14)]
                d.ellipse((x - 30, py_ - 60, x + 30, py_), fill=acc)
                d.polygon(pin, fill=acc)
                d.ellipse((x - 11, py_ - 41, x + 11, py_ - 19), fill=theme["bg1"])
                fm = font("Black", 52)
                mw = d.textlength(mk["label"], font=fm)
                d.text((x - mw / 2, py_ - 140), mk["label"], font=fm, fill=acc)

    elif chart["kind"] == "bars":
        n = len(series)
        bw = (right - left) / (n * 1.6)
        for i, s in enumerate(series):
            c = colors.get(s.get("color", "accent"), acc)
            v = s["values"][0]
            pi = ease_out((t - 0.4 - i * 0.35) / 1.4)
            x = left + (right - left) * (i + 0.5) / n - bw / 2
            y = bottom - (bottom - top) * v / vmax * pi
            if pi > 0:
                d.rounded_rectangle((x, y, x + bw, bottom), 16, fill=c)
                lab = fmt_short(v * pi)
                fv = font("Black", 56)
                d.text((x + bw / 2 - d.textlength(lab, font=fv) / 2, y - 76), lab, font=fv, fill=c)
            fn = font("Bold", 42)
            d.text((x + bw / 2 - d.textlength(s["name"], font=fn) / 2, bottom + 18), s["name"], font=fn, fill=sub)


def fmt_won(n):
    """금액을 '1억 2,484만 원' 형태로. 만 원 단위 미만은 버림."""
    n = int(n)
    if n < 10_000:
        return f"{n:,}원"
    eok, man = divmod(n // 10_000, 10_000)
    parts = []
    if eok:
        parts.append(f"{eok:,}억")
    if man:
        parts.append(f"{man:,}만")
    return " ".join(parts) + " 원"


# ---------- 장면 렌더링 ----------
def render_scene(base, scene, t, dur, theme, idx, total, ep):
    """t: 장면 시작 후 경과 초. 장면 하나의 한 프레임을 그린다."""
    img = base.copy()
    d = ImageDraw.Draw(img)
    acc, txt, sub = theme["accent"], theme["text"], theme["sub"]
    kind = scene.get("type", "point")

    # 상단 채널 라벨 + 진행 바
    d.text((90, 150), ep.get("channel_label", ""), font=font("Bold", 40), fill=sub)
    bar_y = 225
    d.rounded_rectangle((90, bar_y, W - 90, bar_y + 10), 5, fill=(255, 255, 255, 40) if False else tuple(int(c * 0.35) for c in sub))
    prog = (idx + min(t / dur, 1)) / total
    d.rounded_rectangle((90, bar_y, 90 + int((W - 180) * prog), bar_y + 10), 5, fill=acc)

    # 등장 애니메이션 진행도. instant 장면은 0초부터 완전히 보임(쇼츠 첫 프레임용)
    a = 1.0 if scene.get("instant") else ease_out(t / 0.5)
    slide = int((1 - a) * 80)

    if kind == "hook":
        f = font("Black", 112)
        lines = wrap(d, scene["title"], f, W - 160)
        block_h = len(lines) * int(f.size * 1.25)
        y = (H - block_h) // 2 - 120 + slide
        # 강조 단어는 accent 색
        for ln in lines:
            w = d.textlength(ln, font=f)
            col = acc if scene.get("highlight") and scene["highlight"] in ln else txt
            col = tuple(int(c * a) for c in col)
            d.text(((W - w) / 2, y), ln, font=f, fill=col)
            y += int(f.size * 1.25)
        if scene.get("body"):
            a2 = 1.0 if scene.get("instant") else ease_out((t - 0.6) / 0.5)
            fb = font("Medium", 54)
            draw_text_block(d, wrap(d, scene["body"], fb, W - 200), fb, y + 50, sub, a2)

    elif kind == "point":
        # 번호 배지
        num = scene.get("num")
        y0 = 560 + slide
        if num is not None:
            r = 85
            cx = W // 2
            d.ellipse((cx - r, y0 - r, cx + r, y0 + r), fill=tuple(int(c * a) for c in acc))
            fn = font("Black", 100)
            s = str(num)
            d.text((cx - d.textlength(s, font=fn) / 2, y0 - 72), s, font=fn, fill=theme["bg1"])
        ft = font("Black", 96)
        y = draw_text_block(d, wrap(d, scene["title"], ft, W - 160), ft, y0 + 150, txt, a)
        # 본문은 0.5초 뒤 한 줄씩 등장
        fb = font("Medium", 56)
        blines = wrap(d, scene.get("body", ""), fb, W - 200)
        y += 50
        for i, ln in enumerate(blines):
            al = ease_out((t - 0.5 - i * 0.25) / 0.4)
            if al <= 0:
                break
            w = d.textlength(ln, font=fb)
            d.text(((W - w) / 2, y + int((1 - al) * 30)), ln, font=fb, fill=tuple(int(c * al) for c in sub))
            y += int(fb.size * 1.4)
        # 핵심 숫자/키워드 박스
        if scene.get("stat"):
            al = ease_out((t - 1.2) / 0.5)
            if al > 0:
                fs = font("Black", 72)
                s = scene["stat"]
                sw = d.textlength(s, font=fs)
                bx, by = (W - sw) / 2 - 40, y + 60
                d.rounded_rectangle((bx, by, bx + sw + 80, by + 120), 24, outline=tuple(int(c * al) for c in acc), width=6)
                d.text((bx + 40, by + 14), s, font=fs, fill=tuple(int(c * al) for c in acc))

    elif kind == "outro":
        ft = font("Black", 100)
        y = draw_text_block(d, wrap(d, scene["title"], ft, W - 160), ft, 700 + slide, txt, a)
        fb = font("Bold", 60)
        a2 = ease_out((t - 0.5) / 0.5)
        y = draw_text_block(d, wrap(d, scene.get("body", ""), fb, W - 200), fb, y + 60, acc, a2)

    elif kind == "count":
        # 큰 숫자가 0에서 목표값까지 올라가는 장면
        ft = font("Black", scene.get("title_size", 84))
        y = draw_text_block(d, wrap(d, scene["title"], ft, W - 160), ft, scene.get("top", 520) + slide, txt, a)
        p = ease_out((t - 0.3) / 1.6)
        val = scene["value"] * p
        fmt = scene.get("format", "won")
        if fmt == "won":
            s = fmt_won(val)
        elif fmt == "months":  # 개월 수 → 'N년 M개월'
            mo = int(val)
            s = f"{mo // 12}년 {mo % 12}개월" if mo % 12 else f"{mo // 12}년"
        else:
            s = f"{int(val):,}{scene.get('suffix', '')}"
        fnum = font("Black", scene.get("num_size", 128))
        while d.textlength(s, font=fnum) > W - 140 and fnum.size > 60:
            fnum = font("Black", fnum.size - 8)
        d.text(((W - d.textlength(s, font=fnum)) / 2, y + 70), s, font=fnum, fill=acc)
        y += 70 + int(fnum.size * 1.4)
        a2 = ease_out((t - 1.9) / 0.5)
        if a2 > 0:
            fb = font("Medium", 54)
            draw_text_block(d, wrap(d, scene.get("body", ""), fb, W - 200), fb, y + 30, sub, a2)

    elif kind == "compare":
        # 좌우 비교 카드. winner 쪽은 강조색 테두리
        ft = font("Black", 84)
        y = draw_text_block(d, wrap(d, scene["title"], ft, W - 160), ft, 440 + slide, txt, a)
        y += 60
        gap, cw = 40, (W - 180 - 40) // 2
        ch = 520
        for side, x0, delay in (("left", 90, 0.4), ("right", 90 + cw + gap, 0.8)):
            c = scene[side]
            al = ease_out((t - delay) / 0.5)
            if al <= 0:
                continue
            win = scene.get("winner") == side
            yy = y + int((1 - al) * 40)
            border = acc if win else sub
            d.rounded_rectangle((x0, yy, x0 + cw, yy + ch), 28,
                                fill=tuple(int(v * 0.55) for v in theme["bg1"]),
                                outline=tuple(int(v * al) for v in border), width=6 if win else 3)
            fl = font("Bold", 46)
            ly = draw_text_block(d, wrap(d, c["label"], fl, cw - 50), fl, yy + 40, sub, al, center=False, x=x0 + 28)
            fv_ = font("Black", 64)
            vy = draw_text_block(d, wrap(d, c["value"], fv_, cw - 50), fv_, ly + 30, acc if win else txt, al,
                                 center=False, x=x0 + 28, line_gap=1.2)
            if c.get("note"):
                fn = font("Medium", 38)
                draw_text_block(d, wrap(d, c["note"], fn, cw - 50), fn, vy + 20, sub, al, center=False, x=x0 + 28)
        a3 = ease_out((t - 1.6) / 0.5)
        if a3 > 0 and scene.get("body"):
            fb = font("Bold", 56)
            draw_text_block(d, wrap(d, scene["body"], fb, W - 180), fb, y + ch + 60, acc, a3)

    elif kind == "chart":
        ft = font("Black", 84)
        draw_text_block(d, wrap(d, scene["title"], ft, W - 160), ft, 380 + slide, txt, a)
        draw_chart(d, scene["chart"], t, dur, theme)
        a2 = ease_out((t - dur * 0.65) / 0.5)
        if a2 > 0 and scene.get("body"):
            fb = font("Bold", 56)
            draw_text_block(d, wrap(d, scene["body"], fb, W - 180), fb, 1340, acc, a2)

    # 장면 공통 애니메이션 효과
    if scene.get("icons"):
        draw_icons(img, scene["icons"], t, y=scene.get("icons_y", 300))
    if scene.get("anim") == "coins":
        draw_coins(d, t, dur, theme, start_y=scene.get("coins_from", 1040))

    # 하단 안전영역(쇼츠 UI 가림) 위에 출처/주의 문구
    if ep.get("disclaimer"):
        fd = font("Medium", 32)
        draw_text_block(d, wrap(d, ep["disclaimer"], fd, W - 260), fd, H - 420, sub, 0.7)
    return img


# ---------- 배경음 (직접 합성 → 저작권 없음) ----------
def synth_bgm(path, seconds, sr=44100):
    """부드러운 코드 패드 + 가벼운 킥. C - Am - F - G 진행, 4초마다 코드 변경."""
    n = int(seconds * sr)
    t = np.arange(n) / sr
    chords = [[261.63, 329.63, 392.00], [220.00, 261.63, 329.63], [174.61, 220.00, 261.63], [196.00, 246.94, 293.66]]
    out = np.zeros(n)
    seg = 4.0
    for i in range(int(math.ceil(seconds / seg))):
        s, e = int(i * seg * sr), min(int((i + 1) * seg * sr), n)
        tt = t[s:e] - i * seg
        env = np.minimum(1, tt / 0.6) * np.minimum(1, (seg - tt) / 0.6)
        for f in chords[i % 4]:
            out[s:e] += env * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 2 * tt)) * 0.06
            out[s:e] += env * np.sin(2 * np.pi * f / 2 * tt) * 0.05
    beat = 60 / 96  # 96 BPM 킥
    for k in range(int(seconds / beat)):
        s = int(k * beat * sr)
        L = min(int(0.25 * sr), n - s)
        kt = np.arange(L) / sr
        out[s:s + L] += np.sin(2 * np.pi * (50 + 80 * np.exp(-kt * 30)) * kt) * np.exp(-kt * 14) * 0.22
    fade = int(1.5 * sr)
    out[-fade:] *= np.linspace(1, 0, fade)
    out[:int(0.5 * sr)] *= np.linspace(0, 1, int(0.5 * sr))
    out = out / (np.abs(out).max() + 1e-9) * 0.5
    pcm = (out * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ---------- 썸네일 ----------
def make_thumbnail(ep, theme, path):
    """1280x720 썸네일 (쇼츠도 채널/검색 노출용으로 업로드 가능)."""
    TW, TH = 1280, 720
    img = Image.new("RGB", (TW, TH), theme["bg1"])
    arr = np.array(img).astype(float)
    x = np.linspace(0, 1, TW)[None, :, None]
    arr = np.array(theme["bg1"]) * (1 - x) + np.array(theme["bg2"]) * x
    arr = np.broadcast_to(arr, (TH, TW, 3))
    img = Image.fromarray(arr.astype(np.uint8))
    d = ImageDraw.Draw(img)
    th = ep["thumbnail"]
    # 큰 숫자/키워드
    fbig = font("Black", 300)
    big = th.get("big", "")
    d.text((70, 120), big, font=fbig, fill=theme["accent"])
    bw = d.textlength(big, font=fbig)
    # 오른쪽 남은 폭에 맞도록 글자 크기 자동 축소
    avail = TW - (110 + bw) - 50
    size = 130
    while size > 50 and max(d.textlength(ln, font=font("Black", size)) for ln in th["lines"]) > avail:
        size -= 6
    ft = font("Black", size)
    y = 150 + (130 - size)
    for ln in th["lines"]:
        d.text((110 + bw, y), ln, font=ft, fill=theme["text"], stroke_width=4, stroke_fill=theme["bg1"])
        y += int(size * 1.27)
    fl = font("Bold", 44)
    lab = th.get("label", "")
    if lab:
        lw = d.textlength(lab, font=fl)
        d.rounded_rectangle((70, TH - 140, 70 + lw + 50, TH - 60), 16, fill=theme["accent"])
        d.text((95, TH - 132), lab, font=fl, fill=theme["bg1"])
    img.save(path)


# ---------- 메인 ----------
def build(ep_path):
    ep = json.loads(Path(ep_path).read_text(encoding="utf-8"))
    theme = THEMES[ep.get("theme", "money")]
    global FAMILY
    FAMILY = theme.get("family", "Sans")
    out_dir = ROOT / "output" / ep["id"]
    out_dir.mkdir(parents=True, exist_ok=True)

    scenes = ep["scenes"]
    total_sec = sum(s["duration"] for s in scenes)
    base = make_background(theme, ep)

    bgm = out_dir / "bgm.wav"
    synth_bgm(bgm, total_sec)

    video = out_dir / "video.mp4"
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(bgm),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
        str(video),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i, sc in enumerate(scenes):
        n = int(round(sc["duration"] * FPS))
        for f in range(n):
            frame = render_scene(base, sc, f / FPS, sc["duration"], theme, i, len(scenes), ep)
            proc.stdin.write(frame.tobytes())
        print(f"  장면 {i + 1}/{len(scenes)} 완료")
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg 실패")
    bgm.unlink()

    make_thumbnail(ep, theme, out_dir / "thumbnail.png")
    (out_dir / "metadata.json").write_text(json.dumps(ep["upload"], ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"완료: {out_dir}  ({total_sec:.0f}초)")
    return out_dir


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("사용법: python3 make_video.py episodes/<파일>.json")
    for p in sys.argv[1:]:
        build(p)
