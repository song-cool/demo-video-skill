#!/bin/zsh
# vscreen.sh: 실제 모니터 높이가 모자랄 때만 쓰는 가상 화면 (레티나 2배, macOS 비공개 API CGVirtualDisplay)
#
# 사용 (SH=~/.claude/skills/demo-video/scripts/shoot):
#   $SH/vscreen.sh start         가상 화면 켜기 (1600×2100pt 고정, 레티나). 가장 오른쪽 화면의 오른쪽에 붙는다.
#   $SH/vscreen.sh status        켜져 있는지, 자리·크기
#   $SH/vscreen.sh stop [--force] 끄기. 그 위에 Aside 창이 있으면 멈춘다 (끄면 그 창이 다른 화면으로 튀어나온다)
#   $SH/vscreen.sh pin           (이 Mac 에서 처음 한 번, 사용자 승인 후) 지금 자리를 macOS 디스플레이 배치에 영구 저장
#
# - 언제 쓰나: window.sh new --dry-run 이 "어느 모니터에도 안 들어간다"고 할 때만. 들어가는 실제 모니터가 있으면 쓰지 않는다.
# - 크기는 1600×2100pt 하나로 고정한다. macOS 는 자리를 크기별로 기억해서, 크기를 바꾸면 다시 미러링 깜빡임이 생긴다(실측).
#   녹화 창은 폭·높이 모두 이 화면 안에 들어가야 한다 (넘친 부분은 검게 찍힌다, 실측).
#   창 = 페이지 + 탭 사이드바(약 265pt) + 주소창(약 84pt) → 1080×1920 세로까지 된다. 가로 1920×1080 은 실제 모니터에서.
# - 처음 켤 때 macOS 가 이 화면을 처음 보면 잠깐 주 모니터 자리에 놓는다 → 맥북 화면이 약 4초 미러링된 뒤 돌아온다
#   (READY 줄의 arranged=fixed). pin 으로 자리를 저장해 두면 다음부터는 바로 그 자리에 붙는다 (arranged=remembered,
#   다른 화면·창 영향 없음, 실측). 모니터 구성이 바뀌면(다른 모니터를 꽂는 등) 다시 fixed 가 될 수 있다.
#   pin 은 macOS 설정에 남는 변경이다 → 사용자에게 묻고 한다.
# - 켜는 동안 마우스가 오른쪽 끝을 넘어 가상 화면으로 들어갈 수 있다 (보이지 않는 화면). 끄면 사라진다.
# - 켜는 동안 Aside 가 새 창을 열면 녹화 창이 있는 가상 화면에 열려 사용자 눈에 안 보일 수 있다(실측).
#   stop 이 가상 화면 위 창 목록을 보여 주고 멈춘다 → 녹화 창만 close 로 닫고, 나머지는 stop --force 로 끄면
#   macOS 가 보이는 화면으로 옮긴다. 켜 두는 시간은 촬영하는 동안만으로 짧게.
# - 1080×1920 처럼 큰 창은 레티나 녹화 화소가 많아 약 45fps (1280×720 은 약 55fps, 실측). 프레임 시각은 정확하다.
# - 끄면 macOS 가 화면 구성을 원래대로 되돌린다. 필요: clang (Xcode 명령행 도구). 처음 쓸 때 ~/.cache/demo-video/bin 에 컴파일한다.

# ── 설정값 ──────────────────────────────────────────────
NAME="Demo Video Virtual"
VS_W=1600; VS_H=2100     # 고정 크기 (pt). 바꾸면 pin 을 다시 해야 깜빡임이 없다
BIN_DIR=${HOME}/.cache/demo-video/bin
STATE_DIR=${HOME}/.cache/demo-video
READY_WAIT_S=10

SELF_DIR=${0:A:h}
SRC_DIR=${SELF_DIR}/vscreen
PIDF=${STATE_DIR}/vscreen.pid
LOGF=${STATE_DIR}/vscreen.log

die() { print -u2 -- "오류: $*"; exit 1; }

build() {   # 소스가 바이너리보다 새로우면 다시 컴파일
  mkdir -p ${BIN_DIR} || die "폴더를 만들 수 없음: ${BIN_DIR}"
  local src=${SRC_DIR}/${1}.m out=${BIN_DIR}/${1}
  if [[ ! -x ${out} || ${src} -nt ${out} ]]; then
    command -v clang >/dev/null || die "clang 없음: xcode-select --install 로 명령행 도구를 설치해야 한다"
    clang -fobjc-arc -O2 ${src} -framework Foundation -framework CoreGraphics -framework AppKit -o ${out} \
      || die "${1} 컴파일 실패"
  fi
  print -- ${out}
}

