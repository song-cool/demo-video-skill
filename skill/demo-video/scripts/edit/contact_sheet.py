#!/usr/bin/env python3
"""영상에서 프레임을 뽑아 시각·프레임 번호가 적힌 격자 시트(PNG)를 만든다 (검토용).

사용 (SE=~/.claude/skills/demo-video/scripts/edit):
  uv run --no-project --with pillow python3 $SE/contact_sheet.py <video> [--every 2s | --at 1.5,4,9 | --frames 0,30,90]
         [--cols 4] [--crop x,y,w,h] [--width 1920] [--out 경로.png]

- 기본: --every 2s. --at 은 초 목록, --frames 는 프레임 번호 목록(정확한 프레임 선택, 한 번 디코드).
- --crop: 원본 픽셀 기준으로 잘라서 확대해 보기 (칩·글자 잘림 확인 등).
- 출력: 기본 <영상 폴더>/shots/<영상 이름>_sheet_v1.png, _v2 … (덮어쓰지 않음). --out 을 주면 그 이름 기준으로 버저닝.
- 스틸 한 장씩 뽑을 때는 입력 시크(-ss)로 충분하다 (편집 결과물은 CFR 이라 정확).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

# ── 설정값 ──────────────────────────────────────────────
SHEET_W = 1920
GUTTER = 12
LABEL_H = 30
BG = (24, 24, 27)
FG = (235, 235, 240)
SUB = (150, 150, 160)
FONT_SIZE = 18
MAX_TILES = 120


# ── 순수 함수 ───────────────────────────────────────────
def parse_every(s):
    m = re.fullmatch(r"([\d.]+)\s*s?", s.strip())
    if not m:
        raise ValueError(f"--every 형식: 2s, 0.5s ({s})")
    return float(m.group(1))


def parse_list(s, cast=float):
    return [cast(x) for x in s.split(",") if x.strip()]


def grid(n, cols, sheet_w, aspect):
    tile_w = (sheet_w - GUTTER * (cols + 1)) // cols
    tile_h = int(round(tile_w / aspect))
    rows = (n + cols - 1) // cols
    h = GUTTER + rows * (tile_h + LABEL_H + GUTTER)
    return tile_w, tile_h, rows, h


def versioned(path):
    stem, ext = os.path.splitext(path)
    stem = re.sub(r"_v\d+$", "", stem)
    v = 1
    while os.path.exists(f"{stem}_v{v}{ext}"):
        v += 1
    return f"{stem}_v{v}{ext}"


def fmt_t(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


# ── 입출력 ──────────────────────────────────────────────
def probe(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,avg_frame_rate", "-show_entries", "format=duration", "-of",
                        "default=nw=1", video], capture_output=True, text=True, check=True)
    d = dict(ln.split("=", 1) for ln in r.stdout.strip().splitlines() if "=" in ln)
    num, den = d.get("avg_frame_rate", "30/1").split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    return int(d["width"]), int(d["height"]), float(d["duration"]), fps


def find_font():
    for d in (os.path.expanduser("~/Library/Fonts"), "/Library/Fonts"):
        p = os.path.join(d, "Pretendard-Medium.ttf")
        if os.path.exists(p):
            return ImageFont.truetype(p, FONT_SIZE)
    sd = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
    if os.path.exists(sd):
        return ImageFont.truetype(sd, FONT_SIZE, index=2)
    return ImageFont.load_default()


def grab_at(video, times, tmp):
    out = []
    for i, t in enumerate(times):
        p = os.path.join(tmp, f"t{i:04d}.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", p],
                       check=True)
        if os.path.exists(p):
            out.append((p, t, None))
    return out


def grab_frames(video, frames, fps, tmp):
    expr = "+".join(f"eq(n\\,{n})" for n in frames)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", f"select='{expr}'", "-fps_mode", "passthrough",
                    os.path.join(tmp, "f%04d.png")], check=True)
    files = sorted(f for f in os.listdir(tmp) if f.startswith("f"))
    return [(os.path.join(tmp, f), n / fps, n) for f, n in zip(files, sorted(frames))]


def main():
    ap = argparse.ArgumentParser(description="영상 프레임 격자 시트")
    ap.add_argument("video")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--every", default=None, help="간격 (예: 2s)")
    g.add_argument("--at", help="초 목록 (예: 1.5,4,9)")
    g.add_argument("--frames", help="프레임 번호 목록 (예: 0,30,90)")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--crop", help="x,y,w,h (원본 픽셀)")
    ap.add_argument("--width", type=int, default=SHEET_W)
    ap.add_argument("--out")
    a = ap.parse_args()

    W, H, dur, fps = probe(a.video)
    crop = parse_list(a.crop, int) if a.crop else None
    aspect = (crop[2] / crop[3]) if crop else (W / H)
    tmp = tempfile.mkdtemp(prefix="sheet_")
    try:
        if a.frames:
            shots = grab_frames(a.video, parse_list(a.frames, int), fps, tmp)
        else:
            if a.at:
                times = parse_list(a.at)
            else:
                step = parse_every(a.every or "2s")
                times, t = [], 0.0
                while t < dur and len(times) < MAX_TILES:
                    times.append(t); t += step
            times = [min(max(0.0, t), max(0.0, dur - 1.0 / fps)) for t in times]
            shots = grab_at(a.video, times, tmp)
        if not shots:
            sys.exit("뽑힌 프레임이 없음")
        cols = min(a.cols, len(shots))
        tw, th, rows, sh = grid(len(shots), cols, a.width, aspect)
        sheet = Image.new("RGB", (a.width, sh), BG)
        d = ImageDraw.Draw(sheet)
        font = find_font()
        for k, (p, t, n) in enumerate(shots):
            im = Image.open(p).convert("RGB")
            if crop:
                im = im.crop((crop[0], crop[1], crop[0] + crop[2], crop[1] + crop[3]))
            im = im.resize((tw, th), Image.LANCZOS)
            r, c = divmod(k, cols)
            x = GUTTER + c * (tw + GUTTER)
            y = GUTTER + r * (th + LABEL_H + GUTTER)
            sheet.paste(im, (x, y))
            fr = n if n is not None else int(round(t * fps))
            d.text((x, y + th + 6), f"{fmt_t(t)}  ({t:.2f}s)", font=font, fill=FG)
            d.text((x + tw, y + th + 6), f"#{fr}", font=font, fill=SUB, anchor="ra")
        if a.out:
            out = versioned(a.out)
        else:
            vd = os.path.dirname(os.path.abspath(a.video))
            stem = os.path.splitext(os.path.basename(a.video))[0]
            out = versioned(os.path.join(vd, "shots", f"{stem}_sheet.png"))
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        sheet.save(out)
        print(f"시트 {len(shots)}장 ({cols}열) → {out}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
