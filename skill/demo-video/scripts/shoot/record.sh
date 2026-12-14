#!/bin/zsh
# record.sh: 녹화 시작/정지, 무대 스틸 (macOS screencapture)
#
# 사용 (SH=~/.claude/skills/demo-video/scripts/shoot):
#   $SH/record.sh start <take> [--config shoot.config.json] [--dir .] [--mode window|region] [--region X,Y,W,H]
#   $SH/record.sh stop  <take> [--dir .]
#   $SH/record.sh snap  <name> [--config shoot.config.json] [--dir .] [--mode window|region] [--region X,Y,W,H]
#
# - 녹화 방식 (config 의 mode. --mode 로 덮어쓴다. --region 을 주면 region):
#   window (기본): Aside 창 하나만 창 번호로 녹화한다 (screencapture -l, 그림자 뺌 -o).
#                  다른 앱 창에 가려져도 그 창 내용이 찍히고 Aside 를 앞으로 올리지 않는다
#                  → 사용자는 녹화 중에도 다른 일을 할 수 있다.
#                  창이 최소화·다른 데스크톱(Space)·닫힘이 되면 화면이 멈춘 채 녹화된다
#                  → 감시 기록(<take>.watch)을 stop 이 구간으로 알려 준다.
#   region       : 화면 좌표 영역을 녹화한다 (예전 방식). 그 위에 다른 창이 있으면 그 창이 찍히므로
#                  Aside 를 맨 앞으로 올린다 (NO_ACTIVATE=1 이면 생략). 여러 창을 한 화면에 찍을 때만 쓴다.
#   config 를 안 주면 <dir>/shoot.config.json → ./shoot.config.json 순으로 찾는다 (window.sh config 가 만든다).
# - start: <dir>/raw/<take>.mov 녹화 시작. <take>.pid, <take>.start(epoch ms), <take>.mode 를 쓴다.
#          같은 이름이 있으면 멈추고 다음 이름을 제안한다 (덮어쓰지 않음).
#          .start 는 screencapture 를 띄운 시각이다. 실제 첫 프레임은 조금 늦을 수 있다 (stop 이 참고값을 보여준다).
# - stop : SIGINT 로 끝내고 파일이 다 써질 때까지 기다린 뒤 길이·크기·해상도·프레임 수를 보여준다. .stop, .json 기록.
#          window 방식이면 창이 안 보였던 구간·위치가 바뀐 시점을 경고한다.
# - snap : <dir>/shots/<name>.png 스틸 (있으면 _v2, _v3 …).
# - 녹화본은 VFR (화면이 바뀔 때만 프레임, 최대 60fps). DPR 2 화면에서는 포인트×2 픽셀로 녹화된다.
#   영상은 긴 변이 4096px 을 넘으면 같은 비율로 줄어든다 (스틸 PNG 는 원래 크기).
# - 처음 쓰면 macOS 가 "화면 기록" 권한을 묻는다. 터미널(또는 실행하는 앱)에 권한을 줘야 한다.

# ── 설정값 ──────────────────────────────────────────────
STOP_WAIT_S=60        # 정지 후 프로세스가 끝날 때까지 기다리는 최대 시간
FINALIZE_WAIT_S=20    # 파일이 ffprobe 로 읽힐 때까지 기다리는 최대 시간
START_CHECK_S=1.0     # 시작 직후 프로세스가 살아 있는지 확인하기까지
WATCH_INTERVAL_S=0.1  # window 방식: 창 상태(최소화·다른 Space·닫힘·이동)와 사용자 마우스 위치 확인 간격

SELF_DIR=${0:A:h}

die() { print -u2 -- "오류: $*"; exit 1; }
now_ms() { python3 -c 'import time;print(int(time.time()*1000))'; }

# ── 인자 ────────────────────────────────────────────────
CMD=${1:-}; NAME=${2:-}
[[ -z ${CMD} || -z ${NAME} ]] && { sed -n '2,27p' ${0}; exit 2; }
shift 2
DIR=. ; CONFIG= ; REGION= ; MODE=
while (( $# > 0 )); do
  case ${1} in
    --dir) DIR=${2}; shift 2 ;;
    --config) CONFIG=${2}; shift 2 ;;
    --region) REGION=${2}; shift 2 ;;
    --mode) MODE=${2}; shift 2 ;;
    *) die "모르는 옵션: ${1}" ;;
  esac
done
RAW=${DIR}/raw; SHOTS=${DIR}/shots

