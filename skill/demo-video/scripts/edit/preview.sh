#!/bin/zsh
# preview.sh: 휴대폰 확인용 720p 미리보기 (원격에서 열어 보는 용도. 납품본 아님)
#
# 사용 (SE=~/.claude/skills/demo-video/scripts/edit):
#   zsh $SE/preview.sh <in.mp4> [out.mp4]
#
# - 짧은 변을 720 으로 줄인다 (16:9 는 1280x720, 9:16 은 720x1280). 원본이 더 작으면 키우지 않는다.
# - libx264 crf 27, AAC 128k (오디오가 있을 때), yuv420p, +faststart.
# - 기본 출력: <in>_preview720.mp4. 이미 있으면 _v2, _v3 … 를 붙인다 (덮어쓰지 않음). out 을 줘도 같은 규칙.
# - 끝나면 크기를 출력하고 30MB 를 넘으면 경고한다 (원격에서 안 열릴 수 있음 → crf 를 올리거나 구간을 나눈다).
# 필요: ffmpeg, ffprobe

# ── 설정값 ──────────────────────────────────────────────
SHORT_SIDE=720
CRF=27
PRESET=medium
AUDIO_BITRATE=128k
MAX_MB=30

die() { print -u2 -- "오류: $*"; exit 2; }

IN=${1:-}
[[ -z ${IN} ]] && { sed -n '2,11p' ${0}; exit 2; }
[[ -f ${IN} ]] || die "파일 없음: ${IN}"
OUT=${2:-${IN:r}_preview720.mp4}

# ── 출력 이름 (덮어쓰지 않음) ───────────────────────────
if [[ -e ${OUT} ]]; then
  base=${OUT:r}; ext=${OUT:e}; v=2
  while [[ -e ${base}_v${v}.${ext} ]]; do (( v++ )); done
  OUT=${base}_v${v}.${ext}
fi

# ── 크기 계산 (짧은 변 720, 짝수, 키우지 않음) ──────────
WH=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x ${IN}) || die "ffprobe 실패: ${IN}"
W=${WH%%x*}; H=${WH##*x}
[[ ${W} == <-> && ${H} == <-> ]] || die "영상 스트림 없음: ${IN}"
if (( W >= H )); then
  (( H > SHORT_SIDE )) && SCALE="scale=-2:${SHORT_SIDE}:flags=lanczos" || SCALE="scale=trunc(iw/2)*2:trunc(ih/2)*2"
else
  (( W > SHORT_SIDE )) && SCALE="scale=${SHORT_SIDE}:-2:flags=lanczos" || SCALE="scale=trunc(iw/2)*2:trunc(ih/2)*2"
fi

# ── 인코딩 ──────────────────────────────────────────────
ffmpeg -v error -n -i ${IN} -map 0:v:0 -map '0:a:0?' -vf "${SCALE},format=yuv420p" \
  -c:v libx264 -preset ${PRESET} -crf ${CRF} -pix_fmt yuv420p \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
  -c:a aac -b:a ${AUDIO_BITRATE} -movflags +faststart ${OUT} || die "ffmpeg 실패"

# ── 결과 ────────────────────────────────────────────────
BYTES=$(stat -f %z ${OUT})
MB=$(( BYTES / 1048576.0 ))
DIM=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x ${OUT})
printf "미리보기: %s (%s, %.1f MB)\n" ${OUT} ${DIM} ${MB}
if (( MB > MAX_MB )); then
  print -u2 -- "경고: ${MAX_MB}MB 를 넘음 → 원격에서 안 열릴 수 있다. CRF 를 올리거나(예: 30) 구간을 나눈다"
fi
