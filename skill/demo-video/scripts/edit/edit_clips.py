#!/usr/bin/env python3
"""녹화 원본(VFR)을 구간별 배속으로 잘라 이어 붙인 클립을 만든다 (구간 배속 맵 편집기).

사용 (SE=~/.claude/skills/demo-video/scripts/edit):
  uv run --no-project --with pillow python3 $SE/edit_clips.py edit.json [--dry-run] [--print-filter] [--keep-temp]
  # ×N 배지가 없으면 Pillow 없이 python3 로도 된다.

설정 파일 (JSON, 또는 주석을 쓸 수 있는 Python 리터럴):
  {
    "name": "demo_clip",            # 출력 이름 → <out_dir>/demo_clip_v1.mp4, _v2 … (덮어쓰지 않음)
    "fps": 30, "size": [1920, 1080],
    "crop": [0, 152, 3600, 1936],   # (선택) 원본 픽셀 기준 x,y,w,h. 브라우저 바 잘라내기 등. 구간별 "crop" 으로 덮어쓰기 가능
    "sources": ["raw/take1.mov", "raw/take1b.mov"],   # 설정 파일 위치 기준 상대 경로 가능
    "segments": [
      {"src": 0, "a": 3.0,  "b": 22.8, "speed": 3.5, "label": "요청 타이핑 → 전송", "scene": "요청"},
      {"src": 0, "a": 22.8, "b": 425,  "speed": 65,  "label": "빌드 대기", "badge": true, "scene": "요청"},
      {"src": 0, "a": 425,  "b": 432,  "speed": 2,   "label": "노드 배치", "scene": "결과"}
    ],
    "transition": "cut",            # "cut" | "dip" (딥 투 블랙) | "dissolve" (크로스 디졸브)
    "dip": 0.35,                    # dip 일 때 앞 장면 페이드아웃·뒤 장면 페이드인 길이(초)
    "dissolve": 0.5,                # dissolve 일 때 두 장면이 겹치는 길이(초). 겹친 만큼 전체가 짧아진다
    "fade": 0.35,                   # 전체 처음·끝 페이드(초). 0 이면 없음
    "badge_threshold": 5,           # 이 배속을 넘는 구간에 "▶▶ ×N" 배지 (구간 "badge": false 로 끄기, true 로 강제)
    "badge": {"bg": "#2C2C2E", "fg": "#FFFFFF", "height": 0.042, "margin": 0.03},   # (선택) 배지 모양
    "out_dir": "out"                # 설정 파일 위치 기준
  }

장면(scene, 선택):
  - 어느 구간에도 "scene" 이 없으면 예전과 같다: dip·dissolve 는 모든 구간 사이에 들어간다.
  - 하나라도 있으면 "scene" 값이 바뀌는 곳에서만 전환이 들어가고, 같은 장면 안은 그냥 이어 붙인다(컷).
    scene 이 빠진 구간은 scene=null 로 본다 (앞 구간 값을 물려받지 않는다). 쓰려면 모든 구간에 적는다.
  - transition 이 cut 이면 scene 은 아무 일도 하지 않는다.

2단계 파이프라인:
  1단계 (원본을 한 번만 디코드, 구간마다 따로 출력): 구간마다 CFR 무손실 중간 파일(x264 qp 0)을 만들고 프레임 수를 확인한다.
    trim=start:end → [crop] → setpts=(PTS-STARTPTS)/배속 → fps=30 → tpad(끝 프레임 복제 안전망) → trim=end_frame(예상 프레임 수)
    → scale(lanczos) → setsar=1 → format=yuv420p → settb=AVTB
  2단계: 중간 파일들을 잇는다 (cut: concat, dip: 장면별 fade 후 concat, dissolve: 장면 사이 xfade) → 배지 → 전체 페이드 → 최종 인코딩.
  - 입력 시크(-ss)로 VFR 을 자르면 길이가 틀어진다 → 쓰지 않는다.
  - xfade 는 VFR 원본에 바로 걸면 길이가 잘린다 → 1단계에서 30fps 로 고정한 중간 파일끼리만 xfade 한다.
  - tpad: 화면이 멈춰 있어 구간 끝 근처에 원본 프레임이 없으면 fps 필터가 일찍 끝난다 → 마지막 프레임을 복제해 길이를 채운다.
  - 멈춘 구간: [a, b) 안에 원본 프레임이 하나도 없으면(화면이 그대로라 녹화기가 프레임을 안 씀) trim 이 아무것도 내보내지 않아
    tpad 도 복제할 프레임이 없다 → 예전에는 이 구간이 통째로 빠져 뒤가 당겨지고 전체가 짧아졌다.
    지금은 원본 프레임 시각을 미리 읽어(ffprobe 패킷, 디코드 없음) 그런 구간은 a 직전 마지막 프레임(그때 화면에 떠 있던 것)부터
    자른다 → 그 한 프레임이 정지 화면으로 구간 길이만큼 채워진다. 표에 [정지] 로 표시.
  - 알려진 동작: 구간 안 첫 프레임이 a 보다 늦게 오면(앞부분만 멈춤) 그 프레임이 구간 시작으로 당겨진다(내용이 그만큼 앞당겨짐).
    프레임 수는 정확하다. 예전과 같게 두었다.
배지: 이 ffmpeg 에는 drawtext 가 없을 수 있다 → Pillow 로 알약 PNG(2배로 그려 줄임)를 만들어
  overlay=…:enable='gte(t,시작)*lt(t,끝)' 로 출력 타임라인 위에 얹는다. 위치는 정수 픽셀, 배경 불투명. 전환(dip·dissolve) 구간에서는 숨긴다.
출력: libx264 slow crf 12, yuv420p, bt709 태그, +faststart, 무음(-an). 옆에 구간 표(<이름>_vN.json)를 남긴다.
  표: frames(전체 프레임 수, check.sh --expect-frames 에 그대로), segments[].out_start/out_end(디졸브 겹침 반영),
  segments[].frozen, 배지 구간은 badge_start/badge_end(배지가 보이는 시각)·badge_rect([x,y,w,h] 출력 픽셀),
  boundaries[](전환 위치: at 초, kind, dur 초).
"""
import argparse
import ast
import bisect
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

