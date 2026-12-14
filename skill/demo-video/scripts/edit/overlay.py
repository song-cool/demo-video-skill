#!/usr/bin/env python3
"""서비스 UI 톤에 맞춘 오버레이(칩·자막·강조 박스) PNG 를 만들고, 영상 위에 합성한다. 화면 색 추출도 한다.

사용 (SE=~/.claude/skills/demo-video/scripts/edit; Pillow 필요 → uv 로 실행):
  OV="uv run --no-project --with pillow python3 $SE/overlay.py"
  $OV sample <frame.png> x,y [x,y …] [--radius 2]        # 픽셀 색(hex) 출력 → 서비스 UI 색 고르기 (별칭: sample_colors)
  $OV chip    "9/21 주 35.9%"   --style style.json [--out chip.png] [--set size=28 …]
  $OV caption "긴 설명 문장 …"   --style style.json [--max-width 900] [--align left|center]
  $OV box     W H               --style style.json         # 속이 빈 강조 테두리 (W×H 는 출력 픽셀)
  $OV compose <video> overlays.json [--out 결과.mp4]
  # 가림 상자("mask" 항목)가 있으면 numpy 도 필요: uv run --no-project --with pillow --with numpy python3 $SE/overlay.py compose …

스타일 토큰 (style.json: 녹화 화면에서 뽑은 값으로 채운다):
  {
    "font": "Pretendard",                 # 패밀리 이름 또는 폰트 파일 경로
    "font_weight_file": null,             # 특정 굵기 파일 경로 (있으면 font 보다 우선)
    "weight": "SemiBold",                 # Pretendard-<weight>.ttf 를 찾는다
    "size": 26,                           # 글자 크기 (출력 픽셀)
    "text_color": "#F4F4F5", "bg_color": "#27272A",   # 배경은 기본 불투명 (#RRGGBBAA 로 알파 지정 가능)
    "border_color": "#3F3F46", "border_width": 1,
    "radius": 10, "pad_x": 14, "pad_y": 8,
    "dot_color": "#22C55E", "dot_size": null,         # 칩 앞 상태 점 (null 이면 글자 크기의 0.42배, dot_color 가 없으면 점 없음)
    "descender_pad": null,                # 글자 꼬리(g·y·ㅎ) 아래 여백 추가분. null 이면 글자 크기의 0.08배
    "line_gap": 1.35,                     # 자막 줄 간격 (글자 높이 배수)
    "scale": 1                            # 4K 위에 얹을 때 2 등. 모든 치수에 곱한다
  }
  색 고르기: 녹화 화면 스틸을 `sample` 로 찍어 배경·카드·테두리·강조·성공색을 뽑는다. 폰트는 aside repl 에서
  getComputedStyle(el).fontFamily / fontWeight 로 서비스가 쓰는 것을 확인한다.

규칙 (지적받은 것을 코드로 막음):
  - 2배로 그린 뒤 정확히 1/2 로 줄인다 (안티앨리어싱). 최종 크기는 정수 픽셀.
  - 배경은 기본 불투명. 반투명이면 뒤 화면이 비쳐 글씨가 일렁여 보인다.
  - 상자 높이 = 위 여백 + 글꼴 ascent + descent + 아래 여백 + descender_pad → 글자 꼬리가 잘리지 않는다.
  - compose 위치는 정수 픽셀만 쓴다 (소수면 반올림하고 경고). 등장 후에는 변형 없이 고정 (알파 페이드만).

overlays.json (경로는 이 파일 위치 기준):
  [ {"png": "chip.png", "x": 1240, "y": 96, "t0": 2.0, "t1": 5.5, "fade": 0.2}, … ]
  → 순서대로 쌓는다. 박스 사이 6px, 칩 사이 10px 이상 띄우는 것은 사람이 확인 (compose 가 겹침을 경고한다).
  가림 상자 (선택, 같은 목록에 섞어 쓴다. 좌표는 영상 픽셀, 시각은 초, t0 <= t < t1 인 프레임에 칠한다):
  {"mask": [x, y, w, h], "t0": 1.0, "t1": 4.0, "color": "auto", "refs": [[x, y], …], "ref_r": 1}
  - color "auto"(기본): 프레임마다 기준점(refs) 색의 채널별 중앙값으로 칠한다. 대화 창이 떠 화면이 어두워지거나 줄이 선택돼
    회색이 되는 순간에도 상자가 주변 배경색을 따라간다. 커서가 기준점 하나를 지나가도 나머지가 이긴다.
    refs 를 안 주면 상자 바깥 MASK_REF_GAP px 의 모서리·변 가운데 8곳을 쓴다 (화면 밖은 뺀다). 기준점은 상자 옆 빈 배경에 둔다.
    ref_r: 기준점마다 (2r+1)² 픽셀 평균. 기준 색은 그 프레임의 모든 상자를 칠하기 전에 읽는다 (상자끼리 기준점을 덮지 않게).
  - color "#RRGGBB": 고정색 상자.
  - 가림 상자는 페이드 없이 바로 칠하고, PNG 오버레이보다 아래에 깔린다. 영상은 RGB 로 프레임마다 칠한다
    (drawbox 의 RGB→YUV 변환 오차·시각 어긋남이 없다). mask 항목이 없으면 예전과 똑같이 합성한다.
출력: compose 는 <영상 이름>_ov_v1.mp4 … (덮어쓰지 않음), libx264 slow crf 12, yuv420p, bt709, +faststart, 오디오는 복사.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

# ── 설정값 ──────────────────────────────────────────────
SS = 2                         # 슈퍼샘플 배율
STYLE_DEFAULT = {
    "font": "Pretendard", "font_weight_file": None, "weight": "SemiBold", "size": 26,
    "text_color": "#F4F4F5", "bg_color": "#27272A", "border_color": None, "border_width": 0,
    "radius": 10, "pad_x": 14, "pad_y": 8, "dot_color": None, "dot_size": None,
    "descender_pad": None, "line_gap": 1.35, "scale": 1,
}
SD_INDEX = {"Regular": 0, "Medium": 2, "SemiBold": 4, "Bold": 6, "Light": 8, "Thin": 10}
CHIP_GAP_MIN, BOX_GAP_MIN = 10, 6
CRF, PRESET = 12, "slow"
MASK_REF_GAP = 4               # 기본 기준점: 상자 바깥으로 이만큼(px) 떨어진 곳
MASK_REF_R = 1                 # 기준점 평균 반경(px)


# ── 순수 함수 ───────────────────────────────────────────
def rgba(h):
    if h is None:
        return None
    h = h.lstrip("#")
    if len(h) == 6:
        h += "ff"
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))


def scaled(style):
    """scale 을 곱한 치수 (출력 픽셀 기준)."""
    k = style["scale"]
    s = dict(style)
    for key in ("size", "radius", "pad_x", "pad_y", "border_width"):
        s[key] = (style[key] or 0) * k
    s["dot_size"] = (style["dot_size"] if style["dot_size"] is not None else style["size"] * 0.42) * k
    s["descender_pad"] = (style["descender_pad"] if style["descender_pad"] is not None
                          else max(2, style["size"] * 0.08)) * k
    return s


def rects_overlap(a, b, gap=0):
    ax, ay, aw, ah = a; bx, by, bw, bh = b
    return not (ax + aw + gap <= bx or bx + bw + gap <= ax or ay + ah + gap <= by or by + bh + gap <= ay)


def versioned(path):
    stem, ext = os.path.splitext(path)
    stem = re.sub(r"_v\d+$", "", stem)
    v = 1
    while os.path.exists(f"{stem}_v{v}{ext}"):
        v += 1
    return f"{stem}_v{v}{ext}"


def wrap(text, font, max_w):
    """단어 단위 줄바꿈, 한 단어가 너무 길면 글자 단위. 폭은 font.getlength 기준."""
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            cand = (cur + " " + word) if cur else word
            if font.getlength(cand) <= max_w:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in word:
                if font.getlength(cur + ch) > max_w and cur:
                    lines.append(cur); cur = ch
                else:
                    cur += ch
        lines.append(cur)
    return lines


# ── 폰트 ────────────────────────────────────────────────
def load_font(style, px):
    f = style.get("font_weight_file")
    if f and os.path.exists(os.path.expanduser(f)):
        return ImageFont.truetype(os.path.expanduser(f), px)
    fam = style.get("font") or "Pretendard"
    if os.path.exists(os.path.expanduser(fam)):
        return ImageFont.truetype(os.path.expanduser(fam), px)
    w = style.get("weight") or "SemiBold"
    if fam.lower().startswith("pretendard"):
        for d in (os.path.expanduser("~/Library/Fonts"), "/Library/Fonts"):
            p = os.path.join(d, f"Pretendard-{w}.ttf")
            if os.path.exists(p):
                return ImageFont.truetype(p, px)
        print(f"경고: Pretendard-{w}.ttf 없음 → Apple SD Gothic Neo 로 대체", file=sys.stderr)
    sd = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
    return ImageFont.truetype(sd, px, index=SD_INDEX.get(w, 4))


def load_style(path, sets):
    st = dict(STYLE_DEFAULT)
    if path:
        st.update(json.load(open(path, encoding="utf-8")))
    for kv in sets or []:
        k, v = kv.split("=", 1)
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            pass
        st[k] = v
    return st


# ── 렌더 ────────────────────────────────────────────────
def draw_panel(d, W, H, s):
    bw = s["border_width"] * SS
    d.rounded_rectangle([0, 0, W * SS - 1, H * SS - 1], radius=s["radius"] * SS,
                        fill=rgba(s["bg_color"]), outline=rgba(s["border_color"]) if bw else None,
                        width=int(round(bw)) if bw else 0)


def render_lines(lines, s, font, align="left", with_dot=False):
    asc, desc = font.getmetrics()                       # 슈퍼샘플 크기 기준
    line_h = (asc + desc) / SS
    step = line_h * (s["line_gap"] if len(lines) > 1 else 1)
    widths = [font.getlength(ln) / SS for ln in lines]
    dot = s["dot_size"] if with_dot and s.get("dot_color") else 0
    dot_gap = dot * 0.55 if dot else 0
    W = int(math.ceil(s["pad_x"] * 2 + dot + dot_gap + max(widths)))
    H = int(math.ceil(s["pad_y"] * 2 + step * (len(lines) - 1) + line_h + s["descender_pad"]))
    img = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    draw_panel(d, W, H, s)
    x0 = s["pad_x"] + dot + dot_gap
    inner = W - s["pad_x"] - x0
    for i, (ln, w) in enumerate(zip(lines, widths)):
        base_y = s["pad_y"] + i * step + asc / SS
        x = x0 + ((inner - w) / 2 if align == "center" else 0)
        d.text((x * SS, base_y * SS), ln, font=font, fill=rgba(s["text_color"]), anchor="ls")
    if dot:
        cy = (s["pad_y"] + (asc / SS) * 0.62) * SS    # 첫 줄 글자 몸통 가운데쯤
        cx = (s["pad_x"] + dot / 2) * SS
        r = dot * SS / 2
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rgba(s["dot_color"]))
    return img.resize((W, H), Image.LANCZOS)


def render_box(w, h, s):
    W, H = int(round(w * s["scale"])), int(round(h * s["scale"]))
    img = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bw = max(1, int(round((s["border_width"] or 2) * SS)))
    d.rounded_rectangle([bw / 2, bw / 2, W * SS - 1 - bw / 2, H * SS - 1 - bw / 2], radius=s["radius"] * SS,
                        outline=rgba(s["border_color"] or s["text_color"]), width=bw,
                        fill=rgba(s.get("box_fill")) if s.get("box_fill") else None)
    return img.resize((W, H), Image.LANCZOS)


def save_png(img, out, default_name):
    path = versioned(out or os.path.join("overlays", default_name))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    img.save(path)
    print(json.dumps({"png": os.path.abspath(path), "w": img.width, "h": img.height}, ensure_ascii=False))


# ── 합성 (ffmpeg) ───────────────────────────────────────
def probe(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,avg_frame_rate", "-show_entries", "format=duration", "-of",
                        "default=nw=1", video], capture_output=True, text=True, check=True)
    d = dict(ln.split("=", 1) for ln in r.stdout.strip().splitlines() if "=" in ln)
    num, den = d["avg_frame_rate"].split("/")
    return int(d["width"]), int(d["height"]), float(num) / float(den), float(d["duration"])


def int_pos(v, name):
    if float(v) != int(round(float(v))):
        print(f"경고: {name}={v} 소수 → {int(round(float(v)))} 로 반올림 (흔들림 방지: 정수 픽셀)", file=sys.stderr)
    return int(round(float(v)))


def build_compose(items, fps, n_base_inputs=1):
    parts, last = [], "0:v"
    for j, it in enumerate(items):
        k = n_base_inputs + j
        f = float(it.get("fade", 0.2))
        t0, t1 = float(it["t0"]), float(it["t1"])
        fx = ["format=rgba"]
        if f > 0:
            fx += [f"fade=t=in:st={t0:.3f}:d={f:.3f}:alpha=1", f"fade=t=out:st={t1 - f:.3f}:d={f:.3f}:alpha=1"]
        parts.append(f"[{k}:v]{','.join(fx)}[o{j}]")
        parts.append(f"[{last}][o{j}]overlay=x={it['x']}:y={it['y']}:eof_action=pass:"
                     f"enable='between(t,{t0:.3f},{t1:.3f})'[b{j}]")
        last = f"b{j}"
    parts.append(f"[{last}]format=yuv420p[out]")
    return ";".join(parts)


def default_refs(rect, W, H, gap=MASK_REF_GAP):
    """상자 바깥 gap px 의 네 모서리·네 변 가운데 (화면 안만)."""
    x, y, w, h = rect
    xs, ys = (x - gap, x + w // 2, x + w - 1 + gap), (y - gap, y + h // 2, y + h - 1 + gap)
    pts = [(px, py) for px in xs for py in ys if not (px == xs[1] and py == ys[1])]
    return [[px, py] for px, py in pts if 0 <= px < W and 0 <= py < H]


def ref_color(img, refs, r):
    """기준점마다 (2r+1)² 평균 → 채널별 중앙값 (numpy uint8 RGB)."""
    import numpy as np
    vals = np.array([img[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].reshape(-1, 3).mean(0) for x, y in refs])
    return np.median(vals, 0).round().astype(np.uint8)


def paint_masks(img, masks, t):
    """프레임(H×W×3 numpy, 쓰기 가능) 하나에 시각 t 에 켜진 상자를 칠한다. 기준 색은 칠하기 전에 모두 읽는다."""
    active = [m for m in masks if m["t0"] <= t < m["t1"]]
    cols = [m["fixed"] if m["fixed"] is not None else ref_color(img, m["refs"], m["ref_r"]) for m in active]
    for m, c in zip(active, cols):
        x, y, w, h = m["rect"]
        img[max(0, y):y + h, max(0, x):x + w] = c
    return len(active)


def load_masks(items, W, H):
    import numpy as np
    masks = []
    for it in items:
        rect = [int_pos(v, "mask") for v in it["mask"]]
        color = it.get("color", "auto")
        fixed = None if color in (None, "auto") else np.array(rgba(color)[:3], dtype=np.uint8)
        refs = it.get("refs") or default_refs(rect, W, H)
        if fixed is None and not refs:
            sys.exit(f"가림 상자 {rect}: 기준점이 없음 (refs 를 준다)")
        x, y, w, h = rect
        if x < 0 or y < 0 or x + w > W or y + h > H:
            print(f"경고: 가림 상자 {rect} 가 화면 밖으로 나감", file=sys.stderr)
        for px, py in refs:
            if x <= px < x + w and y <= py < y + h:
                print(f"경고: 가림 상자 {rect} 의 기준점 ({px},{py}) 가 상자 안에 있음", file=sys.stderr)
        masks.append({"rect": rect, "t0": float(it["t0"]), "t1": float(it["t1"]), "fixed": fixed,
                      "refs": [[int(px), int(py)] for px, py in refs], "ref_r": int(it.get("ref_r", MASK_REF_R))})
    return masks


def cmd_compose(a):
    base = os.path.dirname(os.path.abspath(a.overlays))
    all_items = json.load(open(a.overlays, encoding="utf-8"))
    items = [it for it in all_items if "mask" not in it]
    mask_items = [it for it in all_items if "mask" in it]
    W, H, fps, dur = probe(a.video)
    rects = []
    for it in items:
        it["png"] = it["png"] if os.path.isabs(it["png"]) else os.path.join(base, it["png"])
        if not os.path.exists(it["png"]):
            sys.exit(f"PNG 없음: {it['png']}")
        it["x"], it["y"] = int_pos(it["x"], "x"), int_pos(it["y"], "y")
        with Image.open(it["png"]) as im:
            r = (it["x"], it["y"], im.width, im.height)
        if r[0] < 0 or r[1] < 0 or r[0] + r[2] > W or r[1] + r[3] > H:
            print(f"경고: {os.path.basename(it['png'])} 가 화면 밖으로 나감 {r}", file=sys.stderr)
        for (q, t0, t1, nm) in rects:
            if not (float(it["t1"]) <= t0 or t1 <= float(it["t0"])) and rects_overlap(r, q, CHIP_GAP_MIN):
                print(f"경고: {os.path.basename(it['png'])} 와 {nm} 가 같은 시간에 {CHIP_GAP_MIN}px 이내로 붙거나 겹침",
                      file=sys.stderr)
        rects.append((r, float(it["t0"]), float(it["t1"]), os.path.basename(it["png"])))
    stem = os.path.splitext(os.path.abspath(a.video))[0]
    out = versioned(a.out or f"{stem}_ov.mp4")
    enc_opts = ["-c:v", "libx264", "-preset", PRESET, "-crf", str(CRF), "-pix_fmt", "yuv420p",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart", out]
    pngs = []
    for it in items:
        pngs += ["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{min(dur, float(it['t1']) + 0.5):.3f}", "-i", it["png"]]
    fc = build_compose(items, fps)
    if a.print_filter:
        print(fc.replace(";", ";\n"))
    if not mask_items:
        cmd = ["ffmpeg", "-v", "error", "-n", "-i", a.video, *pngs, "-filter_complex", fc, "-map", "[out]", "-map", "0:a?",
               "-c:a", "copy", *enc_opts]
        subprocess.run(cmd, check=True)
        print(f"합성 {len(items)}개 → {out}")
        return
    # 가림 상자: 디코드(RGB) → 프레임마다 칠함 → 파이프 → PNG 오버레이와 함께 인코딩. 오디오는 원본에서 복사
    import numpy as np
    masks = load_masks(mask_items, W, H)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", a.video, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    k_src = 1 + len(items)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", f"{fps:g}", "-i", "-", *pngs, "-i", a.video, "-filter_complex", fc, "-map", "[out]",
                            "-map", f"{k_src}:a?", "-c:a", "copy", *enc_opts], stdin=subprocess.PIPE)
    size, n, painted = W * H * 3, 0, 0
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        img = np.frombuffer(buf, dtype=np.uint8).reshape(H, W, 3).copy()
        painted += paint_masks(img, masks, n / fps)
        enc.stdin.write(img.tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    if enc.returncode:
        sys.exit("인코딩 실패")
    print(f"합성 {len(items)}개 + 가림 상자 {len(masks)}개 ({painted}번 칠함, {n}프레임) → {out}")


def cmd_sample(a):
    im = Image.open(a.png).convert("RGB")
    for xy in a.points:
        x, y = (int(v) for v in xy.split(","))
        r = a.radius
        px = [im.getpixel((i, j)) for i in range(max(0, x - r), min(im.width, x + r + 1))
              for j in range(max(0, y - r), min(im.height, y + r + 1))]
        c = tuple(int(round(sum(p[k] for p in px) / len(px))) for k in range(3))
        print(f"{x},{y}  #{c[0]:02X}{c[1]:02X}{c[2]:02X}  rgb{c}")


def main():
    ap = argparse.ArgumentParser(description="UI 톤 오버레이 PNG · 합성 · 색 추출")
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = argparse.ArgumentParser(add_help=False)
    st.add_argument("--style"); st.add_argument("--out"); st.add_argument("--set", action="append")
    p = sub.add_parser("chip", parents=[st]); p.add_argument("text")
    p = sub.add_parser("caption", parents=[st]); p.add_argument("text")
    p.add_argument("--max-width", type=int, default=900); p.add_argument("--align", default="left")
    p = sub.add_parser("box", parents=[st]); p.add_argument("w", type=float); p.add_argument("h", type=float)
    p = sub.add_parser("compose"); p.add_argument("video"); p.add_argument("overlays")
    p.add_argument("--out"); p.add_argument("--print-filter", action="store_true")
    for nm in ("sample", "sample_colors"):
        p = sub.add_parser(nm); p.add_argument("png"); p.add_argument("points", nargs="+")
        p.add_argument("--radius", type=int, default=0, help="주변 평균 반경(px)")
    a = ap.parse_args()

    if a.cmd == "compose":
        return cmd_compose(a)
    if a.cmd in ("sample", "sample_colors"):
        return cmd_sample(a)
    s = scaled(load_style(a.style, a.set))
    font = load_font(s, int(round(s["size"] * SS)))
    if a.cmd == "chip":
        img = render_lines([a.text], s, font, with_dot=True)
        save_png(img, a.out, "chip.png")
    elif a.cmd == "caption":
        lines = wrap(a.text, font, a.max_width * s["scale"] * SS - s["pad_x"] * 2 * SS)
        img = render_lines(lines, s, font, align=a.align)
        save_png(img, a.out, "caption.png")
    elif a.cmd == "box":
        save_png(render_box(a.w, a.h, s), a.out, "box.png")


if __name__ == "__main__":
    main()
