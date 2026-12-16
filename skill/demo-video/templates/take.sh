#!/bin/zsh
# take.sh: 구간 하나를 실제로 찍는다 (복사해서 tools/take.sh 로 쓰고 아래 구간 목록을 채운다)
#   녹화 시작 → 동기화 마커(SYNC) → 장면을 차례로 → 녹화 정지. 첫 오류에서 녹화를 멈추고 0 이 아닌 값으로 끝낸다.
#
# 사용: zsh tools/take.sh <segment> <take>          예) zsh tools/take.sh seg1 take3
#       zsh tools/take.sh --dry <segment> <take>    드라이런: 전부 DRY=1, 녹화도 한다 (raw/<take>_<seg>_dry.mov, 마크 evidence/<take>_<seg>_dry_marks.txt)
#                                                   오류가 나도 멈추지 않고 끝까지 돌린 뒤, 실패 장면과 '그대로 쓸 수 있는 장면'을 보여 준다
#                                                   (하나라도 실패면 끝 코드 1). 실제 촬영처럼 같은 take 이름은 다시 쓰지 않는다 (dry1, dry2 …)
#       zsh tools/take.sh --dry --no-rec <segment> <take>   녹화 없이 경로만 빨리 확인 (마크는 매번 새로)
#   드라이런 녹화본에서 그대로 쓸 수 있는 것: 첫 DRY_STOP(저장·제출 앞에서 멈춘 곳) 전까지 오류 없이 지난 장면.
#   그 장면들은 실제 촬영과 같은 화면이다. DRY_STOP 뒤 장면은 저장이 안 된 상태로 이어진 것이라 확인용으로만 쓴다.
#       ASIDE=<가짜 aside> REC=<가짜 record.sh> 로 오프라인 시험도 된다 (ASIDE 는 run.sh 가 그대로 쓴다)
# 결과: raw/<take>_<seg>.mov (record.sh), 마크 evidence/<take>_<seg>_marks.txt
# - 창(계정)이 다르면 녹화도 따로: 구간 하나 = 계정 하나. 녹화 영역은 그 계정의 CFG_<계정> (window.sh config 결과).
# - 데이터가 실제로 바뀐다. 중간에 멈추면 마크로 어디까지 했는지 보고 이어 찍는다 (같은 커밋을 두 번 하지 않게).
#
# 구간 목록: SEG_<이름>=( '계정|장면|옵션|…' … ) 순서대로. 녹화 전에 할 준비는 PREP_<이름> (녹화 밖, 마크 안 남김)
#   옵션: ENV=값        그 장면에만 줄 환경 변수 (MSG=…, FILE=…, FILE_AS=…, RESET=1). 값에 공백 가능 (| 로 나눔)
#         @until=정규식  기다리기 장면: 이 마크가 나올 때까지 같은 장면을 다시 부른다 (최대 @max=N, 기본 WAIT_MAX)
#                       DRY 에서는 한 번만 부르고, 마크가 없어도 멈추지 않는다 (아무것도 안 눌렀으니 끝날 일이 없음)
#         @die_if=정규식 장면 뒤 이 마크가 있으면 멈춘다 (예: 결과 0건이라 다음 장면이 의미 없을 때)

# ── 설정값 ──────────────────────────────────────────────
SH=~/.claude/skills/demo-video/scripts/shoot
RUN=tools/run.sh                              # ROOT 기준
REC=${REC:-${SH}/record.sh}                   # 녹화 스크립트 (오프라인 시험 때만 가짜로 바꾼다)
EVID=evidence
CFG_u1=shoot_u1.config.json                   # 계정별 녹화 영역 (run.sh 의 CFG_<계정> 과 같게)
CFG_u0=shoot_u0.config.json
WAIT_MAX=6                                    # @until 기본 반복 수 (기다리기 장면 한 번 = 최대 약 95초)
SYNC_WAIT_S=2                                 # 녹화 시작 → 동기화 마커 사이
END_WAIT_S=2                                  # 마지막 장면 → 녹화 정지 사이

