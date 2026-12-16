#!/bin/zsh
# update.sh: 새 판 확인·업데이트 (공개 저장소 GitHub 에서)
#
# 사용:
#   zsh ~/.claude/skills/demo-video/scripts/update.sh check [--force]
#       새 판이 있는지 본다. 하루에 한 번만 실제로 확인한다 (--force 면 바로). 결과 첫 줄:
#         UPDATE_AVAILABLE <내 판> <새 판>   그 아래에 바뀐 점 (CHANGELOG 에서 내 판보다 새 것만)
#         UP_TO_DATE <내 판>
#         CHECK_SKIPPED <이유>              네트워크가 안 되거나 오늘 이미 확인함. 조용히 넘어간다
#         CHECK_NOTION <내 판>               사내 Notion 에서 받은 스킬 (CHANNEL 파일이 notion). 판 확인은 Notion 페이지
#                                            판 목록으로 한다 (Notion 을 읽을 수 있을 때만). GitHub 에서는 확인하지 않는다
#   zsh ~/.claude/skills/demo-video/scripts/update.sh snooze
#       사용자가 "지금은 안 함" 이라고 했을 때. 하루 동안 다시 묻지 않는다.
#   zsh ~/.claude/skills/demo-video/scripts/update.sh apply [<판>]
#       그 판(없으면 최신)의 태그 v<판> 을 받아 교체한다. 지금 판은 휴지통(~/.Trash)으로 옮긴다.
#       사용자가 "예" 라고 한 뒤에만 부른다. 끝나면 점검(doctor.sh)을 돌린다.
# - 받는 것은 판 번호와 같은 태그뿐이다. main 브랜치에 올라간 작업 중인 내용은 받지 않는다.
# - 다른 저장소(포크)에서 받으려면 DEMO_VIDEO_REPO=<소유자>/<저장소> 를 준다.
# - 받은 곳: 스킬 폴더의 CHANNEL 파일. 없거나 github 면 GitHub, notion 이면 사내 Notion (두 경로는 섞지 않는다).

# ── 설정값 ──────────────────────────────────────────────
REPO=${DEMO_VIDEO_REPO:-song-cool/demo-video-skill}
BRANCH=main
CHECK_EVERY_H=24
TIMEOUT_S=4
DL_TIMEOUT_S=90

SK=${DEMO_VIDEO_TARGET:-${0:A:h:h}}           # 스킬 폴더 (보통 ~/.claude/skills/demo-video)
STATE=${HOME}/.cache/demo-video
STAMP=${STATE}/update_check                   # "<epoch> <원격 판>"
RAW=https://raw.githubusercontent.com/${REPO}/${BRANCH}

die() { print -u2 -- "오류: $*"; exit 1; }
channel() { if [[ -f ${SK}/CHANNEL ]]; then tr -d '[:space:]' < ${SK}/CHANNEL; else print -- github; fi; }
local_ver() { cat ${SK}/VERSION 2>/dev/null || print -- 0.0.0; }
newer() { python3 -c 'import sys;t=lambda v:tuple(int(x) for x in v.strip().split("."));sys.exit(0 if t(sys.argv[1])>t(sys.argv[2]) else 1)' $1 $2 2>/dev/null; }
API=https://api.github.com/repos/${REPO}/contents
# raw 주소가 먼저, 안 되면 GitHub API (raw 는 비공개→공개 직후처럼 몇 분 동안 예전 404 를 돌려줄 때가 있다, 실측)
fetch_file() {   # <저장소 안 경로>
  curl -fsSL --max-time ${TIMEOUT_S} ${RAW}/$1 2>/dev/null \
    || curl -fsSL --max-time ${TIMEOUT_S} -H 'Accept: application/vnd.github.raw' "${API}/$1?ref=${BRANCH}" 2>/dev/null
}
remote_ver() { fetch_file skill/demo-video/VERSION | tr -d '[:space:]'; }

# CHANGELOG.md 에서 내 판보다 새 판의 절만 보여 준다
changes_since() {
  fetch_file CHANGELOG.md | python3 -c '
import re, sys
mine = tuple(int(x) for x in sys.argv[1].split("."))
out, keep = [], False
for ln in sys.stdin.read().splitlines():
    m = re.match(r"^## (\d+\.\d+\.\d+)", ln)
    if m:
        keep = tuple(int(x) for x in m.group(1).split(".")) > mine
    if keep:
        out.append(ln)
print("\n".join(out).strip())' $1
}

