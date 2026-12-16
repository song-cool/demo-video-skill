# demo-video 설치 순서 (Claude 가 따라 한다)

Notion 페이지의 '설치 순서' 블록과 같은 글이다. 페이지를 고치면 여기도 같이 고친다.

```text
demo-video 스킬 설치·업데이트 순서

1. 최신 판 확인: Notion 의 demo-video Skill 페이지 판 목록에서 상태가 '최신'인 줄의 판 번호를 읽는다.
   페이지를 읽을 수 없으면 내려받기 폴더(~/Downloads)의 가장 최근 demo-video-skill_<판>.zip 의 판을 최신으로 본다.
2. 내 판 확인: ~/.claude/skills/demo-video/VERSION 을 읽는다. 없으면 처음 설치다.
   최신 판과 같으면 "이미 최신(판 X)" 이라고 알리고 끝낸다.
3. zip 찾기: ~/Downloads 에서 demo-video-skill_<최신 판>.zip 을 찾는다. 이름 뒤에 (1) 같은 번호가 붙은 것이 있으면 가장 최근 것을 쓴다.
   없으면 "판 목록 '최신' 줄의 스킬 zip 을 받아 주세요" 라고 말하고 기다린다. Notion 파일은 로그인한 브라우저에서만 받아진다.
4. 기존 설치가 있으면 지우지 말고 휴지통으로 옮긴다: ~/.Trash/demo-video_<예전 판>_<날짜시각>
5. zip 을 ~/.claude/skills/ 에 푼다 (zip 맨 위 폴더가 demo-video 다). 풀린 VERSION 이 최신 판 번호와 같은지 확인한다. 다르면 멈추고 알린다.
6. zsh ~/.claude/skills/demo-video/scripts/doctor.sh 를 돌려 결과를 보여 준다. 빠진 것은 '고치는 법'을 알려 주고, brew 처럼 컴퓨터 전체에 까는 것은 사용자 확인 뒤에 한다.
7. "Claude Code 를 다시 열고 /demo-video 로 부르면 됩니다" 라고 알린다. 업데이트였다면 판 목록에 적힌 그 판의 '바뀐 점'도 짧게 알려 준다.
```