# config 파일 경로
find_config() {
  local cfg=${CONFIG}
  if [[ -z ${cfg} ]]; then
    if [[ -f ${DIR}/shoot.config.json ]]; then cfg=${DIR}/shoot.config.json
    elif [[ -f ./shoot.config.json ]]; then cfg=./shoot.config.json
    else die "config 없음: --config 로 주거나 window.sh config 로 만드세요 (또는 --region X,Y,W,H)"; fi
  fi
  [[ -f ${cfg} ]] || die "config 없음: ${cfg}"
  print -- ${cfg}
}

# 녹화 방식: --region > --mode > config 의 mode > window
resolve_mode() {
  [[ -n ${REGION} ]] && { print -- region; return; }
  if [[ -n ${MODE} ]]; then
    [[ ${MODE} == window || ${MODE} == region ]] || die "--mode 는 window 또는 region"
    print -- ${MODE}; return
  fi
  local cfg; cfg=$(find_config) || exit 1
  python3 -c 'import json,sys;print(json.load(open(sys.argv[1],encoding="utf-8")).get("mode") or "window")' ${cfg}
}

# 창 번호 (window 방식). config 의 cgWindowId 가 없어졌으면 같은 위치·크기의 창을 다시 찾는다.
resolve_window() {
  local cfg; cfg=$(find_config) || exit 1
  python3 ${SELF_DIR}/cgwin.py resolve --config ${cfg}
}

# config 에서 region 읽기 → "x,y,w,h"
resolve_region() {
  [[ -n ${REGION} ]] && { print -- ${REGION}; return; }
  local cfg; cfg=$(find_config) || exit 1
  python3 - ${cfg} <<'PY'
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8"))
r = c.get("region")
if not r or len(r) != 4:
    sys.exit("config 에 region 이 없음")
if c.get("screen") is None:
    print("경고: config 기준으로 이 영역은 어느 화면과도 겹치지 않음 → 검은 화면이 녹화되거나 실패할 수 있음", file=sys.stderr)
print(",".join(str(int(round(v))) for v in r))
PY
}

# 다음 빈 테이크 이름 제안: take1 → take2, test → test2
suggest_take() {
  python3 - ${RAW} ${1} <<'PY'
import os, re, sys
raw, t = sys.argv[1], sys.argv[2]
m = re.match(r"^(.*?)(\d+)$", t)
base, n = (m.group(1), int(m.group(2))) if m else (t, 1)
while True:
    n += 1
    c = f"{base}{n}"
    if not os.path.exists(os.path.join(raw, c + ".mov")):
        print(c); break
PY
}

probe() {
  ffprobe -v error -select_streams v:0 \
    -show_entries stream=width,height,nb_frames,avg_frame_rate -show_entries format=duration,size \
    -of json ${1}
}

