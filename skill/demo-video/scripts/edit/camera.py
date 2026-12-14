#!/usr/bin/env python3
"""가상 카메라: 편집된 클립 위에 부드러운 줌·팬을 얹는다. framed 모드는 어두운 배경 위 둥근 브라우저 창을 통째로 줌한다.

사용 (SE=~/.claude/skills/demo-video/scripts/edit; Pillow·numpy 필요 → uv 로 실행):
  CAM="uv run --no-project --with pillow --with numpy python3 $SE/camera.py"
  $CAM render <in.mp4> <keys.json> [--framed] [--bar bar.png] [--chrome-top 42] [--bg "#1F1F1F"] [--glow "#62A4FF"]
              [--bar-t 1.0] [--radius 14] [--margin 135] [--out-size 1920x1080] [--ref-size 1920x1080] [--timeline <in>.json]
              [--out 결과.mp4] [--check]
  $CAM bar <still.png | video.mp4> [--t 1.0] [--chrome-top 42] [--ref-width 1920] [--blank 222:1904] [--out bar.png]

keys.json: 키프레임 목록, 또는 옵션을 함께 담은 객체 (CLI 옵션이 이긴다. 경로는 이 파일 위치 기준)
  [{"t": 0, "cx": 960, "cy": 540, "z": 1}, {"t": 1.2, "cx": 600, "cy": 760, "z": 1.6}, {"t": 3.0, "cx": 600, "cy": 760, "z": 1.6}]
  {"mode": "framed", "bar": "assets/browser_bar_4k.png", "chrome_top": 42, "bg": "#1F1F1F", "glow": "#62A4FF",
   "radius": 14, "margin": 135, "out_size": [1920, 1080], "ref_size": [1920, 1080], "keys": [ … ]}
  - t: 입력 영상 시각(초). cx, cy: 카메라 중심, 녹화 화면(브라우저 창 안쪽) 기준 좌표 (기본 1920×1080 = 녹화 CSS 뷰포트).
    입력이 4K 든 1080p 든 같은 좌표를 쓴다 (DPR = 입력 폭 / ref 폭).
  - z: 배율. 1 = 전체. 2 = 녹화 화면 폭의 절반이 보임.
  - 키프레임 사이는 sine×75% + linear×25% 이징 (끝점에서 멈춰 보이지 않게). 배율은 로그 공간에서 보간한다.
    같은 값의 키프레임을 연달아 두면 그 사이는 멈춘다(홀드). 프레임마다 소수점 상자로 잘라 줄이므로 정수 반올림 떨림이 없다.

모드:
  full (기본): 입력 화면을 그대로 줌·팬. 화면 밖으로 나가지 않게 중심을 안쪽으로 당긴다.
  framed (--framed): 어두운 배경(파란 글로우·그림자) 위에 둥근 브라우저 창(녹화 원본 + 정지 브라우저 바)을 놓은 큰 캔버스를 만들고,
    카메라가 캔버스 전체를 줌·팬한다. 바·창 틀·배경이 화면과 한 몸으로 커지고 움직인다.
    z<=1 이면 캔버스 전체(창과 여백), z>1 이면 녹화 화면 폭의 1/z 가 보이게 맞춘다.
    키프레임 z 를 캔버스 배율로 바꾼 뒤 보간한다 (보간 뒤에 바꾸면 z=1 → 1.0001 에서 화면이 16% 튄다).
    브라우저 바: 입력 위 chrome_top×DPR 줄을 --bar 이미지로 덮는다 (주소가 바뀌어도 바는 그대로). --bar 가 없으면
    입력 --bar-t 초(기본 1.0) 프레임에서 `bar` 와 같은 방법으로 만들어 쓴다 (첫 프레임은 페이드로 검을 수 있어 피한다).

검사 (렌더 전에 출력, --check 면 검사만):
  - 카메라가 캔버스·화면 밖을 요구해 중심을 당긴 구간.
  - framed 에서 줌인 상태(앞뒤 키가 모두 z>=1)인데 보이는 영역이 녹화 화면(창) 밖으로 VIEW_TOL(ref px) 넘게 나간 구간
    (배경이 한쪽에만 보임). 예: ref 1920×1080 이면 보이는 영역 오른쪽 <= 1930, 아래 <= 1090. z=1 에서 줌인·줌아웃하는 도중은 뺀다.
  - 배지(×N) 구간인데 z≠1 인 구간: edit_clips 구간 표(--timeline, 없으면 <입력 이름>.json 자동)의 badge 구간과 대조.
  - framed 에서 배지가 브라우저 바 높이 안에 있어 바에 가려지는 경우 (edit_clips 의 badge margin 을 키운다).

bar 부명령: 녹화 스틸(또는 영상의 --t 초 프레임)에서 위 chrome_top×DPR 줄을 잘라, 주소·확장 아이콘 영역(--blank, ref px 가로 범위)을
  그 영역의 중앙값 색(바 배경색)으로 칠한다. 맨 아래 1 ref px 구분선은 남긴다.
  한계: 단색 바만 맞다 (그라데이션·반투명 바는 얼룩). 기본 --blank 는 Aside 창(1920 폭, 새로고침 버튼 뒤부터 오른쪽 끝까지.
  모서리도 바 색이 되지만 render 의 둥근 마스크가 깎는다) 기준이다. 다른 브라우저·창 폭이면 스틸을 보고 --blank 를 정한다. 탭 줄이 있는 브라우저는 chrome_top 을 탭 줄까지 포함해 준다.

출력: render 는 <입력 이름>_cam_v1.mp4 … (덮어쓰지 않음, --out 을 주면 그 이름 기준 버저닝). libx264 slow crf 12, yuv420p, bt709,
  +faststart. 입력에 오디오가 있으면 그대로 복사. 프레임 수·fps 는 입력과 같다.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

# ── 설정값 ──────────────────────────────────────────────
REF_W, REF_H = 1920, 1080        # 키프레임 좌표계 (녹화 CSS 뷰포트)
OUT_W, OUT_H = 1920, 1080
SINE_MIX = 0.75                  # 이징: sine 비율 (나머지는 linear)
RESAMPLE = Image.BICUBIC
CRF, PRESET = 12, "slow"
# framed 모드 (길이는 ref px, 즉 녹화 화면 1920 폭 기준. 캔버스에서는 DPR 을 곱한다)
BG = "#1F1F1F"
GLOW = "#62A4FF"
GLOW_CENTER = (1350, 250)        # 글로우 중심 (z=1 출력 화면 기준 px)
GLOW_RADIUS = (700, 450)         # 글로우 가로·세로 반경 (출력 px)
GLOW_STRENGTH = 0.35
RADIUS = 14                      # 창 모서리 반경 (ref px)
MARGIN = 135                     # z=1 에서 창 양옆 여백 (ref px = 출력 폭 1920 기준 px). 창 폭 비율 = (1920 - 2×여백) / 1920
SHADOW = {"dy": 20, "alpha": 150, "blur": 32}   # 창 그림자 (ref px)
CHROME_TOP = 42                  # 브라우저 바 높이 (CSS px = ref px). Aside 창 기준
VIEW_TOL = 10                    # 보이는 영역이 녹화 화면 밖으로 나가도 되는 여유 (ref px)
# bar 부명령
BLANK_X = (222, REF_W)           # 칠할 가로 범위 (ref px): 새로고침 버튼 뒤 ~ 오른쪽 끝 (둥근 모서리는 render 가 마스크로 깎는다)
SEP_ROWS = 1                     # 아래 구분선 (ref px), 칠하지 않는다


# ── 순수 함수 (이징·카메라·좌표) ────────────────────────
def ease(u):
    u = min(max(u, 0.0), 1.0)
    return SINE_MIX * (0.5 - 0.5 * math.cos(math.pi * u)) + (1 - SINE_MIX) * u


def camera_at(keys, t):
    """t 시점의 (cx, cy, z). keys 는 t 순 정렬."""
    if t <= keys[0]["t"]:
        k = keys[0]
        return k["cx"], k["cy"], k["z"]
    for a, b in zip(keys, keys[1:]):
        if t <= b["t"]:
            u = ease((t - a["t"]) / max(b["t"] - a["t"], 1e-6))
            z = math.exp(math.log(a["z"]) + (math.log(b["z"]) - math.log(a["z"])) * u)
            return a["cx"] + (b["cx"] - a["cx"]) * u, a["cy"] + (b["cy"] - a["cy"]) * u, z
    k = keys[-1]
    return k["cx"], k["cy"], k["z"]


def neighbor_z(keys, t):
    """t 를 감싸는 두 키프레임의 z (처음 앞·끝 뒤는 그 키 하나). z=1 에서 줌인하는 도중은 배경이 보이는 게 자연스러워 검사에서 뺀다."""
    if t <= keys[0]["t"]:
        return keys[0]["z"], keys[0]["z"]
    for a, b in zip(keys, keys[1:]):
        if t <= b["t"]:
            return a["z"], b["z"]
    return keys[-1]["z"], keys[-1]["z"]


def clamp_box(X, Y, w, h, W, H):
    """중심 (X, Y), 크기 w×h 상자를 W×H 안으로 당긴다. 반환: (상자, 당긴 거리 px)."""
    x0 = min(max(X - w / 2, 0), W - w)
    y0 = min(max(Y - h / 2, 0), H - h)
    return (x0, y0, x0 + w, y0 + h), max(abs(x0 - (X - w / 2)), abs(y0 - (Y - h / 2)))


def canvas_geom(src_w, src_h, out_w, out_h, margin, ref_w=REF_W):
    """framed 캔버스: 원본을 축소 없이 붙일 수 있는 크기. 반환 (CW, CH, WX, WY), 창 왼쪽 위 (WX, WY).
    margin 은 ref px (출력 크기와 무관하게 z=1 에서 창 폭 비율이 같다)."""
    win_frac = (ref_w - 2 * margin) / ref_w
    CW = round(src_w / win_frac)
    CH = round(CW * out_h / out_w)
    return CW, CH, (CW - src_w) // 2, (CH - src_h) // 2


def canvas_zoom(z, CW, src_w):
    """키프레임 z(녹화 화면 기준) → 캔버스 배율. z<=1 은 캔버스 전체(1.0). 보간 전에 키마다 바꾼다."""
    return 1.0 if z <= 1 else z * CW / src_w


def view_full(cx, cy, z, src_w, src_h, dpr):
    """full 모드: 원본 픽셀에서 잘라낼 상자 (당긴 거리 포함). z<1 은 1 로 본다 (원본보다 넓게 볼 수 없음)."""
    z = max(z, 1.0)
    return clamp_box(cx * dpr, cy * dpr, src_w / z, src_h / z, src_w, src_h)


def view_framed(cx, cy, zc, geom, dpr):
    """framed 모드: 캔버스에서 잘라낼 상자 (당긴 거리 포함). zc 는 캔버스 배율."""
    CW, CH, WX, WY = geom
    return clamp_box(WX + cx * dpr, WY + cy * dpr, CW / zc, CH / zc, CW, CH)


def ranges(flags, fps):
    """프레임별 (켜짐, 값) → [(시작초, 끝초, 최대값)] 연속 구간."""
    out, cur = [], None
    for f, v in enumerate(flags):
        if v is not None:
            if cur is None:
                cur = [f, f, v]
            else:
                cur[1], cur[2] = f, max(cur[2], v)
        elif cur is not None:
            out.append((cur[0] / fps, (cur[1] + 1) / fps, cur[2])); cur = None
    if cur is not None:
        out.append((cur[0] / fps, (cur[1] + 1) / fps, cur[2]))
    return out


def validate(keys, n_frames, fps, mode, src_w, src_h, dpr, geom, badge_spans, bar_h, badge_rects):
    """경고 문자열 목록. keys 는 이미 모드에 맞게(framed 면 캔버스 배율) 바뀐 키."""
    warns = []
    clamp, outside, zbad = [], [], []
    ref_w, ref_h = src_w / dpr, src_h / dpr
    for f in range(n_frames):
        t = f / fps
        cx, cy, z = camera_at(keys, t)
        if mode == "framed":
            box, pulled = view_framed(cx, cy, z, geom, dpr)
            CW, CH, WX, WY = geom
            over = None
            if min(neighbor_z(keys, t)) > CW / src_w - 1e-9:   # 앞뒤 키가 모두 z>=1 (줌인 유지·팬): 창 안만 보여야 한다
                x0, y0 = (box[0] - WX) / dpr, (box[1] - WY) / dpr
                x1, y1 = (box[2] - WX) / dpr, (box[3] - WY) / dpr
                o = max(-x0, -y0, x1 - ref_w, y1 - ref_h)
                over = o if o > VIEW_TOL else None
            outside.append(over)
            zfull = abs(z - 1.0) > 1e-3
        else:
            box, pulled = view_full(cx, cy, z, src_w, src_h, dpr)
            zfull = abs(z - 1.0) > 1e-3
        clamp.append(pulled / dpr if pulled > 0.5 else None)
        zsrc = z * src_w / geom[0] if mode == "framed" else z          # 녹화 화면 기준 배율로 알린다
        zbad.append(zsrc if zfull and any(a <= t < b for a, b in badge_spans) else None)
    for a, b, v in ranges(clamp, fps):
        warns.append(f"{a:.2f}–{b:.2f}s: 카메라가 화면 밖을 요구해 중심을 최대 {v:.0f} ref px 당김 (cx·cy 확인)")
    for a, b, v in ranges(outside, fps):
        warns.append(f"{a:.2f}–{b:.2f}s: 줌인 중 보이는 영역이 녹화 화면 밖으로 최대 {v:.0f} ref px 나감 "
                     f"(허용 {VIEW_TOL}, 보이는 영역은 0~{ref_w:.0f} × 0~{ref_h:.0f} 안이어야 함)")
    for a, b, v in ranges(zbad, fps):
        warns.append(f"{a:.2f}–{b:.2f}s: 배지(×N) 구간인데 카메라 z≠1 (배율 {v:.3f}). 배지 구간은 z=1 로 둔다")
    if mode == "framed":
        for r in badge_rects:
            if r[1] < bar_h:
                warns.append(f"배지 {r} 가 브라우저 바(위 {bar_h}px) 안이라 가려진다. edit_clips 배지 margin 을 "
                             f"{(bar_h + 0.02 * src_h) / src_h:.3f} 이상으로")
    return warns


def versioned(path):
    stem, ext = os.path.splitext(path)
    stem = re.sub(r"_v\d+$", "", stem)
    v = 1
    while os.path.exists(f"{stem}_v{v}{ext}"):
        v += 1
    return f"{stem}_v{v}{ext}"


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def parse_wh(s):
    if isinstance(s, (list, tuple)):
        return int(s[0]), int(s[1])
    w, h = s.lower().split("x")
    return int(w), int(h)


# ── 그리기 (Pillow·numpy) ───────────────────────────────
def blank_bar(img, chrome_top, ref_w, blank):
    """스틸 → 브라우저 바 이미지. 위 chrome_top×DPR 줄을 자르고 blank(ref px 가로 범위)를 그 영역 중앙값 색으로 칠한다."""
    import numpy as np
    dpr = img.width / ref_w
    h = round(chrome_top * dpr)
    a = np.array(img.convert("RGB").crop((0, 0, img.width, h)))
    x0, x1 = round(blank[0] * dpr), round(blank[1] * dpr)
    y1 = h - round(SEP_ROWS * dpr)
    reg = a[:y1, x0:x1].reshape(-1, 3)
    color = np.median(reg, 0).round().astype("uint8")
    a[:y1, x0:x1] = color
    return Image.fromarray(a), "#%02X%02X%02X" % tuple(int(v) for v in color)


def make_canvas(src_w, src_h, out_w, out_h, geom, dpr, bar, o):
    """배경(글로우·그림자)과 브라우저 바를 한 번만 그린 캔버스, 페이지(바 아래) 모서리 마스크."""
    from PIL import ImageDraw, ImageFilter
    import numpy as np
    CW, CH, WX, WY = geom
    bg, glow = hex_rgb(o["bg"]), hex_rgb(o["glow"])
    yy, xx = np.mgrid[0:CH, 0:CW].astype("float32")
    sx, sy = CW / out_w, CH / out_h
    g = np.exp(-(((xx - GLOW_CENTER[0] * sx) / (GLOW_RADIUS[0] * sx)) ** 2 +
                 ((yy - GLOW_CENTER[1] * sy) / (GLOW_RADIUS[1] * sy)) ** 2)) * GLOW_STRENGTH
    arr = np.stack([bg[i] + (glow[i] - bg[i]) * g for i in range(3)], -1).clip(0, 255).astype("uint8")
    canvas = Image.fromarray(arr).convert("RGBA")
    r = o["radius"] * dpr
    q = 4                                                    # 그림자는 1/4 크기로 흐린 뒤 키운다
    sh = Image.new("RGBA", (CW // q, CH // q), (0, 0, 0, 0))
    dy = SHADOW["dy"] * dpr
    ImageDraw.Draw(sh).rounded_rectangle((WX // q, (WY + dy) // q, (WX + src_w) // q, (WY + src_h + dy) // q),
                                         radius=r / q, fill=(0, 0, 0, SHADOW["alpha"]))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(SHADOW["blur"] * dpr / q)).resize((CW, CH), Image.BILINEAR))
    m = Image.new("L", (src_w, src_h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, src_w - 1, src_h - 1), radius=r, fill=255)
    bar_h = bar.height
    canvas = canvas.convert("RGB")
    canvas.paste(bar, (WX, WY), m.crop((0, 0, src_w, bar_h)))
    return canvas, m.crop((0, bar_h, src_w, src_h))


# ── ffmpeg ──────────────────────────────────────────────
def probe(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate",
                        "-of", "json", video], capture_output=True, text=True, check=True)
    st = json.loads(r.stdout)["streams"]
    v = next(s for s in st if s["codec_type"] == "video")
    num, den = v["r_frame_rate"].split("/")
    n = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", video], capture_output=True, text=True).stdout.strip()
    return int(v["width"]), int(v["height"]), float(num) / float(den), int(n), any(s["codec_type"] == "audio" for s in st)


def grab_frame(video, t, path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", path], check=True)
    return Image.open(path).convert("RGB")


# ── 부명령 ──────────────────────────────────────────────
def load_keys(path):
    d = json.load(open(path, encoding="utf-8"))
    opts = {} if isinstance(d, list) else {k: v for k, v in d.items() if k != "keys"}
    keys = d if isinstance(d, list) else d["keys"]
    base = os.path.dirname(os.path.abspath(path))
    if opts.get("bar") and not os.path.isabs(opts["bar"]):
        opts["bar"] = os.path.join(base, os.path.expanduser(opts["bar"]))
    keys = sorted(({"t": float(k["t"]), "cx": float(k["cx"]), "cy": float(k["cy"]), "z": float(k["z"])} for k in keys),
                  key=lambda k: k["t"])
    for k in keys:
        if k["z"] <= 0:
            sys.exit(f"z 는 0 보다 커야 함: {k}")
    return keys, opts


def load_badges(timeline_path):
    """edit_clips 구간 표 → (배지 보이는 구간 [(t0, t1)], 배지 상자 [[x,y,w,h]])."""
    if not timeline_path or not os.path.exists(timeline_path):
        return [], []
    d = json.load(open(timeline_path, encoding="utf-8"))
    spans, rects = [], []
    for s in d.get("segments", []):
        if s.get("badge"):
            spans.append((s.get("badge_start", s["out_start"]), s.get("badge_end", s["out_end"])))
            if s.get("badge_rect"):
                rects.append(s["badge_rect"])
    return spans, rects


def cmd_render(a):
    keys, jo = load_keys(a.keys)
    o = {"mode": "framed" if a.framed else jo.get("mode", "full"), "bar": a.bar or jo.get("bar"),
         "chrome_top": a.chrome_top if a.chrome_top is not None else jo.get("chrome_top", CHROME_TOP),
         "bg": a.bg or jo.get("bg", BG), "glow": a.glow or jo.get("glow", GLOW),
         "radius": a.radius if a.radius is not None else jo.get("radius", RADIUS),
         "margin": a.margin if a.margin is not None else jo.get("margin", MARGIN),
         "out_size": parse_wh(a.out_size or jo.get("out_size", (OUT_W, OUT_H))),
         "ref_size": parse_wh(a.ref_size or jo.get("ref_size", (REF_W, REF_H)))}
    src_w, src_h, fps, n_frames, has_audio = probe(a.video)
    out_w, out_h = o["out_size"]
    dpr = src_w / o["ref_size"][0]
    framed = o["mode"] == "framed"
    geom = canvas_geom(src_w, src_h, out_w, out_h, o["margin"], o["ref_size"][0]) if framed else None
    if framed:
        keys = [dict(k, z=canvas_zoom(k["z"], geom[0], src_w)) for k in keys]
    bar_h = round(o["chrome_top"] * dpr)
    tl = a.timeline or (os.path.splitext(a.video)[0] + ".json")
    spans, rects = load_badges(tl)
    print(f"camera: {os.path.basename(a.video)} {src_w}x{src_h}@{fps:g} {n_frames}프레임 → {out_w}x{out_h} "
          f"모드={o['mode']} DPR={dpr:g} 키 {len(keys)}개" + (f" 배지 구간 {len(spans)}개" if spans else ""), flush=True)
    warns = validate(keys, n_frames, fps, o["mode"], src_w, src_h, dpr, geom, spans, bar_h, rects)
    for w in warns:
        print("  경고: " + w, file=sys.stderr)
    if not warns:
        print("  검사: 경고 없음")
    if a.check:
        return

    tmp = tempfile.mkdtemp(prefix="camera_")
    if framed:
        if o["bar"]:
            bar = Image.open(o["bar"]).convert("RGB")
        else:
            bt = min(a.bar_t, n_frames / fps / 2)
            bar, col = blank_bar(grab_frame(a.video, bt, os.path.join(tmp, "f0.png")), o["chrome_top"], o["ref_size"][0], BLANK_X)
            print(f"  --bar 없음 → {bt:.2f}초 프레임에서 바를 만듦 (배경색 {col}). 확인하려면 `bar` 부명령으로 따로 뽑아 본다")
            if sum(hex_rgb(col)) < 60:
                print("  경고: 바 색이 거의 검정 (페이드·검은 화면에서 뽑았을 수 있음) → --bar-t 를 바꾸거나 --bar 를 준다", file=sys.stderr)
        if bar.size != (src_w, bar_h):
            bar = bar.resize((src_w, bar_h), Image.LANCZOS)
        canvas, pmask = make_canvas(src_w, src_h, out_w, out_h, geom, dpr, bar, o)
        WX, WY = geom[2], geom[3]
    out = versioned(os.path.abspath(a.out) if a.out else os.path.splitext(os.path.abspath(a.video))[0] + "_cam.mp4")
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", a.video, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc_in = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{out_w}x{out_h}", "-r", f"{fps:g}", "-i", "-"]
    amap = ["-i", a.video, "-map", "0:v", "-map", "1:a", "-c:a", "copy"] if has_audio else ["-an"]
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-n", *enc_in, *amap, "-c:v", "libx264", "-preset", PRESET,
                            "-crf", str(CRF), "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709",
                            "-colorspace", "bt709", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    size = src_w * src_h * 3
    n = 0
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        im = Image.frombuffer("RGB", (src_w, src_h), buf, "raw", "RGB", 0, 1)
        cx, cy, z = camera_at(keys, n / fps)
        if framed:
            # 페이지(바 아래)만 매 프레임 붙인다. 바·배경은 캔버스에 고정으로 그려져 있다
            canvas.paste(im.crop((0, bar_h, src_w, src_h)), (WX, WY + bar_h), pmask)
            frame = canvas.resize((out_w, out_h), RESAMPLE, box=view_framed(cx, cy, z, geom, dpr)[0])
        else:
            frame = im.resize((out_w, out_h), RESAMPLE, box=view_full(cx, cy, z, src_w, src_h, dpr)[0])
        enc.stdin.write(frame.tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    shutil.rmtree(tmp, ignore_errors=True)
    ok = "OK" if n == n_frames else f"불일치! (입력 {n_frames})"
    print(f"camera: {n} 프레임 {ok} → {out}")


def cmd_bar(a):
    tmp = tempfile.mkdtemp(prefix="camera_bar_")
    src = a.src
    if os.path.splitext(src)[1].lower() in (".png", ".jpg", ".jpeg"):
        img = Image.open(src).convert("RGB")
    else:
        img = grab_frame(src, a.t, os.path.join(tmp, "f.png"))
    x0, x1 = (float(v) for v in a.blank.split(":")) if a.blank else BLANK_X
    bar, col = blank_bar(img, a.chrome_top, a.ref_width, (x0, x1))
    out = versioned(os.path.abspath(a.out) if a.out else os.path.splitext(os.path.abspath(src))[0] + "_bar.png")
    bar.save(out)
    shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({"png": out, "w": bar.width, "h": bar.height, "fill": col, "blank_ref_px": [x0, x1]}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description="가상 카메라 줌·팬 (full / framed)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("render")
    p.add_argument("video"); p.add_argument("keys")
    p.add_argument("--framed", action="store_true", help="배경 위 브라우저 창 모드")
    p.add_argument("--bar", help="브라우저 바 이미지 (입력 폭으로 맞춰 늘림)")
    p.add_argument("--chrome-top", type=float, help=f"브라우저 바 높이 ref px (기본 {CHROME_TOP})")
    p.add_argument("--bar-t", type=float, default=1.0, help="--bar 가 없을 때 바를 뽑을 입력 시각(초, 기본 1.0)")
    p.add_argument("--bg"); p.add_argument("--glow")
    p.add_argument("--radius", type=float, help=f"창 모서리 반경 ref px (기본 {RADIUS})")
    p.add_argument("--margin", type=float, help=f"z=1 에서 창 양옆 여백 ref px (기본 {MARGIN})")
    p.add_argument("--out-size", help="출력 WxH (기본 1920x1080)")
    p.add_argument("--ref-size", help="키프레임 좌표계 WxH (기본 1920x1080)")
    p.add_argument("--timeline", help="edit_clips 구간 표 JSON (기본: <입력 이름>.json 이 있으면)")
    p.add_argument("--out"); p.add_argument("--check", action="store_true", help="검사만 하고 렌더하지 않음")
    p = sub.add_parser("bar")
    p.add_argument("src", help="스틸 PNG 또는 영상")
    p.add_argument("--t", type=float, default=1.0, help="영상일 때 뽑을 시각(초)")
    p.add_argument("--chrome-top", type=float, default=CHROME_TOP)
    p.add_argument("--ref-width", type=float, default=REF_W, help="녹화 CSS 뷰포트 폭 (DPR = 스틸 폭 / 이 값)")
    p.add_argument("--blank", help=f"칠할 가로 범위 ref px 'x0:x1' (기본 {BLANK_X[0]}:{BLANK_X[1]})")
    p.add_argument("--out")
    a = ap.parse_args()
    return cmd_render(a) if a.cmd == "render" else cmd_bar(a)


if __name__ == "__main__":
    main()