running() { [[ -f ${PIDF} ]] && kill -0 $(<${PIDF}) 2>/dev/null; }
ready_line() { command grep -m1 '^READY' ${LOGF} 2>/dev/null; }

# READY 줄 → "id x y w h"
parse_ready() {
  python3 -c '
import re,sys
m=re.search(r"READY id=(\d+) (-?\d+),(-?\d+),(\d+),(\d+)", sys.argv[1])
print(" ".join(m.groups()) if m else "")' "$(ready_line)"
}

# 가상 화면 영역 안에 있는 Aside 창 수
windows_on() {
  local r; r=($(parse_ready)); (( ${#r} == 5 )) || { print 0; return; }
  python3 - ${r[2]} ${r[3]} ${r[4]} ${r[5]} ${SELF_DIR} <<'PY'
import sys
x, y, w, h = map(float, sys.argv[1:5]); sys.path.insert(0, sys.argv[5])
import cgwin
n = [v for v in cgwin.list_windows() if x <= v["x"] + v["w"] / 2 < x + w and y <= v["y"] + v["h"] / 2 < y + h]
for v in n:
    print(f"  {v['id']} {v['title']}", file=sys.stderr)
print(len(n))
PY
}

CMD=${1:-}
case ${CMD} in
  start)
    W=${VS_W}; H=${VS_H}
    if running; then
      print -- "이미 켜져 있음: $(ready_line)"
      exit 0
    fi
    VD=$(build vdisplay) || exit 1
    mkdir -p ${STATE_DIR}
    : > ${LOGF}
    nohup ${VD} ${W} ${H} ${NAME} > ${LOGF} 2>&1 &!
    print -- $! > ${PIDF}
    for i in {1..$(( READY_WAIT_S * 4 ))}; do
      [[ -n $(ready_line) ]] && break
      running || break
      sleep 0.25
    done
    L=$(ready_line)
    [[ -n ${L} ]] || { cat ${LOGF} >&2; rm -f ${PIDF}; die "가상 화면이 뜨지 않음"; }
    print -- ${L}
    if [[ ${L} == *arranged=fixed* ]]; then
      print -u2 -- "경고: macOS 가 이 화면 자리를 몰라 잠깐 주 모니터 자리에 놓았다가 고쳤다 (맥북 화면이 몇 초 미러링됐을 수 있음)."
      print -u2 -- "      사용자에게 알리고, 동의하면 vscreen.sh pin 으로 자리를 저장해 다음부터 안 그러게 한다."
    fi
    ;;

  status)
    if running; then print -- "켜짐 pid=$(<${PIDF}) $(ready_line)"; else print -- "꺼짐"; fi
    ;;

  stop)
    running || { rm -f ${PIDF}; print -- "이미 꺼져 있음"; exit 0; }
    N=$(windows_on)
    if (( N > 0 )) && [[ ${2:-} != --force ]]; then
      die "가상 화면 위에 Aside 창 ${N}개가 있음 (위 목록). 끄면 그 창이 다른 화면으로 튀어나온다 → window.sh close 로 먼저 닫거나 --force"
    fi
    kill -TERM $(<${PIDF})
    for i in {1..20}; do running || break; sleep 0.25; done
    running && { kill -9 $(<${PIDF}); print -u2 -- "경고: 강제로 끔"; }
    rm -f ${PIDF}
    print -- "꺼짐 (화면 구성은 macOS 가 원래대로 되돌린다)"
    ;;

  pin)
    running || die "가상 화면이 꺼져 있음: start 후 자리를 확인하고 pin"
    R=($(parse_ready)); (( ${#R} == 5 )) || die "READY 줄을 못 읽음"
    PP=$(build pinperm) || exit 1
    ${PP} ${R[1]} ${R[2]} ${R[3]}
    print -- "저장함: 가상 화면 자리 ${R[2]},${R[3]} (다음부터 이 Mac·이 모니터 구성에서는 바로 그 자리에 붙는다)"
    ;;

  *)
    sed -n '2,/^$/p' ${0}; exit 2
    ;;
esac
