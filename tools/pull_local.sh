#!/bin/zsh
# pull_local.sh: 이 Mac 에 깔린 스킬(~/.claude/skills/demo-video)을 저장소 skill/demo-video 로 가져온다.
# 스킬을 직접 고쳐 쓰다가 저장소에 반영할 때 쓴다. MANUAL.html 은 docs/ 가 원본이라 가져오지 않는다.
set -e
ROOT=${0:A:h:h}
SRC=${HOME}/.claude/skills/demo-video
[[ -d ${SRC} ]] || { print -u2 "없음: ${SRC}"; exit 1; }
rsync -a --delete --exclude .DS_Store --exclude __pycache__ --exclude '*.pyc' --exclude MANUAL.html \
  ${SRC}/ ${ROOT}/skill/demo-video/
print "가져옴: ${SRC} → skill/demo-video (판 $(cat ${ROOT}/skill/demo-video/VERSION))"
git -C ${ROOT} status --short skill/ | head -30