case ${CMD} in
  start)
    mkdir -p ${RAW} || die "폴더를 만들 수 없음: ${RAW}"
    MOV=${RAW}/${NAME}.mov
    if [[ -e ${MOV} ]]; then
      die "이미 있음: ${MOV} → 다른 테이크 이름을 쓰세요 (예: $(suggest_take ${NAME}))"
    fi
    if [[ -f ${RAW}/${NAME}.pid ]] && kill -0 $(<${RAW}/${NAME}.pid) 2>/dev/null; then
      die "이미 녹화 중: pid $(<${RAW}/${NAME}.pid)"
    fi
    M=$(resolve_mode) || exit 1
    if [[ ${M} == window ]]; then
      WID=$(resolve_window) || exit 1
      # 창 번호로 녹화: 가려져도 그 창만 찍힌다. Aside 를 앞으로 올리지 않는다.
      nohup screencapture -x -o -v -l ${WID} ${MOV} >/dev/null 2>&1 &!
      PID=$!
      T0=$(now_ms)
      TARGET="window=${WID}"
    else
      R=$(resolve_region) || exit 1
      # 녹화 영역은 화면 좌표라, Aside 위에 다른 앱 창이 있으면 그 창이 찍힌다 → Aside 를 맨 앞으로 (NO_ACTIVATE=1 이면 생략)
      if [[ -z ${NO_ACTIVATE:-} ]]; then osascript -e 'tell application "Aside" to activate' >/dev/null 2>&1; sleep 0.5; fi
      nohup screencapture -x -v -R ${R} ${MOV} >/dev/null 2>&1 &!
      PID=$!
      T0=$(now_ms)
      TARGET="region=${R}"
    fi
    print -- ${PID} > ${RAW}/${NAME}.pid
    print -- ${T0} > ${RAW}/${NAME}.start
    print -- ${M} > ${RAW}/${NAME}.mode
    sleep ${START_CHECK_S}
    if ! kill -0 ${PID} 2>/dev/null; then
      rm -f ${RAW}/${NAME}.pid
      die "screencapture 가 바로 끝남 (화면 기록 권한 또는 ${TARGET} 확인)"
    fi
    if [[ ${M} == window ]]; then
      # 녹화 중 창 상태 감시 (최소화·다른 Space·닫힘이면 화면이 멈춘다)
      nohup python3 ${SELF_DIR}/cgwin.py watch ${WID} ${RAW}/${NAME}.watch --interval ${WATCH_INTERVAL_S} >/dev/null 2>&1 &!
      print -- $! > ${RAW}/${NAME}.wpid
    fi
    print -- "REC START ${NAME} pid=${PID} start=${T0} ${TARGET}"
    print -- "→ 마크: aside repl ... 2>&1 | command grep -E 'MARK|SYNC|rror' | tee -a ${DIR}/evidence/${NAME}_marks.txt"
    ;;

  stop)
    PIDF=${RAW}/${NAME}.pid; MOV=${RAW}/${NAME}.mov
    [[ -f ${PIDF} ]] || die "pid 파일 없음: ${PIDF} (녹화 중이 아님?)"
    PID=$(<${PIDF})
    T1=$(now_ms)
    kill -INT ${PID} 2>/dev/null || print -u2 -- "경고: pid ${PID} 가 이미 끝나 있음"
    if [[ -f ${RAW}/${NAME}.wpid ]]; then kill $(<${RAW}/${NAME}.wpid) 2>/dev/null; rm -f ${RAW}/${NAME}.wpid; fi
    # 자식 프로세스가 아니라 wait 이 안 된다 → kill -0 으로 끝날 때까지 확인
    for i in {1..$(( STOP_WAIT_S * 4 ))}; do
      kill -0 ${PID} 2>/dev/null || break
      sleep 0.25
    done
    kill -0 ${PID} 2>/dev/null && die "screencapture(pid ${PID}) 가 ${STOP_WAIT_S}s 안에 끝나지 않음"
    OK=0
    for i in {1..$(( FINALIZE_WAIT_S * 2 ))}; do
      if [[ -s ${MOV} ]] && ffprobe -v error -show_entries format=duration -of csv=p=0 ${MOV} >/dev/null 2>&1; then OK=1; break; fi
      sleep 0.5
    done
    (( OK )) || die "녹화 파일을 읽을 수 없음: ${MOV}"
    print -- ${T1} > ${RAW}/${NAME}.stop
    rm -f ${PIDF}
    PJ=$(probe ${MOV})
    python3 - ${MOV} ${RAW}/${NAME}.start ${T1} ${RAW}/${NAME}.json ${PJ} <<'PY'
import json, os, sys
mov, startp, t1, metap = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
d = json.loads(sys.argv[5])   # heredoc 이 stdin 을 쓰므로 ffprobe 결과는 인자로 받는다
st = (d.get("streams") or [{}])[0]; fm = d.get("format", {})
dur = float(fm.get("duration", 0)); size = int(fm.get("size", 0))
t0 = int(open(startp).read().strip()) if os.path.exists(startp) else None
wall = (t1 - t0) / 1000 if t0 else None
lag = (wall - dur) if wall is not None else None
num, den = (st.get("avg_frame_rate") or "0/1").split("/")
fps = float(num) / float(den) if float(den) else 0
print(f"REC STOP {os.path.basename(mov)}  duration={dur:.2f}s  size={size/1e6:.1f}MB  "
      f"{st.get('width')}x{st.get('height')}  frames={st.get('nb_frames')}  avg_fps={fps:.1f} (VFR)")
if lag is not None:
    print(f"  start→stop {wall:.2f}s, 녹화 길이와 차이 {lag:+.2f}s "
          f"(시작 지연 + 정지 지연 + 끝의 멈춘 화면이 섞인 참고값. 마크 보정값으로 쓰지 말 것. 정확한 정렬은 sync.js 마커로)")
meta = {"file": mov, "startEpochMs": t0, "stopEpochMs": t1, "duration": dur, "size": size,
        "width": st.get("width"), "height": st.get("height"), "frames": st.get("nb_frames"), "startLagEstS": lag}
if not os.path.exists(metap):
    json.dump(meta, open(metap, "w"), indent=2)
