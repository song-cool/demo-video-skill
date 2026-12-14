#!/usr/bin/env python3
"""녹화 원본(VFR)에서 1배속 컷을 잘라 30fps 고정 MP4 로 만든다 (Remotion·다른 편집기용 재료).

사용 (SE=~/.claude/skills/demo-video/scripts/edit):
  python3 $SE/make_cuts.py cuts.json [--dry-run]

설정 파일 (JSON, 또는 주석을 쓸 수 있는 Python 리터럴):
  [ {"name": "s1_send_1x", "src": "raw/take1.mov", "a": 3.0, "b": 28.0, "desc": "요청 타이핑 → 전송"} , … ]
  또는 { "fps": 30, "out_dir": "cuts", "scale": [1920, 1080], "crop": [x,y,w,h], "cuts": [ … ] }
  - 경로는 설정 파일 위치 기준. name 에 확장자가 없으면 .mp4.
  - scale 을 안 주면 원본 해상도 그대로 (예: 3840×2160). crop 은 원본 픽셀 기준, 컷별 "crop" 으로 덮어쓰기 가능.
- VFR 안전: 입력 시크(-ss)는 VFR 길이를 틀리게 하므로 쓰지 않고
  trim → setpts=PTS-STARTPTS → fps → tpad(끝 프레임 복제) → trim=end_frame 필터 경로로 자른다.
- 이미 있는 파일은 건너뛴다 (덮어쓰지 않음). 다시 만들려면 이름을 바꾼다 (_v2 등).
- 출력: libx264 slow crf 12, yuv420p, bt709 태그, +faststart, 무음. 표준 라이브러리만 사용.
"""
import argparse
import ast
import json
import math
import os
import subprocess
import sys

# ── 설정값 (기본) ───────────────────────────────────────
FPS = 30
CRF = 12
PRESET = "slow"
OUT_DIR = "cuts"


# ── 순수 함수 ───────────────────────────────────────────
def dur_str(a, b):
    return f"{b - a:.3f}"


def expected_frames(a, b, fps):
    return int(math.ceil(float(dur_str(a, b)) * fps - 1e-6))


def cut_filter(a, b, fps, crop=None, scale=None):
    d = dur_str(a, b)
    chain = [f"trim=start={a}:end={b}"]
    if crop:
        chain.append(f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}")
    chain += ["setpts=PTS-STARTPTS", f"fps={fps}", f"tpad=stop_mode=clone:stop_duration={d}", f"trim=end_frame={expected_frames(a, b, fps)}"]
    if scale:
        chain += [f"scale={scale[0]}:{scale[1]}:flags=lanczos", "setsar=1"]
    chain += ["format=yuv420p", "settb=AVTB"]
    return "[0:v]" + ",".join(chain) + "[o]"


def load(path):
    txt = open(path, encoding="utf-8").read()
    try:
        cfg = json.loads(txt)
    except json.JSONDecodeError:
        cfg = ast.literal_eval(txt)
    if isinstance(cfg, list):
        cfg = {"cuts": cfg}
    base = os.path.dirname(os.path.abspath(path))
    rel = lambda p: p if os.path.isabs(p) else os.path.join(base, os.path.expanduser(p))
    cfg.setdefault("fps", FPS)
    cfg["out_dir"] = rel(cfg.get("out_dir", OUT_DIR))
    for c in cfg["cuts"]:
        c["src"] = rel(c["src"])
        c["a"], c["b"] = float(c["a"]), float(c["b"])
        if not c["name"].lower().endswith((".mp4", ".mov")):
            c["name"] += ".mp4"
    return cfg


def main():
    ap = argparse.ArgumentParser(description="VFR 원본 → 1배속 30fps 컷")
    ap.add_argument("config")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = load(a.config)
    fps = cfg["fps"]
    os.makedirs(cfg["out_dir"], exist_ok=True)
    for c in cfg["cuts"]:
        out = os.path.join(cfg["out_dir"], c["name"])
        n = expected_frames(c["a"], c["b"], fps)
        head = f"[cut] {c['name']}  {os.path.basename(c['src'])} {c['a']}–{c['b']}s → {n} 프레임"
        if os.path.exists(out):
            print("skip (있음)", c["name"])
            continue
        if not os.path.exists(c["src"]):
            sys.exit(f"원본 없음: {c['src']}")
        print(head + (f"  ({c['desc']})" if c.get("desc") else ""))
        fc = cut_filter(c["a"], c["b"], fps, c.get("crop", cfg.get("crop")), c.get("scale", cfg.get("scale")))
        if a.dry_run:
            print("  " + fc)
            continue
        cmd = ["ffmpeg", "-v", "error", "-n", "-i", c["src"], "-filter_complex", fc, "-map", "[o]", "-an",
               "-c:v", "libx264", "-crf", str(cfg.get("crf", CRF)), "-preset", cfg.get("preset", PRESET),
               "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
               "-movflags", "+faststart", out]
        subprocess.run(cmd, check=True)
        print("  →", out)


if __name__ == "__main__":
    main()