# ── 설정값 (기본) ───────────────────────────────────────
DEFAULTS = {
    "fps": 30,
    "size": [1920, 1080],
    "transition": "cut",
    "dip": 0.35,
    "dissolve": 0.5,
    "fade": 0.35,
    "badge_threshold": 5,
    "out_dir": "out",
    "crf": 12,
    "preset": "slow",
}
BADGE_DEFAULT = {
    "bg": "#2C2C2E",      # 회색 알약 (불투명: 뒤 화면이 비쳐 일렁이지 않게)
    "fg": "#FFFFFF",
    "height": 0.042,      # 출력 높이 대비 알약 높이
    "margin": 0.03,       # 출력 높이 대비 오른쪽·위 여백
    "font": None,         # 폰트 파일 경로 (없으면 Pretendard SemiBold → Apple SD Gothic Neo)
}
TRANSITIONS = ("cut", "dip", "dissolve")
SUPERSAMPLE = 2           # 배지를 2배로 그린 뒤 줄여 안티앨리어싱
ASPECT_TOL = 0.005        # 이 이하 비율 차이는 그냥 늘림(scale), 넘으면 맞춤+여백(pad)
HOLD_EPS = 1e-4           # 정지 구간: 직전 프레임 시각보다 이만큼 앞에서 자른다 (부동소수 오차 방지)
INTER_CODEC = ["-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p"]   # 중간 파일: 무손실


# ── 순수 함수 (시간·길이 계산) ──────────────────────────
def seg_duration_str(a, b, speed):
    """trim=duration 에 넣는 문자열. 프레임 수 계산도 반드시 같은 문자열로 한다."""
    return f"{(b - a) / speed:.3f}"


def seg_frames(a, b, speed, fps):
    """trim=duration=d 뒤 fps 고정 구간의 프레임 수 = pts < d 인 프레임 수 = ceil(d*fps)."""
    d = float(seg_duration_str(a, b, speed))
    return int(math.ceil(d * fps - 1e-6))


def timeline(segments, fps):
    """구간마다 (출력 시작초, 출력 끝초, 프레임 수). 전환 겹침 없이 이어 붙인 타임라인 (프레임 단위)."""
    out, n0 = [], 0
    for s in segments:
        n = seg_frames(s["a"], s["b"], s["speed"], fps)
        out.append((n0 / fps, (n0 + n) / fps, n))
        n0 += n
    return out, n0