PY
    if [[ -f ${RAW}/${NAME}.watch ]]; then
      python3 - ${RAW}/${NAME}.watch ${RAW}/${NAME}.start ${T1} <<'PY'
import sys
watch, startp, t1 = sys.argv[1], sys.argv[2], int(sys.argv[3])
t0 = int(open(startp).read().strip())
rows, mouse = [], []
for ln in open(watch, encoding="utf-8").read().splitlines():
    p = ln.split(" ", 2)
    if len(p) < 2:
        continue
    if p[1] == "MOUSE":
        mouse.append((int(p[0]), p[2].strip() == "1"))
    else:
        rows.append((int(p[0]), p[1], p[2] if len(p) > 2 else ""))
bad, first_rect = [], None
for i, (t, st, rest) in enumerate(rows):
    end = rows[i + 1][0] if i + 1 < len(rows) else t1
    if st == "on":
        if first_rect is None:
            first_rect = rest
        elif rest != first_rect:
            print(f"  경고: {max(0, (t - t0) / 1000):.1f}s 에 창 위치·크기가 바뀜 ({first_rect} → {rest}). 크기가 바뀌었으면 화면 구도가 달라졌다")
            first_rect = rest
    else:
        a_s, b_s = max(0, (t - t0) / 1000), (end - t0) / 1000
        if bad and bad[-1][2] == st and abs(bad[-1][1] - a_s) < 0.01:   # 이어진 같은 상태 (최소화 중 위치만 바뀜 등)
            bad[-1] = (bad[-1][0], b_s, st)
        else:
            bad.append((a_s, b_s, st))
why = {"OFF": "최소화·다른 데스크톱(Space)·숨김", "GONE": "창이 닫힘", "ERR": "창 목록을 못 읽음"}
for a, b, st in bad:
    print(f"  경고: 녹화 {a:.1f}s ~ {b:.1f}s 동안 창이 안 보였음 ({why.get(st, st)}) → 이 구간은 화면이 멈춰 있다. 다시 찍거나 편집에서 쓰지 말 것")
if not bad:
    print("  창 감시: 녹화 내내 창이 보이는 상태였음 (다른 앱에 가려진 것은 괜찮다)")
# 사용자의 실제 마우스가 "보이는" 녹화 창 위에 있던 구간: 그 커서가 녹화되고 페이지가 호버에 반응한다 (가상 커서와 별개)
over = []
for i, (t, on) in enumerate(mouse):
    if on:
        end = mouse[i + 1][0] if i + 1 < len(mouse) else t1
        a_s, b_s = max(0, (t - t0) / 1000), (end - t0) / 1000
        if over and a_s - over[-1][1] < 1.0:   # 1초 안으로 이어지면 한 구간으로
            over[-1] = (over[-1][0], b_s)
        else:
            over.append((a_s, b_s))
for a, b in over:
    print(f"  경고: 녹화 {a:.1f}s ~ {b:.1f}s 동안 사용자 마우스가 보이는 녹화 창 위에 있었음 → 실제 커서가 찍히고 호버가 반응했을 수 있다. 그 구간을 확인할 것")
if mouse and not over:
    print("  마우스 감시: 사용자 마우스가 보이는 녹화 창 위에 온 적 없음")
PY
    fi
    ;;

  snap)
    mkdir -p ${SHOTS} || die "폴더를 만들 수 없음: ${SHOTS}"
    M=$(resolve_mode) || exit 1
    OUT=${SHOTS}/${NAME}.png
    if [[ -e ${OUT} ]]; then
      v=2; while [[ -e ${SHOTS}/${NAME}_v${v}.png ]]; do (( v++ )); done
      OUT=${SHOTS}/${NAME}_v${v}.png
    fi
    if [[ ${M} == window ]]; then
      WID=$(resolve_window) || exit 1
      screencapture -x -o -l ${WID} ${OUT} || die "screencapture 실패 (화면 기록 권한 확인)"
      TARGET="window=${WID}"
    else
      R=$(resolve_region) || exit 1
      screencapture -x -R ${R} ${OUT} || die "screencapture 실패 (화면 기록 권한 확인)"
      TARGET="region=${R}"
    fi
    W=$(sips -g pixelWidth ${OUT} 2>/dev/null | awk '/pixelWidth/{print $2}')
    H=$(sips -g pixelHeight ${OUT} 2>/dev/null | awk '/pixelHeight/{print $2}')
    print -- "SNAP ${OUT} ${W}x${H} ${TARGET}"
    ;;

  *)
    die "모르는 명령: ${CMD} (start | stop | snap)"
    ;;
esac
