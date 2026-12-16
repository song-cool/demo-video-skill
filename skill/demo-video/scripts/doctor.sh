#!/bin/zsh
# doctor.sh: demo-video 스킬에 필요한 것이 이 Mac 에 있는지 점검한다. 아무것도 설치하거나 바꾸지 않는다.
#
# 사용: zsh ~/.claude/skills/demo-video/scripts/doctor.sh
#   ok  = 준비됨
#   --  = 빠짐. 아래 줄의 '고치는 법'을 실행한다 (컴퓨터 전체에 까는 것은 사용자 확인 뒤에)
#   ..  = 없어도 되지만 그 기능을 쓸 때 필요
# 끝나면 빠진 필수 항목 수를 종료 코드로 돌려준다 (0 = 바로 쓸 수 있음).

SK=${0:A:h:h}
MISS=0

ok()   { print -- "ok  $1"; }
miss() { print -- "--  $1"; print -- "      고치는 법: $2"; (( MISS++ )); }
opt()  { print -- "..  $1"; print -- "      필요할 때: $2"; }
have() { command -v $1 >/dev/null 2>&1; }

print -- "demo-video 점검 ($(cat ${SK}/VERSION 2>/dev/null || print '판 모름'))"
print -- ""
print -- "[공통]"
if [[ $(uname) == Darwin ]]; then ok "macOS $(sw_vers -productVersion)"; else miss "macOS 가 아님" "촬영은 macOS 에서만 된다 (편집만 할 거면 ffmpeg·python3·uv 만 있으면 된다)"; fi
if have python3; then
  PV=$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')
  if python3 -c 'import sys;sys.exit(0 if sys.version_info>=(3,9) else 1)'; then ok "python3 ${PV}"; else miss "python3 ${PV} (3.9 이상 필요)" "brew install python"; fi
else miss "python3 없음" "brew install python"; fi
if have uv; then ok "uv $(uv --version 2>/dev/null | awk '{print $2}') (Pillow·numpy·edge-tts 를 그때그때 불러 쓴다)"; else miss "uv 없음" "brew install uv"; fi
if have ffmpeg && have ffprobe; then ok "ffmpeg $(ffmpeg -version 2>/dev/null | head -1 | awk '{print $3}')"; else miss "ffmpeg 없음" "brew install ffmpeg"; fi

print -- ""
print -- "[촬영]"
if have aside; then ok "Aside CLI $(aside --version 2>/dev/null | head -1)"; else miss "Aside CLI(aside) 없음" "Aside 앱에서 CLI 를 설치한다 (설치되면 ~/.local/bin/aside 가 생긴다). ~/.local/bin 이 PATH 에 있는지도 확인한다"; fi
if pgrep -xq Aside; then ok "Aside 앱 실행 중"; else miss "Aside 앱이 꺼져 있음" "Aside 를 연다 (촬영할 서비스에 로그인해 둔다)"; fi
TMP=$(mktemp -t dvdoctor).png
# 기본 녹화 방식(창 단위)으로 시험한다: 화면에 보이는 창 하나를 골라 찍는다
WID=$(osascript -l JavaScript -e 'ObjC.import("CoreGraphics"); const a=ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly|$.kCGWindowListExcludeDesktopElements,0)))||[]; const w=a.find(x=>x.kCGWindowLayer===0&&x.kCGWindowBounds.Width>200); w?w.kCGWindowNumber:""' 2>/dev/null)
if [[ -n ${WID} ]] && screencapture -x -o -l ${WID} ${TMP} 2>/dev/null && [[ -s ${TMP} ]]; then
  ok "창 단위 캡처 동작 (기본 녹화 방식. 처음 녹화할 때 macOS 가 '화면 기록' 권한을 물으면 허용한다)"
else
  miss "창 단위 캡처 실패" "시스템 설정 > 개인정보 보호 및 보안 > 화면 및 시스템 오디오 기록 에서 터미널(또는 Claude) 을 켠다"
fi
rm -f ${TMP}
if screencapture -x -R 0,0,200,200 ${TMP} 2>/dev/null && [[ -s ${TMP} ]]; then
  ok "영역 캡처 동작 (예전 방식 --mode region)"
else
  opt "영역 캡처 안 됨 (기본인 창 단위 녹화에는 영향 없음)" "여러 창을 한 화면에 찍는 --mode region 을 쓸 때만 필요하다. macOS 버전에 따라 'could not create image from rect' 로 실패한 적이 있다"
fi
rm -f ${TMP}
if osascript -l JavaScript -e 'ObjC.import("CoreGraphics"); 1' >/dev/null 2>&1; then ok "osascript (창 번호 찾기·창 감시)"; else miss "osascript 실패" "macOS 기본 도구다. 터미널 권한을 확인한다"; fi

print -- ""
print -- "[편집]"
FONT=
for d in ~/Library/Fonts /Library/Fonts; do [[ -f ${d}/Pretendard-SemiBold.ttf ]] && FONT=${d}; done
if [[ -n ${FONT} ]]; then ok "Pretendard 글꼴 (${FONT})"; else opt "Pretendard 글꼴 없음 (자막·제목은 Apple SD Gothic Neo 로 대신 그린다)" "brew install --cask font-pretendard"; fi
if ls ~/Library/Fonts /Library/Fonts 2>/dev/null | command grep -qiE "NotoSans(CJK|.*JP)"; then ok "Noto Sans CJK 글꼴 (일본어 자막)"; else opt "Noto Sans CJK 글꼴 없음" "일본어 자막을 넣을 때: brew install --cask font-noto-sans-cjk"; fi

print -- ""
print -- "[음성·선택]"
if [[ -n ${AZURE_SPEECH_KEY:-} && -n ${AZURE_SPEECH_REGION:-} ]]; then ok "Azure 음성 키 (상업용 나레이션)"; else opt "Azure 음성 키 없음 (내부용은 무료 edge-tts 로 된다)" "상업용 나레이션을 만들 때 터미널에서 AZURE_SPEECH_KEY·AZURE_SPEECH_REGION 을 넣는다 (키는 Claude 에게 주지 않는다)"; fi
if have clang; then ok "clang (모니터가 모자랄 때 쓰는 가상 화면)"; else opt "clang 없음" "9:16 세로처럼 모니터보다 큰 창을 찍을 때: xcode-select --install"; fi

print -- ""
if (( MISS == 0 )); then print -- "바로 쓸 수 있습니다. Claude Code 에서 /demo-video 로 부릅니다."
else print -- "빠진 것 ${MISS}개. 위 '고치는 법'을 실행한 뒤 다시 점검합니다."; fi
exit ${MISS}
