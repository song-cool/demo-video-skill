#!/usr/bin/env python3
"""녹화 원본의 MARK 시각을 "원본 몇 초"로 바꿔 보여주고, 마크 지점 스틸을 뽑는다.

사용 (SH=~/.claude/skills/demo-video/scripts/shoot):
  python3 $SH/marks.py <take> [--dir 작업폴더] [--filter 정규식]
  python3 $SH/marks.py <take> --frames shots/<take> [--offset -0.3]

- 읽는 파일: <dir>/raw/<take>.start (녹화 시작 epoch ms, record.sh 가 씀)
            <dir>/evidence/<take>_marks.txt (장면 스크립트가 찍은 `MARK <LABEL> <epochMs>` 줄)
  `SYNC <LABEL> <epochMs>` 줄(sync.js)도 같이 읽는다.
- 라벨에는 공백·슬래시가 들어갈 수 있다 (예: `MARK CLICK /^적용$/ 1791906232389`) → 마지막 토큰을 시각으로 본다.
- --frames: 마크마다 원본 <dir>/raw/<take>.mov 에서 PNG 한 장 (스틸은 입력 시크로 충분).
  상대 경로는 현재 폴더 기준. 같은 이름이 있으면 _v2, _v3 … 로 새로 만든다 (덮어쓰지 않음).
- 표준 라이브러리만 쓴다 (시스템 python3 로 바로 실행). ffmpeg/ffprobe 필요.
"""
import argparse
import os
import re
import subprocess
import sys

# ── 설정값 ──────────────────────────────────────────────
MARK_PREFIXES = ("MARK", "SYNC")   # 읽을 줄 머리말
DEFAULT_OFFSET = 0.0               # 스틸 추출 시 마크 시각에 더할 초 (예: -0.3 → 클릭 직전)


# ── 순수 함수 ───────────────────────────────────────────
def parse_mark_line(line):
    """'MARK LABEL WITH SPACES 1791906232389' → ('MARK', 'LABEL WITH SPACES', 1791906232389). 아니면 None."""
    s = line.strip()
    # aside repl 출력에 섞이는 ANSI 색 코드 제거
    s = re.sub(r"\x1b\[[0-9;]*m", "", s)
    for kind in MARK_PREFIXES:
        if s.startswith(kind + " "):
            rest = s[len(kind) + 1:].strip()
            parts = rest.rsplit(None, 1)
            if len(parts) != 2 or not parts[1].isdigit():
                return None
            return kind, parts[0], int(parts[1])
    return None


def safe_name(label, maxlen=40):
    """파일 이름에 쓸 수 있게 라벨 정리 (한글 유지, 기호는 _)."""
    s = re.sub(r"[^0-9A-Za-z가-힣ㄱ-ㅎㅏ-ㅣ._-]+", "_", label).strip("_")
    return (s or "mark")[:maxlen]


def fmt_mmss(sec):
    sign = "-" if sec < 0 else ""
    sec = abs(sec)
    return f"{sign}{int(sec // 60):d}:{sec % 60:06.3f}"


def next_free(path):
    """path 가 있으면 stem_v2.ext, _v3 … 중 비어 있는 이름."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    v = 2
    while os.path.exists(f"{stem}_v{v}{ext}"):
        v += 1
    return f"{stem}_v{v}{ext}"


# ── 입출력 ──────────────────────────────────────────────
def read_start(path):
    with open(path, encoding="utf-8") as f:
        txt = f.read().strip()
    m = re.search(r"\d{12,}", txt)
    if not m:
        sys.exit(f"시작 시각을 읽을 수 없음: {path}")
    return int(m.group(0))


def read_marks(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            r = parse_mark_line(ln)
            if r:
                out.append(r)
    return out


def probe_duration(mov):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mov],
                           capture_output=True, text=True, check=True)
        return float(r.stdout.strip())
    except Exception:
        return None


def extract_still(mov, t, out_png):
    cmd = ["ffmpeg", "-v", "error", "-n", "-ss", f"{t:.3f}", "-i", mov, "-frames:v", "1", out_png]
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser(description="MARK 시각 → 원본 초 오프셋 표 / 마크 지점 스틸")
    ap.add_argument("take")
    ap.add_argument("--dir", default=".", help="작업 폴더 (raw/, evidence/ 가 있는 곳). 기본: 현재 폴더")
    ap.add_argument("--marks", help="마크 파일 직접 지정 (기본: <dir>/evidence/<take>_marks.txt)")
    ap.add_argument("--filter", help="라벨 정규식으로 거르기")
    ap.add_argument("--frames", metavar="OUT_DIR", help="마크마다 스틸 PNG 를 이 폴더에 저장")
    ap.add_argument("--offset", type=float, default=DEFAULT_OFFSET, help="스틸 시각 보정(초). 예: -0.3")
    a = ap.parse_args()

    start_p = os.path.join(a.dir, "raw", f"{a.take}.start")
    marks_p = a.marks or os.path.join(a.dir, "evidence", f"{a.take}_marks.txt")
    mov = os.path.join(a.dir, "raw", f"{a.take}.mov")
    for p in (start_p, marks_p):
        if not os.path.exists(p):
            sys.exit(f"파일 없음: {p}")

    t0 = read_start(start_p)
    marks = read_marks(marks_p)
    if a.filter:
        rx = re.compile(a.filter)
        marks = [m for m in marks if rx.search(m[1])]
    dur = probe_duration(mov) if os.path.exists(mov) else None

    print(f"# take={a.take}  start={t0}  marks={len(marks)}" + (f"  raw={dur:.1f}s" if dur else "  raw=(없음)"))
    print(f"{'#':>3}  {'sec':>9}  {'mm:ss':>9}  LABEL")
    rows = []
    for i, (kind, label, ep) in enumerate(marks, 1):
        sec = (ep - t0) / 1000.0
        flag = ""
        if sec < 0:
            flag = "  (녹화 시작 전)"
        elif dur is not None and sec > dur:
            flag = "  (녹화 끝 이후)"
        tag = "" if kind == "MARK" else f"[{kind}] "
        print(f"{i:>3}  {sec:9.3f}  {fmt_mmss(sec):>9}  {tag}{label}{flag}")
        rows.append((i, kind, label, sec))

    if a.frames:
        if not os.path.exists(mov):
            sys.exit(f"원본 없음: {mov}")
        os.makedirs(a.frames, exist_ok=True)
        n = 0
        for i, kind, label, sec in rows:
            t = sec + a.offset
            if t < 0 or (dur is not None and t > dur):
                print(f"skip #{i} {label}: 범위 밖 ({t:.2f}s)")
                continue
            if dur is not None:
                t = min(t, max(0.0, dur - 0.05))
            out = next_free(os.path.join(a.frames, f"{a.take}_{i:02d}_{safe_name(label)}_{t:.1f}s.png"))
            extract_still(mov, t, out)
            n += 1
        print(f"스틸 {n}장 → {os.path.abspath(a.frames)}")


if __name__ == "__main__":
    main()
