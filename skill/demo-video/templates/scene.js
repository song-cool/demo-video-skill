// scene.js: 장면 스크립트 뼈대 (복사해서 tools/scenes/s01_<이름>.js 로 쓴다)
//
// 실행 (templates/run.sh 를 tools/run.sh 로 복사해 설정값을 채운 뒤):
//   zsh tools/run.sh u1 s01_create take1          # 실제 (마크 → evidence/take1_marks.txt)
//   DRY=1 zsh tools/run.sh u1 s01_create -        # 드라이런 (데이터가 바뀌는 버튼 앞에서 멈춤, 출력 전부 보기)
//   MSG='요청 문장' FILE=assets/report.pdf zsh tools/run.sh u1 s03_upload take1
// run.sh 가 vdrive.js → 설정 prelude → lib.js → await preflight() → 이 장면(async 함수 안) 순서로 이어 붙인다.
// 그래서 이 파일에는 탭 붙이기·preflight 가 없다. p(대상 탭)와 lib.js 함수(navTo, want, openWith, commit …)를 바로 쓴다.
//
// 규칙
// - aside repl 은 매 호출이 새 세션이다. snapshot 의 ref(e12 등)는 호출이 끝나면 사라진다 → 찾기와 클릭은 같은 호출 안에서.
// - 한 호출은 120초 제한. 오래 기다리는 장면은 "보내기" 스크립트와 "기다리기" 스크립트로 나눠 여러 번 부른다
//   (take.sh 의 @until 반복).
// - 없는 API: page.waitForTimeout(→ sleep), page.on(...). 화면 스틸은 p.screenshot 대신 record.sh snap.
// - 장면 경계마다 vdMark('LABEL'): 편집에서 원본 몇 초인지 찾는 기준. 라벨은 영문 대문자_숫자 권장.
// - 아래 이름·정규식은 예시다. 실제 서비스의 snapshot 트리를 한 번 출력해 보고(console.log(tree)) 맞춘다.
// - DRY: 데이터가 바뀌는 버튼(저장·제출·삭제·승인·실행)은 반드시 commit(loc, '라벨') 로 누른다.
//   DRY=1 이면 commit 이 커서만 올리고 DRY_STOP 마크를 찍은 뒤 장면을 끝낸다(창은 닫음). 그 뒤 줄은 실행되지 않는다.
//   vdClick 으로 직접 누르거나 commit 을 try/catch 로 감싸면 드라이런에서도 데이터가 바뀐다.
//   "다음"처럼 저장하지 않는 버튼은 vdClick 으로 누르되, 정말 저장하지 않는지 카메라 밖에서 한 번 확인한다.
// - 오류는 fail('이유') 또는 throw. ERROR 마크가 찍히고 run.sh 가 0 이 아닌 값으로 끝나 take.sh 가 녹화를 멈춘다.
// - page.evaluate 안에서는 바깥 변수가 안 보인다. 인자로 넘긴다: p.evaluate(([a]) => ..., [MSG])

// ── 설정값 ──────────────────────────────────────────────
const NAME = MSG || 'Quarterly report';                 // 입력할 이름 (일반 사용자 말투로, 컬럼명·코드값 금지)
const MENU = 'Projects';                                // run.sh 의 NAV_JSON 에 있는 메뉴 글자
const ROW = 'Website redesign';                         // 버튼을 누를 줄의 글자
const DIALOG_TEXT = 'New document';                     // 창이 열리면 보이는 글자
const RX_SAVE = /^Create$/;                             // 데이터가 바뀌는 버튼 이름

// ── (선택) 순수 함수: snapshot 트리에서 ref 찾기 ──────────
// 안정적인 이름이 없거나 같은 이름이 여러 개일 때만 쓴다. 보통은 getByRole / getByText / btnIn 으로 충분하다.
// tree 줄 예: `  - button "Create" [ref=e42]`
const refOf = (line) => (line || '').match(/\[ref=(e\d+)\]/)?.[1] || null;
const findRef = (tree, rx, pick = 'first') => {
  const hits = tree.split('\n').filter((l) => rx.test(l) && /\[ref=e\d+\]/.test(l));
  if (!hits.length) return null;
  const line = pick === 'last' ? hits[hits.length - 1] : typeof pick === 'number' ? hits[pick] : hits[0];
  return refOf(line);
};
// 예: const tree = (await snapshot(p, { interactive: true })).tree; const r = findRef(tree, /button "More"/, 'last');
//     await vdClick(p, p.locator(r));

// ── 장면 ────────────────────────────────────────────────
vdMark('S01_START');

// 1) 메뉴로 이동 (이미 그 화면이면 건너뜀). 주소가 맞을 때까지 다시 누른다
if (!(await text()).includes(ROW)) await navTo(MENU);
vdMark('S01_LIST');
await hold(800);                                        // "Here are our projects."

// 2) 줄 안의 버튼으로 창 열기. 첫 클릭이 씹히면 한 번 더 누른다
await openWith(await btnIn(ROW, 'New document'), DIALOG_TEXT);
const title = await want(p.getByRole('textbox', { name: /^Title/ }));
vdMark('S01_DIALOG');
await hold(500);

// 3) 한 글자씩 타이핑
await vdClick(p, title, { fx: 0.3 });
vdMark('TYPE_START');
await vdType(p, NAME);
vdMark('TYPE_END');
await hold(600);                                        // 시청자가 문장을 읽을 틈

// 4) 데이터가 바뀌는 버튼: DRY 면 여기서 끝난다
await commit(p.getByRole('button', { name: RX_SAVE }).last(), 'S01 Create document');

// 5) 실제로 눌렀을 때만 여기부터
await vdWaitIdle(async () => !(await text()).includes(DIALOG_TEXT), 20000, 400);
await settle();
vdMark('S01_CREATED');
await vdHover(p, await want(p.getByText(NAME, { exact: true }).first()), 0.4);
await hold(1200);                                       // "and it shows up right away."
vdMark('S01_DONE');