# 구간 예시 (실제 장면 이름으로 바꾼다)
PREP_seg1=( 'u1|_prep_home' )
SEG_seg1=(
  'u1|s01_create|MSG=Quarterly report'
  'u1|s02_upload|FILE=assets/report.pdf|FILE_AS=Quarterly_Report.pdf'
  'u1|s03_run'
  'u1|s04_wait|@until=S04_RUN_DONE|@max=6'
  'u1|s05_result|@die_if=S05_NO_RESULT'
  'u1|s06_share'
)
PREP_seg2=( 'u0|_prep_inbox' )
SEG_seg2=(
  'u0|s07_approve'
)

ROOT=${0:A:h:h}                               # tools/take.sh 기준 프로젝트 폴더
cd ${ROOT} || exit 1

# ── 인자 ────────────────────────────────────────────────
DRYRUN=0; DRYREC=1
[[ ${1:-} == --dry ]] && { DRYRUN=1; shift; }
[[ ${1:-} == --no-rec ]] && { (( DRYRUN )) || { print -u2 "--no-rec 는 --dry 뒤에만"; exit 2; }; DRYREC=0; shift; }
DOREC=$(( ! DRYRUN || DRYREC ))                # 실제 촬영은 늘 녹화, 드라이런은 --no-rec 가 아니면 녹화
SEG=${1:-}; TAKE=${2:-}
[[ -z ${SEG} || -z ${TAKE} ]] && { sed -n '2,24p' ${0}; exit 2; }
SEG_VAR=SEG_${SEG}; PREP_VAR=PREP_${SEG}
(( ${(P)+SEG_VAR} )) || { print -u2 "모르는 구간: ${SEG} (SEG_${SEG} 없음)"; exit 2; }
STEPS=("${(@P)SEG_VAR}"); PREPS=(); (( ${(P)+PREP_VAR} )) && PREPS=("${(@P)PREP_VAR}")
(( ${#STEPS} )) || { print -u2 "빈 구간: ${SEG}"; exit 2; }
ACCT=${STEPS[1]%%|*}                          # 녹화 영역은 첫 장면의 계정
T=${TAKE}_${SEG}
(( DRYRUN )) && T=${T}_dry
MARKS=${EVID}/${T}_marks.txt
mkdir -p ${EVID}
if (( DRYRUN && ! DOREC )); then
  : > ${MARKS}                                # 녹화 없는 드라이런 마크는 매번 새로 (지난 마크가 @until 을 채우지 않게)
elif [[ -e ${MARKS} ]]; then
  print -u2 "이미 있는 마크 파일: ${MARKS} (다른 take 이름을 쓴다)"; exit 2
fi

RECORDING=0
die() {
  print -u2 -- "멈춤: $*"
  print -- "STOPPED $* $(date +%s)000" >> ${MARKS}
  (( RECORDING )) && zsh ${REC} stop ${T} >/dev/null 2>&1
  exit 1
}
# 장면 실패: 실제 촬영은 바로 멈춤, 드라이런은 적어 두고 계속
FAILS=()
fail_step() {
  if (( DRYRUN )); then
    print -u2 -- "FAIL $*"
    print -- "FAIL $* $(date +%s)000" >> ${MARKS}
    FAILS+=("$*")
    return 0
  fi
  die "$@"
}
# 드라이런 요약용: 장면마다 결과 (ok · dry_stop · fail)
SCENE_LOG=()
dry_stops() { command grep -cE 'DRY_STOP' ${MARKS} 2>/dev/null || true; }
# 마크 파일에 그 표시가 있으면 0. 파일에 grep -q 를 직접 건다.
# (`… | tail -1 | grep` 처럼 파이프를 붙이면 끝 코드가 늘 0 이 되어 확인이 항상 참이 된다)
have() { command grep -qE "$1" ${MARKS}; }

# 장면 한 번. 끝 코드는 run.sh 의 것 (grep -q 로 출력을 거르지 않는다: 중간에 파이프가 끊겨 장면이 죽을 수 있음)
scene_once() {   # <계정> <장면> [ENV=값 …]
  local acct=$1 sc=$2; shift 2
  print -- "== ${acct} ${sc}"
  env DRY=$(( DRYRUN )) "$@" zsh ${RUN} ${acct} ${sc} ${T}
}

# 목록의 한 줄 '계정|장면|옵션…' 실행
run_step() {
  local -a f envs; f=("${(@s:|:)1}")
  local acct=${f[1]} sc=${f[2]} until= dieif= max=${WAIT_MAX} x i
  local ds0=$(dry_stops) nf0=${#FAILS}
  for x in ${f[3,-1]}; do
    case ${x} in
      @until=*) until=${x#@until=} ;;
      @max=*) max=${x#@max=} ;;
      @die_if=*) dieif=${x#@die_if=} ;;
      *) envs+=(${x}) ;;
    esac
  done
  if [[ -n ${until} ]]; then
    # 기다리기 반복: 마크가 나오면 그만, max 번 넘으면 멈춤
    for i in {1..${max}}; do
      have "${until}" && break
      scene_once ${acct} ${sc} ${envs} || { fail_step "${sc} (기다리기 ${i}번째)"; return 0; }
      (( DRYRUN )) && break
    done
    if ! have "${until}"; then
      (( DRYRUN )) && print -- "   (DRY: ${until} 없음, 계속)" || die "${sc}: ${max}번 기다려도 ${until} 없음"
    fi
  else
    scene_once ${acct} ${sc} ${envs} || fail_step "${sc}"
  fi
  if [[ -n ${dieif} ]] && have "${dieif}"; then fail_step "${sc}: ${dieif} 가 나옴"; fi
  if (( ${#FAILS} > nf0 )); then SCENE_LOG+=("${sc}|fail")
  elif (( $(dry_stops) > ds0 )); then SCENE_LOG+=("${sc}|dry_stop")
  else SCENE_LOG+=("${sc}|ok"); fi
  return 0
}

# ── 준비 (녹화 밖) ──────────────────────────────────────
for s in ${PREPS}; do
  f=("${(@s:|:)s}")
  print -- "== prep ${f[1]} ${f[2]}"
  env DRY=$(( DRYRUN )) ${f[3,-1]} zsh ${RUN} ${f[1]} ${f[2]} - | command grep -E 'MARK|PREFLIGHT|rror'
  (( ${pipestatus[1]} == 0 )) || fail_step "준비 ${f[2]}"
done

# ── 녹화 + 장면 ─────────────────────────────────────────
if (( DOREC )); then
  CFG_VAR=CFG_${ACCT}
  zsh ${REC} start ${T} --config ${(P)CFG_VAR} || exit 1
  RECORDING=1
  sleep ${SYNC_WAIT_S}
fi
MSG="SYNC ${SEG}" zsh ${RUN} ${ACCT} @sync ${T} || fail_step "동기화 마커"
(( DOREC )) && sleep 1

for s in ${STEPS}; do run_step "${s}"; done

if (( DOREC )); then
  sleep ${END_WAIT_S}
  zsh ${REC} stop ${T}
  RECORDING=0
fi
print -- "== 끝 ${T} (마크 ${MARKS})"
if (( DRYRUN )); then
  # 그대로 쓸 수 있는 장면: 첫 DRY_STOP·첫 실패 전까지 ok 인 장면 (그 뒤는 저장 안 된 상태로 이어진 것)
  usable=() after=() broken=0
  for x in ${SCENE_LOG}; do
    n=${x%%|*}; st=${x##*|}
    if (( ! broken )) && [[ ${st} == ok ]]; then usable+=(${n}); else after+=("${n}(${st})"); broken=1; fi
  done
  if (( DOREC )); then
    print -- "== 드라이런 녹화 raw/${T}.mov"
    print -- "   그대로 쓸 수 있는 장면: ${usable:-없음}"
    (( ${#after} )) && print -- "   확인용만 (DRY_STOP·실패부터 그 뒤): ${after}"
    (( ${#after} == 0 && ${#FAILS} == 0 )) && print -- "   모든 장면을 그대로 쓸 수 있다 (저장 버튼이 없는 구간). 본 촬영 없이 이 녹화본으로 편집해도 된다"
  fi
fi
if (( ${#FAILS} )); then
  print -u2 -- "== 드라이런 실패 ${#FAILS}개:"
  for x in ${FAILS}; do print -u2 -- "   - ${x}"; done
  exit 1
fi
exit 0