def hold_start(pts, a, b):
    """[a, b) 안에 원본 프레임이 하나도 없으면 그때 화면에 떠 있던 프레임(a 이하 마지막 프레임) 시각, 있으면 None.
    pts: 정렬된 프레임 시각 목록. a 이전 프레임이 없으면 첫 프레임."""
    if not pts:
        return None
    i = bisect.bisect_left(pts, a)
    if i < len(pts) and pts[i] < b:
        return None
    return pts[i - 1] if i > 0 else pts[0]


def scene_groups(segments, transition):
    """전환이 들어가는 단위(장면) 목록 = 구간 번호 묶음. scene 키가 없으면 구간 하나가 한 장면 (예전 동작)."""
    n = len(segments)
    if transition == "cut" or not any("scene" in s for s in segments):
        return [[i] for i in range(n)]
    groups = [[0]]
    for i in range(1, n):
        if segments[i].get("scene") != segments[i - 1].get("scene"):
            groups.append([i])
        else:
            groups[-1].append(i)
    return groups


def layout(seg_ns, groups, transition, fps, dissolve):
    """출력 타임라인. seg_ns: 구간별 프레임 수.
    반환: (구간별 (시작 프레임, 프레임 수), 장면별 겹침 프레임 dd_in (첫 장면 0), 전체 프레임 수).
    dissolve 는 장면 사이를 dd 프레임 겹친다: dd = min(round(dissolve*fps), 앞 장면 길이//2, 뒤 장면 길이//2)."""
    glen = [sum(seg_ns[i] for i in g) for g in groups]
    D = int(round(dissolve * fps)) if transition == "dissolve" else 0
    pos, dd_in, acc = [None] * len(seg_ns), [], 0
    for j, g in enumerate(groups):
        dd = min(D, glen[j - 1] // 2, glen[j] // 2) if j > 0 else 0
        start = acc - dd
        dd_in.append(dd)
        f = start
        for i in g:
            pos[i] = (f, seg_ns[i])
            f += seg_ns[i]
        acc = start + glen[j]
    return pos, dd_in, acc


def badge_window(i, groups, dd_in, pos, transition, fps, dip):
    """배지가 보이는 출력 시각 (t0, t1). 장면 전환(dip·dissolve) 동안은 숨긴다."""
    f0, n = pos[i]
    t0, t1 = f0 / fps, (f0 + n) / fps
    j = next(k for k, g in enumerate(groups) if i in g)
    first, last = groups[j][0] == i, groups[j][-1] == i
    if transition == "dip":
        if first and j > 0:
            t0 += dip
        if last and j < len(groups) - 1:
            t1 -= dip
    elif transition == "dissolve":
        if first and j > 0:
            t0 += dd_in[j] / fps
        if last and j < len(groups) - 1:
            t1 -= dd_in[j + 1] / fps
    return t0, t1


def fmt_speed(sp):
    return f"{int(sp)}" if float(sp).is_integer() else f"{sp:g}"


def badge_on(seg, threshold):
    b = seg.get("badge")
    if b is False:
        return False
    if b is True:
        return True
    return seg["speed"] > threshold


def next_version_path(out_dir, name, ext=".mp4"):
    os.makedirs(out_dir, exist_ok=True)
    v = 1
    while os.path.exists(os.path.join(out_dir, f"{name}_v{v}{ext}")):
        v += 1
    return os.path.join(out_dir, f"{name}_v{v}{ext}")


# ── 설정 읽기 ───────────────────────────────────────────
def load_config(path):
    txt = open(path, encoding="utf-8").read()
    try:
        cfg = json.loads(txt)
    except json.JSONDecodeError:
        cfg = ast.literal_eval(txt)
    base = os.path.dirname(os.path.abspath(path))
    c = dict(DEFAULTS)
    c.update(cfg)
    c["badge"] = {**BADGE_DEFAULT, **(cfg.get("badge") or {})}
    rel = lambda p: p if os.path.isabs(p) else os.path.join(base, os.path.expanduser(p))
    c["sources"] = [rel(p) for p in c["sources"]]
    c["out_dir"] = rel(c["out_dir"])
    if "name" not in c:
        c["name"] = os.path.splitext(os.path.basename(path))[0]
    segs = []
    for i, s in enumerate(c["segments"]):
        if isinstance(s, (list, tuple)):     # 예전 형식: (src, a, b, speed) 또는 (a, b, speed)
            s = dict(zip(("src", "a", "b", "speed"), s if len(s) == 4 else (0, *s)))
        s = {"src": 0, "speed": 1.0, "label": "", **s}
        s["a"], s["b"], s["speed"] = float(s["a"]), float(s["b"]), float(s["speed"])
        if s["b"] <= s["a"] or s["speed"] <= 0:
            sys.exit(f"구간 {i}: a<b, speed>0 이어야 함 ({s})")
        if not 0 <= s["src"] < len(c["sources"]):
            sys.exit(f"구간 {i}: src {s['src']} 없음")
        segs.append(s)
    c["segments"] = segs
    if c["transition"] not in TRANSITIONS:
        sys.exit("transition 은 cut, dip, dissolve 중 하나")
    return c


def probe_size(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    w, h = r.stdout.strip().split(",")[:2]
    return int(w), int(h)


def probe_pts(path):
    """원본 프레임 시각 목록(정렬, 초). 패킷만 읽어 빠르다. ffmpeg 처럼 파일 start_time 을 빼서 trim 과 같은 기준으로 맞춘다."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                        "-show_entries", "format=start_time", "-of", "default=nw=1", path], capture_output=True, text=True)
    pts, start = [], 0.0
    for ln in r.stdout.splitlines():
        k, _, v = ln.partition("=")
        try:
            if k == "pts_time":
                pts.append(float(v))
            elif k == "start_time":
                start = float(v)
        except ValueError:
            pass
    return sorted(p - start for p in pts)


# ── 배지 PNG (Pillow) ───────────────────────────────────
def find_font(weight="SemiBold", explicit=None):
    """(경로, ttc index). Pretendard → Apple SD Gothic Neo 순."""
    if explicit and os.path.exists(os.path.expanduser(explicit)):
        return os.path.expanduser(explicit), 0
    for d in (os.path.expanduser("~/Library/Fonts"), "/Library/Fonts"):
        p = os.path.join(d, f"Pretendard-{weight}.ttf")
        if os.path.exists(p):
            return p, 0
    sd = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
    idx = {"Regular": 0, "Medium": 2, "SemiBold": 4, "Bold": 6}.get(weight, 4)
    if os.path.exists(sd):
        return sd, idx
    sys.exit("한글 폰트를 찾지 못함 (Pretendard 또는 Apple SD Gothic Neo)")


def hex_rgba(h, alpha=255):
    h = h.lstrip("#")
    if len(h) == 8:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (alpha,)


def render_badge(speed, out_h, style, path):
    """'▶▶ ×N' 알약. ▶ 는 폰트에 없을 수 있어 다각형으로 그린다. 반환: (w, h) 정수 픽셀."""
    from PIL import Image, ImageDraw, ImageFont
    H = max(16, int(round(out_h * style["height"])))
    S = SUPERSAMPLE
    fpath, fidx = find_font("SemiBold", style.get("font"))
    font = ImageFont.truetype(fpath, int(round(H * 0.52 * S)), index=fidx)
    text = f"×{fmt_speed(speed)}"
    pad = H * 0.42
    tri_w, tri_h, tri_step = H * 0.30, H * 0.36, H * 0.24   # 두 삼각형이 살짝 겹치게
    gap = H * 0.16
    tw = font.getlength(text) / S
    W = int(math.ceil(pad + tri_step + tri_w + gap + tw + pad))
    img = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, W * S - 1, H * S - 1], radius=H * S / 2, fill=hex_rgba(style["bg"]))
    fg = hex_rgba(style["fg"])
    cy = H * S / 2
    for k in range(2):
        x0 = (pad + k * tri_step) * S
        d.polygon([(x0, cy - tri_h * S / 2), (x0, cy + tri_h * S / 2), (x0 + tri_w * S, cy)], fill=fg)
    tx = (pad + tri_step + tri_w + gap) * S
    d.text((tx, cy), text, font=font, fill=fg, anchor="lm")
    img = img.resize((W, H), Image.LANCZOS)
    img.save(path)
    return W, H


# ── 필터 그래프 ─────────────────────────────────────────
def build_seg_filter(c, src_sizes, holds):
    """1단계: 원본 → 구간별 CFR 스트림 [s0] [s1] … (구간마다 따로 출력 파일로 보낸다)."""
    fps, (W, H) = c["fps"], c["size"]
    segs = c["segments"]
    parts = []
    for k in range(len(c["sources"])):
        idx = [i for i, s in enumerate(segs) if s["src"] == k]
        if idx:
            parts.append(f"[{k}:v]split={len(idx)}" + "".join(f"[in{i}]" for i in idx))
    for i, s in enumerate(segs):
        a, b, sp = s["a"], s["b"], s["speed"]
        d = seg_duration_str(a, b, sp)
        crop = s.get("crop", c.get("crop"))
        iw, ih = (crop[2], crop[3]) if crop else src_sizes[s["src"]]
        start = f"{max(0.0, holds[i] - HOLD_EPS):.6f}" if holds[i] is not None else f"{a}"
        chain = [f"trim=start={start}:end={b}"]
        if crop:
            chain.append(f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}")
        chain += [f"setpts=(PTS-STARTPTS)/{sp:g}", f"fps={fps}", f"tpad=stop_mode=clone:stop_duration={d}",
                  f"trim=end_frame={seg_frames(a, b, sp, fps)}"]  # 프레임 단위로 잘라 예상 프레임 수와 정확히 맞춘다
        if abs(iw / ih - W / H) <= ASPECT_TOL * (W / H):
            chain.append(f"scale={W}:{H}:flags=lanczos")
        else:
            chain.append(f"scale={W}:{H}:flags=lanczos:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                         f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black")
        chain += ["setsar=1", "format=yuv420p", "settb=AVTB"]
        parts.append(f"[in{i}]{','.join(chain)}[s{i}]")
    return ";".join(parts)


def build_join_filter(c, seg_ns, groups, badges, n_badge_inputs_start):
    """2단계: 중간 파일(입력 0..N-1) → 잇기(cut/dip/dissolve) → 배지 → 전체 페이드 → [out]."""
    fps, (W, H) = c["fps"], c["size"]
    tr, n = c["transition"], len(seg_ns)
    pos, dd_in, total_frames = layout(seg_ns, groups, tr, fps, c["dissolve"])
    total = total_frames / fps
    parts = []
    for i in range(n):
        fx = "settb=AVTB" if tr != "dissolve" else f"settb=AVTB,fps={fps},format=yuv420p"
        parts.append(f"[{i}:v]{fx}[s{i}]")
    if tr == "cut" or len(groups) == 1:
        parts.append("".join(f"[s{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]")
    else:
        # 장면 안은 concat, 장면 사이에만 전환
        gl = []
        for j, g in enumerate(groups):
            if len(g) == 1:
                gl.append(f"s{g[0]}")
            else:
                parts.append("".join(f"[s{i}]" for i in g) + f"concat=n={len(g)}:v=1:a=0[g{j}]")
                gl.append(f"g{j}")
        if tr == "dip":
            dip = c["dip"]
            for j, g in enumerate(groups):
                ln = sum(seg_ns[i] for i in g) / fps
                dd = min(dip, ln / 2)
                fx = []
                if j > 0:
                    fx.append(f"fade=t=in:st=0:d={dd:.3f}")
                if j < len(groups) - 1:
                    fx.append(f"fade=t=out:st={ln - dd:.3f}:d={dd:.3f}")
                parts.append(f"[{gl[j]}]{','.join(fx) or 'null'}[f{j}]")
            parts.append("".join(f"[f{j}]" for j in range(len(groups))) + f"concat=n={len(groups)}:v=1:a=0[cat]")
        else:   # dissolve: xfade 체인. offset = 지금까지 출력 프레임 - 겹침
            prev, acc = gl[0], sum(seg_ns[i] for i in groups[0])
            for j in range(1, len(groups)):
                dd = dd_in[j]
                lab = "cat" if j == len(groups) - 1 else f"x{j}"
                if dd > 0:
                    parts.append(f"[{prev}][{gl[j]}]xfade=transition=fade:duration={dd / fps:.6f}:"
                                 f"offset={(acc - dd) / fps:.6f}[{lab}]")
                else:
                    parts.append(f"[{prev}][{gl[j]}]concat=n=2:v=1:a=0[{lab}]")
                acc += sum(seg_ns[i] for i in groups[j]) - dd
                prev = lab
    last = "cat"
    # 배지 (출력 타임라인 기준)
    rects = {}
    for j, (i, bw, bh) in enumerate(badges):
        t0, t1 = badge_window(i, groups, dd_in, pos, tr, fps, c["dip"])
        margin = int(round(H * c["badge"]["margin"]))
        x, y = W - margin - bw, margin
        rects[i] = (t0, t1, [x, y, bw, bh])
        k = n_badge_inputs_start + j
        parts.append(f"[{k}:v]format=rgba[bd{j}]")
        parts.append(f"[{last}][bd{j}]overlay=x={x}:y={y}:eof_action=pass:"
                     f"enable='gte(t,{t0:.4f})*lt(t,{t1:.4f})'[ov{j}]")
        last = f"ov{j}"
    fade = c["fade"] or 0
    if fade > 0:
        parts.append(f"[{last}]fade=t=in:st=0:d={fade},fade=t=out:st={total - fade:.3f}:d={fade},format=yuv420p[out]")
    else:
        parts.append(f"[{last}]format=yuv420p[out]")
    return ";".join(parts), pos, dd_in, total_frames, rects


# ── 실행 ────────────────────────────────────────────────
def count_frames(path, packets=False):
    key = "nb_read_packets" if packets else "nb_read_frames"
    r = subprocess.run(["ffprobe", "-v", "error", "-count_packets" if packets else "-count_frames", "-select_streams", "v:0",
                        "-show_entries", f"stream={key}", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return int(r.stdout.strip())
    except ValueError:
        return None


def encode_segments(c, fc, paths):
    """1단계 ffmpeg: 원본마다 한 번 디코드, 구간마다 무손실 중간 파일."""
    inputs = sum((["-i", p] for p in c["sources"]), [])
    outs = []
    for i, p in enumerate(paths):
        outs += ["-map", f"[s{i}]", "-an", *INTER_CODEC, p]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc, *outs], check=True)


def main():
    ap = argparse.ArgumentParser(description="구간 배속 맵 편집기 (VFR 안전)")
    ap.add_argument("config")
    ap.add_argument("--dry-run", action="store_true", help="구간 표와 예상 길이만 출력")
    ap.add_argument("--print-filter", action="store_true", help="ffmpeg 필터 그래프(1·2단계) 출력")
    ap.add_argument("--no-verify", action="store_true", help="인코딩 후 최종 프레임 수 확인 생략")
    ap.add_argument("--keep-temp", action="store_true", help="구간별 중간 파일·배지 PNG 를 지우지 않음")
    a = ap.parse_args()
    c = load_config(a.config)
    for p in c["sources"]:
        if not os.path.exists(p):
            sys.exit(f"원본 없음: {p}")
    fps, segs = c["fps"], c["segments"]
    src_sizes = [probe_size(p) for p in c["sources"]]
    pts = [probe_pts(p) for p in c["sources"]]
    holds = [hold_start(pts[s["src"]], s["a"], s["b"]) for s in segs]
    badge_idx = [i for i, s in enumerate(segs) if badge_on(s, c["badge_threshold"])]
    seg_ns = [seg_frames(s["a"], s["b"], s["speed"], fps) for s in segs]
    groups = scene_groups(segs, c["transition"])

    tmp = tempfile.mkdtemp(prefix="edit_clips_")
    badges, badge_files = [], []
    if not a.dry_run:
        for i in badge_idx:
            png = os.path.join(tmp, f"badge_{i}.png")
            bw, bh = render_badge(segs[i]["speed"], c["size"][1], c["badge"], png)
            badges.append((i, bw, bh)); badge_files.append(png)
    else:
        badges = [(i, 0, 0) for i in badge_idx]

    fc1 = build_seg_filter(c, src_sizes, holds)
    fc2, pos, dd_in, total_frames, rects = build_join_filter(c, seg_ns, groups, badges, len(segs))
    total = total_frames / fps
    out = next_version_path(c["out_dir"], c["name"])

    tr_desc = c["transition"] + (f" {c['dip']}s" if c["transition"] == "dip" else
                                 f" {c['dissolve']}s" if c["transition"] == "dissolve" else "")
    print(f"[{c['name']}] {len(segs)}구간 {len(groups)}장면  {c['size'][0]}x{c['size'][1]}@{fps}  전환={tr_desc}")
    print(f"{'#':>2} {'src':>3} {'원본 a–b':>17} {'배속':>6} {'출력 시작–끝':>15} {'길이':>7} {'프레임':>6}  라벨")
    for i, s in enumerate(segs):
        f0, n = pos[i]
        t0, t1 = f0 / fps, (f0 + n) / fps
        bd = " [▶▶]" if i in badge_idx else ""
        fz = " [정지]" if holds[i] is not None else ""
        sc = f" ({s['scene']})" if "scene" in s else ""
        print(f"{i:>2} {s['src']:>3} {s['a']:8.2f}–{s['b']:8.2f} ×{fmt_speed(s['speed']):>5} "
              f"{t0:7.2f}–{t1:7.2f} {t1 - t0:6.2f}s {n:>6}  {s['label']}{sc}{bd}{fz}")
    if any(dd_in):
        print("디졸브 겹침(프레임): " + ", ".join(f"장면 {j}: {d}" for j, d in enumerate(dd_in) if j > 0))
    print(f"예상 길이 {total:.3f}s = {total_frames} 프레임 → {out}")
    if a.print_filter:
        print("# 1단계 (구간별 중간 파일)\n" + fc1.replace(";", ";\n"))
        print("# 2단계 (잇기·배지·페이드)\n" + fc2.replace(";", ";\n"))
    if a.dry_run:
        shutil.rmtree(tmp, ignore_errors=True)
        return

    # 1단계: 구간별 CFR 중간 파일 + 프레임 수 확인
    seg_paths = [os.path.join(tmp, f"seg_{i:03d}.mp4") for i in range(len(segs))]
    encode_segments(c, fc1, seg_paths)
    for i, p in enumerate(seg_paths):
        got = count_frames(p, packets=True)
        if got != seg_ns[i]:
            sys.exit(f"구간 {i} ({segs[i]['label']}): 중간 파일 프레임 {got} ≠ 예상 {seg_ns[i]}. 원본 범위(a·b)를 확인. 임시 폴더 {tmp}")

    # 2단계: 잇기 → 배지 → 페이드 → 최종
    inputs = sum((["-i", p] for p in seg_paths), [])
    for png in badge_files:
        inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{total + 1:.3f}", "-i", png]
    cmd = ["ffmpeg", "-v", "error", "-n", *inputs, "-filter_complex", fc2, "-map", "[out]", "-an",
           "-c:v", "libx264", "-preset", c["preset"], "-crf", str(c["crf"]), "-pix_fmt", "yuv420p",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)

    side = os.path.splitext(out)[0] + ".json"
    seg_rows = []
    for i, s in enumerate(segs):
        f0, n = pos[i]
        row = {**s, "out_start": f0 / fps, "out_end": (f0 + n) / fps, "frames": n, "badge": i in badge_idx,
               "frozen": holds[i] is not None}
        if i in rects:
            row["badge_start"], row["badge_end"], row["badge_rect"] = rects[i]
        seg_rows.append(row)
    bounds = []
    for j in range(1, len(groups)):
        at = pos[groups[j][0]][0] / fps
        if c["transition"] == "dissolve":
            bounds.append({"at": at, "kind": "dissolve", "dur": dd_in[j] / fps})
        elif c["transition"] == "dip":
            bounds.append({"at": at, "kind": "dip", "dur": c["dip"]})
    json.dump({"out": out, "fps": fps, "size": c["size"], "frames": total_frames, "duration": total,
               "transition": c["transition"], "segments": seg_rows, "boundaries": bounds},
              open(side, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    if not a.no_verify:
        n = count_frames(out)
        ok = "OK" if n == total_frames else "불일치!"
        print(f"확인: 실제 프레임 {n} / 예상 {total_frames} → {ok}")
    if a.keep_temp:
        print(f"중간 파일: {tmp}")
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    print("done", out)


if __name__ == "__main__":
    main()
