#!/bin/zsh
# run.sh: 장면 스크립트 하나를 aside repl 로 보낸다 (복사해서 tools/run.sh 로 쓰고 위 설정값을 채운다)
#
# 사용: zsh tools/run.sh <account> <scene[.js]|@sync> <take|->
#   예) zsh tools/run.sh u1 s01_create take1              → 마크 evidence/take1_marks.txt, 전체 출력 evidence/take1_out.txt (덧붙임)
#       DRY=1 zsh tools/run.sh u1 s01_create -            → 드라이런, 출력 전부 화면에 (파일 안 씀)
#       MSG='SYNC seg1' zsh tools/run.sh u1 @sync take1   → 동기화 마커(scripts/shoot/sync.js), take.sh 가 부른다
# 환경 변수
#   DRY=1             commit() 이 누르지 않고 DRY_STOP 마크 후 장면을 끝낸다
#   MSG='문장'         장면에 넘길 문장 (질문·이름 등). @sync 에서는 라벨
#   FILE=<경로>        올릴 파일 (stageFile() → repl 의 ./artifacts 에 써서 setInputFiles). FILE_AS=<보일 이름>
#   RESET=1           preflight 에서 RESET_KEYS 의 sessionStorage 키를 지운다
#   PRINT=1           aside 에 보내지 않고 이어 붙인 코드만 출력 (검사용: node --check)
#   ASIDE=<명령>       aside 대신 쓸 명령 (오프라인 시험용 가짜 aside)
# 이어 붙이는 순서: vdrive.js → 설정 prelude(const TAB …) → { lib.js; await preflight(); await vdScene(async () => { 장면 }); }
# 끝 코드: 0 = 정상(DRY_STOP 포함), 1 = 오류 (ERROR 마크, aside 의 [error …] 또는 Error: 줄이 보이면)
# 마크 파일은 `command grep` 으로 거른다 (grep 이 별칭일 수 있어서).

# ── 설정값 ──────────────────────────────────────────────
SH=~/.claude/skills/demo-video/scripts/shoot
ASIDE=${ASIDE:-aside}
BASE=https://app.example.com                 # 서비스 주소 (끝 / 없이)
SCENE_DIR=tools/scenes                        # 장면 스크립트 폴더 (ROOT 기준)
EVID=evidence                                 # 마크·출력 파일 폴더 (ROOT 기준)

# 계정별 (aside --account 이름마다 한 줄씩). TAB 을 비우면 CFG 의 tabId 를 읽는다 (window.sh config 가 쓴 값)
TAB_u1=;  NAME_u1='Alex Kim';  CFG_u1=shoot_u1.config.json
TAB_u0=;  NAME_u0='Sam Lee';   CFG_u0=shoot_u0.config.json

LANG_RX='My work'                             # 이 글자(정규식)가 보이면 맞는 화면 언어. 비우면 확인 안 함
NAV_JSON='{"Home": "/", "Projects": "/projects", "Settings": "/settings"}'   # navTo 메뉴 글자 → href
RESET_KEYS=(app:selectedProject)              # RESET=1 일 때 preflight 가 지울 sessionStorage 키
FILE_MAX_KB=500                               # base64 로 명령 인자에 실리므로 (macOS ARG_MAX 약 1MB)
MARK_RX='MARK|SYNC|PREFLIGHT|RESET|POLL|WAITED|\[error \||Error: '   # 마크 파일에 남길 줄
ERR_RX='MARK ERROR|\[error \||Error: '        # 이 줄이 하나라도 있으면 오류

ROOT=${0:A:h:h}                               # tools/run.sh 기준 프로젝트 폴더
cd ${ROOT} || exit 1

die() { print -u2 -- "run.sh: $*"; exit 1; }

# ── 인자 ────────────────────────────────────────────────
ACCOUNT=${1:-}; SCRIPT=${2:-}; TAKE=${3:-}
[[ -z ${ACCOUNT} || -z ${SCRIPT} || -z ${TAKE} ]] && { sed -n '2,19p' ${0}; exit 2; }
TAB_VAR=TAB_${ACCOUNT}; NAME_VAR=NAME_${ACCOUNT}; CFG_VAR=CFG_${ACCOUNT}
(( ${(P)+NAME_VAR} )) || die "모르는 계정 ${ACCOUNT}: 설정값에 TAB_${ACCOUNT}·NAME_${ACCOUNT}·CFG_${ACCOUNT} 를 적는다"
TAB=${(P)TAB_VAR}
if [[ -z ${TAB} && -f ${(P)CFG_VAR} ]]; then
  TAB=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("tabId",""))' ${(P)CFG_VAR})