CMD=${1:-}
case ${CMD} in
  check)
    MINE=$(local_ver)
    if [[ $(channel) == notion ]]; then print -- "CHECK_NOTION ${MINE}"; exit 0; fi
    mkdir -p ${STATE}
    if [[ ${2:-} != --force && -f ${STAMP} ]]; then
      read -r LAST REMOTE_CACHED < ${STAMP}
      if (( $(date +%s) - ${LAST:-0} < CHECK_EVERY_H * 3600 )); then
        if [[ -n ${REMOTE_CACHED:-} ]] && newer ${REMOTE_CACHED} ${MINE}; then
          print -- "UPDATE_AVAILABLE ${MINE} ${REMOTE_CACHED}"; changes_since ${MINE}; exit 0
        fi
        print -- "CHECK_SKIPPED 오늘 이미 확인함 (내 판 ${MINE})"; exit 0
      fi
    fi
    REMOTE=$(remote_ver)
    [[ ${REMOTE} == <->.<->.<-> ]] || { print -- "CHECK_SKIPPED 저장소에 닿지 못함 (내 판 ${MINE})"; exit 0; }
    print -- "$(date +%s) ${REMOTE}" > ${STAMP}
    if newer ${REMOTE} ${MINE}; then
      print -- "UPDATE_AVAILABLE ${MINE} ${REMOTE}"
      changes_since ${MINE}
    else
      print -- "UP_TO_DATE ${MINE}"
    fi
    ;;

  snooze)
    mkdir -p ${STATE}; print -- "$(date +%s) $(local_ver)" > ${STAMP}
    print -- "SNOOZED 하루 동안 다시 묻지 않음"
    ;;

  apply)
    # 교체되는 폴더 안의 스크립트를 실행하는 중이라, 먼저 임시 폴더로 복사해 그쪽에서 다시 실행한다
    if [[ -z ${DEMO_VIDEO_UPDATER_COPY:-} ]]; then
      T=$(mktemp -d -t dvupd) || die "임시 폴더를 못 만듦"
      cp ${0:A} ${T}/update.sh
      DEMO_VIDEO_UPDATER_COPY=1 DEMO_VIDEO_TARGET=${SK} exec zsh ${T}/update.sh apply ${2:-}
    fi
    MINE=$(local_ver)
    [[ $(channel) == notion && -z ${DEMO_VIDEO_FORCE_GITHUB:-} ]] && die "사내 Notion 에서 받은 스킬이다. 업데이트는 Notion 페이지의 설치 순서로 한다 (GitHub 으로 바꾸려면 DEMO_VIDEO_FORCE_GITHUB=1)"
    WANT=${2:-$(remote_ver)}
    [[ ${WANT} == <->.<->.<-> ]] || die "새 판 번호를 못 읽음 (네트워크 확인)"
    W=$(mktemp -d -t dvupd) || die "임시 폴더를 못 만듦"
    print -- "받는 중: ${REPO} v${WANT}"
    curl -fsSL --max-time ${DL_TIMEOUT_S} -o ${W}/src.tgz https://codeload.github.com/${REPO}/tar.gz/refs/tags/v${WANT} \
      || die "v${WANT} 를 받지 못함 (태그가 없거나 네트워크 문제)"
    tar -xzf ${W}/src.tgz -C ${W} || die "압축을 풀지 못함"
    SRC=$(print -l ${W}/*/skill/demo-video(N/) | head -1)
    [[ -n ${SRC} && -f ${SRC}/SKILL.md ]] || die "받은 파일에 skill/demo-video 가 없음"
    [[ $(tr -d '[:space:]' < ${SRC}/VERSION) == ${WANT} ]] || die "받은 판($(cat ${SRC}/VERSION))이 v${WANT} 와 다름"
    MAN=$(print -l ${W}/*/docs/MANUAL.html(N) | head -1)
    [[ -n ${MAN} ]] && sed "s/{{VERSION}}/${WANT}/g" ${MAN} > ${SRC}/MANUAL.html
    mkdir -p ${HOME}/.Trash
    if [[ -d ${SK} ]]; then
      mv ${SK} "${HOME}/.Trash/demo-video_${MINE}_$(date +%Y%m%d-%H%M%S)" || die "지금 판을 휴지통으로 옮기지 못함"
    fi
    mkdir -p ${SK:h}
    mv ${SRC} ${SK} || die "새 판을 옮기지 못함"
    chmod +x ${SK}/scripts/*.sh ${SK}/scripts/shoot/*.sh ${SK}/scripts/edit/*.sh 2>/dev/null
    mkdir -p ${STATE}; print -- "$(date +%s) ${WANT}" > ${STAMP}
    rm -rf ${W}
    print -- "UPDATED ${MINE} → ${WANT} (앞 판은 휴지통에)"
    zsh ${SK}/scripts/doctor.sh | tail -1
    ;;

  *)
    sed -n '2,21p' ${0}; exit 2
    ;;
esac
