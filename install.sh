#!/bin/zsh
# install.sh: demo-video 스킬을 GitHub 최신 판(태그)으로 설치하거나 업데이트한다 (macOS)
#
#   curl -fsSL https://raw.githubusercontent.com/song-cool/demo-video-skill/main/install.sh | zsh
#
# - ~/.claude/skills/demo-video 에 깐다. 이미 있으면 지우지 않고 휴지통(~/.Trash)으로 옮긴다.
# - 끝나면 점검(doctor.sh) 결과를 보여 준다. Claude Code 를 다시 열고 /demo-video 로 부른다.
# - 다른 저장소(포크)에서 받으려면 DEMO_VIDEO_REPO=<소유자>/<저장소> 를 앞에 붙인다.
set -e
REPO=${DEMO_VIDEO_REPO:-song-cool/demo-video-skill}
TARGET=${DEMO_VIDEO_TARGET:-${HOME}/.claude/skills/demo-video}
T=$(mktemp -d -t dvinst)
curl -fsSL --max-time 20 -o ${T}/update.sh https://raw.githubusercontent.com/${REPO}/main/skill/demo-video/scripts/update.sh
DEMO_VIDEO_REPO=${REPO} DEMO_VIDEO_UPDATER_COPY=1 DEMO_VIDEO_TARGET=${TARGET} zsh ${T}/update.sh apply
rm -rf ${T}
print -- "설치 끝. Claude Code 를 다시 열고 /demo-video 로 부르세요."