fi
[[ -n ${TAB} ]] || die "탭 ID 없음: TAB_${ACCOUNT} 를 채우거나 ${(P)CFG_VAR} 에 tabId 가 있어야 함"

if [[ -n ${FILE:-} ]]; then
  [[ -f ${FILE} ]] || die "FILE 없음: ${FILE}"
  (( $(wc -c < ${FILE}) <= FILE_MAX_KB * 1024 )) || die "FILE 이 ${FILE_MAX_KB}KB 를 넘음 (명령 인자 한도): ${FILE}"
fi

# ── 코드 이어 붙이기 ────────────────────────────────────
if [[ ${SCRIPT} == @sync ]]; then
  LABEL=${MSG:-SYNC}
  CODE="{ const SYNC_TABS = ['${TAB}']; const SYNC_LABEL = '${LABEL//\'/}';
$(cat ${SH}/sync.js)
}"
else
  SCENE=${SCRIPT}
  [[ ${SCENE} == */* ]] || SCENE=${SCENE_DIR}/${SCENE}
  [[ ${SCENE} == *.js ]] || SCENE=${SCENE}.js
  [[ -f ${SCENE} ]] || die "없는 장면: ${SCENE}"
  RK=(); [[ ${RESET:-} == 1 ]] && RK=(${RESET_KEYS})
  PRELUDE=$(TAB=${TAB} ACCT_NAME=${(P)NAME_VAR} BASE=${BASE} LANG_RX=${LANG_RX} NAV_JSON=${NAV_JSON} \
    RK="${(F)RK}" python3 - <<'PY'
import base64, json, os
e = os.environ.get
J = lambda v: json.dumps(v, ensure_ascii=False)
print(f"const TAB = {J(e('TAB'))};")
print(f"const ACCT_NAME = {J(e('ACCT_NAME', ''))};")
print(f"const BASE = {J(e('BASE', ''))};")
print(f"const DRY = {J(e('DRY', '') == '1')};")
print(f"const MSG = {J(e('MSG', ''))};")
fp = e('FILE', '')
print(f"const FILE_NAME = {J(e('FILE_AS') or os.path.basename(fp))};")
print(f"const FILE_B64 = {J(base64.b64encode(open(fp, 'rb').read()).decode() if fp else '')};")
rx = e('LANG_RX', '')
print(f"const LANG_RX = {'new RegExp(' + J(rx) + ')' if rx else 'null'};")
print(f"const NAV = {J(json.loads(e('NAV_JSON') or '{}'))};")
print(f"const RESET_KEYS = {J([k for k in e('RK', '').split(chr(10)) if k])};")
PY
  ) || die "설정 prelude 를 못 만듦 (NAV_JSON 이 JSON 인지 확인)"
  CODE="$(cat ${SH}/vdrive.js)
${PRELUDE}
{
$(cat ${SH}/lib.js)
await preflight();
await vdScene(async () => {
$(cat ${SCENE})
});
}"
fi

[[ ${PRINT:-} == 1 ]] && { print -r -- "${CODE}"; exit 0; }

# ── 보내기 ──────────────────────────────────────────────
TMP=$(mktemp -t vdrun) || die "임시 파일을 못 만듦"
if [[ ${TAKE} == - ]]; then
  ${ASIDE} repl --account ${ACCOUNT} "${CODE}" 2>&1 | tee ${TMP}
else
  mkdir -p ${EVID}
  ${ASIDE} repl --account ${ACCOUNT} "${CODE}" 2>&1 | tee ${TMP} | command grep --line-buffered -E "${MARK_RX}" | tee -a ${EVID}/${TAKE}_marks.txt
  cat ${TMP} >> ${EVID}/${TAKE}_out.txt
fi
# aside 의 끝 코드는 파이프 뒤라 믿지 않고, 출력에 오류 줄이 있는지로 판단한다
if command grep -qE "${ERR_RX}" ${TMP}; then rm -f ${TMP}; exit 1; fi
rm -f ${TMP}
exit 0
