#!/usr/bin/env python3
"""녹화본에서 sync.js 동기화 마커(1초 검은 화면 + 흰 라벨)를 찾아 시각을 출력한다.

사용 (SH=~/.claude/skills/demo-video/scripts/shoot):
  python3 $SH/sync_find.py raw/take1.mov [--label-count N] [--crop x,y,w,h | --config shoot.config.json]
                           [--take take1 --dir .] [--from 0 --to 600] [--pic-th 0.80] [--pix-th 0.10]

- 검은 오버레이는 페이지 안에만 그려진다. 브라우저 상단 바·옆 패널·pane 사이 틈은 검지 않고 라벨은 희다.
  → --crop 으로 페이지 영역만 보게 하면 가장 정확하다 (원본 픽셀 기준). 분할 화면이면 pane 하나의 영역을 준다.
  → --config 를 주면 shoot.config.json 의 cropHintPx 를 쓴다.
- 판정: ffmpeg blackdetect: 화면의 pic_th 이상이 pix_th 보다 어두운 상태가 min_d 초 이상 이어지면 마커 1개.
  너무 긴 검은 구간(max_d 초과)은 마커가 아니라 화면 꺼짐 등으로 보고 뺀다.
- --label-count N: 찾은 개수가 N 이 아니면 종료 코드 1.
- --take: <dir>/raw/<take>.start 와 <dir>/evidence/<take>_marks.txt 의 SYNC 줄을 읽어
  "로그 시각으로 계산한 원본 초" 와 "녹화본에서 찾은 초" 의 차이를 보여준다 (녹화 시작 지연·드리프트 확인).
- 표준 라이브러리만 쓴다. ffmpeg 필요.
"""
import argparse
import json
import os
import re
import subprocess
import sys

# ── 설정값 ──────────────────────────────────────────────
PIC_TH = 0.80        # 검은 픽셀 비율 기준 (라벨 글자·남은 UI 를 감안)
PIX_TH = 0.10        # 픽셀 밝기 기준 (0~1)
MIN_D = 0.5          # 마커로 볼 최소 길이(초). sync.js 기본 1초
MAX_D = 3.0          # 이보다 길면 마커가 아님
ANALYZE_W = 480      # 분석용 축소 폭 (빠르게)


# ── 순수 함수 ───────────────────────────────────────────
def parse_black(log, offset=0.0):
    out = []
    for m in re.finditer(r"black_start:(-?[\d.]+)\s+black_end:(-?[\d.]+)\s+black_duration:([\d.]+)", log):
        a, b, d = float(m.group(1)), float(m.group(2)), float(m.group(3))
        out.append((a + offset, b + offset, d))
    return out


def pair_nearest(expected, found):
    """기대 시각 목록과 찾은 시각 목록을 가까운 것끼리 짝짓기 (순서 유지, 탐욕)."""
    pairs, used = [], set()
    for lab, t in expected:
        best, bd = None, None
        for j, (a, _, _) in enumerate(found):
            if j in used:
                continue
            dd = abs(a - t)
            if bd is None or dd < bd:
                best, bd = j, dd
        if best is not None:
            used.add(best)
        pairs.append((lab, t, found[best][0] if best is not None else None))
    return pairs


def read_sync_marks(start_p, marks_p):
    t0 = int(re.search(r"\d{12,}", open(start_p).read()).group(0))
    exp = []
    for ln in open(marks_p, encoding="utf-8", errors="replace"):
        s = re.sub(r"\x1b\[[0-9;]*m", "", ln).strip()
        if s.startswith("SYNC "):
            parts = s[5:].rsplit(None, 1)
            if len(parts) == 2 and parts[1].isdigit():
                exp.append((parts[0], (int(parts[1]) - t0) / 1000.0))
    return exp


# ── 실행 ────────────────────────────────────────────────
def detect(movie, crop, pic_th, pix_th, min_d, t_from, t_to):
    vf = []
    if crop:
        vf.append(f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}")
    vf += [f"scale={ANALYZE_W}:-2", "format=gray", f"blackdetect=d={min_d}:pic_th={pic_th}:pix_th={pix_th}"]
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    if t_from:
        cmd += ["-ss", str(t_from)]
    if t_to:
        cmd += ["-to", str(t_to)]
    cmd += ["-copyts", "-i", movie, "-map", "0:v:0", "-vf", ",".join(vf), "-an", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(r.stderr[-2000:])
    return parse_black(r.stderr)


def main():
    ap = argparse.ArgumentParser(description="녹화본에서 동기화 마커(검은 화면) 찾기")
    ap.add_argument("movie")
    ap.add_argument("--label-count", type=int)
    ap.add_argument("--crop", help="x,y,w,h (원본 픽셀)")
    ap.add_argument("--config", help="shoot.config.json (cropHintPx 사용)")
    ap.add_argument("--take"); ap.add_argument("--dir", default=".")
    ap.add_argument("--from", dest="t_from", type=float); ap.add_argument("--to", dest="t_to", type=float)
    ap.add_argument("--pic-th", type=float, default=PIC_TH); ap.add_argument("--pix-th", type=float, default=PIX_TH)
    ap.add_argument("--min-d", type=float, default=MIN_D); ap.add_argument("--max-d", type=float, default=MAX_D)
    a = ap.parse_args()

    crop = [int(v) for v in a.crop.split(",")] if a.crop else None
    if not crop and a.config:
        crop = json.load(open(a.config, encoding="utf-8")).get("cropHintPx")
    found = [f for f in detect(a.movie, crop, a.pic_th, a.pix_th, a.min_d, a.t_from, a.t_to) if f[2] <= a.max_d]

    print(f"# {a.movie}  crop={crop}  pic_th={a.pic_th} pix_th={a.pix_th}  마커 {len(found)}개")
    print(f"{'#':>3}  {'start':>9}  {'end':>9}  {'dur':>5}")
    for i, (s, e, d) in enumerate(found, 1):
        print(f"{i:>3}  {s:9.3f}  {e:9.3f}  {d:5.2f}")

    if a.take:
        sp = os.path.join(a.dir, "raw", f"{a.take}.start")
        mp = os.path.join(a.dir, "evidence", f"{a.take}_marks.txt")
        if os.path.exists(sp) and os.path.exists(mp):
            exp = read_sync_marks(sp, mp)
            print(f"\n# 로그 SYNC {len(exp)}개 대비 (차이 = 찾은 초 − 로그 초)")
            for lab, t, f in pair_nearest(exp, found):
                diff = f"{f - t:+.3f}s" if f is not None else "(못 찾음)"
                print(f"  {lab:<14} 로그 {t:9.3f}  찾음 {f if f is None else round(f, 3)!s:>9}  {diff}")
        else:
            print(f"경고: {sp} 또는 {mp} 없음", file=sys.stderr)

    if a.label_count is not None and len(found) != a.label_count:
        print(f"실패: 마커 {len(found)}개 ≠ 기대 {a.label_count}개 (--crop, --pic-th 조정)", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
