#!/bin/zsh
# check.sh: 납품 전 영상 검사 (스트림·정확한 프레임 수·길이·해상도·검은 화면·음량)
#
# 사용 (SE=~/.claude/skills/demo-video/scripts/edit):
#   $SE/check.sh <video> [--expect-frames N] [--expect-size WxH] [--audio yes|no] [--strict]
#
# 실패(종료 코드 1): 파일 없음/읽기 실패, 영상 스트림이 1개가 아님, 프레임 수 불일치, 해상도 불일치,
#                    --audio 기대와 오디오 스트림 유무가 다름
# 경고(--strict 면 실패로): 검은 구간(blackdetect d=0.3 pix_th=0.05) 1건 이상,
#                    오디오 음량이 −16±1 LUFS 밖, 최대 true peak > −1 dBTP
# 필요: ffmpeg, ffprobe, python3 (표준 라이브러리)

# ── 설정값 ──────────────────────────────────────────────
BLACK_D=0.3          # 검은 화면으로 볼 최소 길이(초)
BLACK_PIX_TH=0.05    # 픽셀이 "검다"고 볼 밝기 기준
TARGET_LUFS=-16
LUFS_TOL=1
MAX_TP=-1

die() { print -u2 -- "오류: $*"; exit 2; }

V=${1:-}
[[ -z ${V} ]] && { sed -n '2,12p' ${0}; exit 2; }
shift
EXPECT_FRAMES= ; EXPECT_SIZE= ; AUDIO= ; STRICT=0
while (( $# > 0 )); do
  case ${1} in
    --expect-frames) EXPECT_FRAMES=${2}; shift 2 ;;
    --expect-size) EXPECT_SIZE=${2}; shift 2 ;;
    --audio) AUDIO=${2}; shift 2 ;;
    --strict) STRICT=1; shift ;;
    *) die "모르는 옵션: ${1}" ;;
  esac
done
[[ -f ${V} ]] || die "파일 없음: ${V}"
[[ -n ${AUDIO} && ${AUDIO} != yes && ${AUDIO} != no ]] && die "--audio 는 yes 또는 no"

# ── 측정 (ffprobe / ffmpeg) ─────────────────────────────
STREAMS=$(ffprobe -v error -show_entries stream=index,codec_type,codec_name,width,height,avg_frame_rate,pix_fmt \
  -show_entries format=duration,size -of json ${V}) || die "ffprobe 실패: ${V}"
FRAMES=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 ${V})
BLACK_LOG=$(ffmpeg -hide_banner -nostats -i ${V} -map 0:v:0 -vf blackdetect=d=${BLACK_D}:pix_th=${BLACK_PIX_TH} \
  -an -f null - 2>&1 | command grep -E 'black_start' )
HAS_AUDIO=$(print -r -- ${STREAMS} | python3 -c 'import json,sys;print(sum(1 for s in json.load(sys.stdin)["streams"] if s["codec_type"]=="audio"))')
LOUD_LOG=
if (( HAS_AUDIO > 0 )); then
  LOUD_LOG=$(ffmpeg -hide_banner -nostats -i ${V} -map 0:a:0 -af ebur128=peak=true -f null - 2>&1 \
    | sed -n '/Summary:/,$p')
fi

# ── 판정 (python) ───────────────────────────────────────
python3 - ${V} "${STREAMS}" "${FRAMES}" "${BLACK_LOG}" "${LOUD_LOG}" "${EXPECT_FRAMES}" "${EXPECT_SIZE}" "${AUDIO}" ${STRICT} \
  ${TARGET_LUFS} ${LUFS_TOL} ${MAX_TP} <<'PY'
import json, re, sys
(v, streams, frames, black, loud, exp_frames, exp_size, audio, strict,
 target, tol, max_tp) = sys.argv[1:13]
strict = strict == "1"; target, tol, max_tp = float(target), float(tol), float(max_tp)
d = json.loads(streams)
vs = [s for s in d["streams"] if s["codec_type"] == "video"]
aus = [s for s in d["streams"] if s["codec_type"] == "audio"]
dur = float(d.get("format", {}).get("duration", 0) or 0)
fail, warn, info = [], [], []

info.append(f"스트림: 영상 {len(vs)} · 오디오 {len(aus)}")
if len(vs) != 1:
    fail.append(f"영상 스트림이 {len(vs)}개 (1개여야 함)")
if vs:
    s = vs[0]
    num, den = (s.get("avg_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0
    info.append(f"영상: {s.get('codec_name')} {s['width']}x{s['height']} {s.get('pix_fmt')} {fps:.3f}fps")
    if exp_size:
        ew, eh = (int(x) for x in exp_size.lower().split("x"))
        if (s["width"], s["height"]) != (ew, eh):
            fail.append(f"해상도 {s['width']}x{s['height']} ≠ 기대 {exp_size}")
n = int(frames) if frames.strip().isdigit() else None
info.append(f"길이: {dur:.3f}s · 프레임(실측): {n}")
if exp_frames:
    if n != int(exp_frames):
        fail.append(f"프레임 {n} ≠ 기대 {exp_frames} (차이 {None if n is None else n - int(exp_frames)})")
blacks = re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)", black)
info.append(f"검은 구간: {len(blacks)}건" + "".join(f"\n    {float(a):.2f}–{float(b):.2f}s ({float(c):.2f}s)" for a, b, c in blacks))
if blacks:
    warn.append(f"검은 구간 {len(blacks)}건 (d≥0.3s)")
if audio == "yes" and not aus:
    fail.append("오디오 스트림이 없음 (--audio yes)")
if audio == "no" and aus:
    fail.append(f"오디오 스트림이 {len(aus)}개 있음 (--audio no)")
if aus:
    mi = re.search(r"I:\s+(-?[\d.]+|-inf)\s+LUFS", loud)
    mp = re.search(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf)\s+dBFS", loud, re.S)
    lufs = float(mi.group(1)) if mi and mi.group(1) != "-inf" else None
    tp = float(mp.group(1)) if mp and mp.group(1) != "-inf" else None
    info.append(f"음량: {lufs} LUFS (목표 {target:g}±{tol:g}) · true peak {tp} dBTP (최대 {max_tp:g})")
    if lufs is None or abs(lufs - target) > tol:
        warn.append(f"음량 {lufs} LUFS 가 {target:g}±{tol:g} 밖")
    if tp is None or tp > max_tp:
        warn.append(f"true peak {tp} dBTP > {max_tp:g}")

print(f"== check: {v}")
for x in info:
    print("  " + x)
for x in warn:
    print("  경고: " + x)
for x in fail:
    print("  실패: " + x)
bad = fail or (strict and warn)
print("결과: " + ("FAIL" if bad else ("PASS (경고 있음)" if warn else "PASS")))
sys.exit(1 if bad else 0)
PY
