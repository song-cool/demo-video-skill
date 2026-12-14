// lib.js: 장면 스크립트 공통 함수 (vdrive.js 뒤, 장면 앞에 붙이는 prelude)
//
// 사용: templates/run.sh 가 아래 순서로 이어 붙여 aside repl 에 한 번에 넘긴다.
//   vdrive.js
//   const TAB = ...; const ACCT_NAME = ...; ...      (run.sh 가 만드는 설정 prelude)
//   {
//   lib.js                                            (이 파일)
//   await preflight();
//   await vdScene(async () => {
//   <장면 스크립트>
//   });
//   }
// - 장면은 함수 안에 들어가므로 장면의 const 이름이 이 파일과 겹치지 않는다. 장면 안에서 return 으로 일찍 끝낼 수 있다.
//
// 앞에서 정의되는 값 (run.sh 가 만든다. 없으면 아래 기본값):
//   TAB        대상 탭 targetId (필수. 없으면 ERROR 마크를 찍고 멈춘다)
//   ACCT_NAME  이 탭에 로그인돼 있어야 하는 이름 (화면 글자에 들어 있는지 본다. '' 이면 확인 안 함)
//   BASE       서비스 주소 (https://app.example.com). go(path) 와 주소 확인에 쓴다
//   DRY        true 면 commit() 이 누르지 않고 커서만 올린 뒤 DRY_STOP 마크를 찍고 장면을 끝낸다
//   MSG        장면에 넘기는 문장 (질문·이름 등)
//   FILE_NAME, FILE_B64   stageFile() 로 붙일 파일 (run.sh 의 FILE=, FILE_AS=)
//   LANG_RX    화면 언어 확인용 정규식 (예: /My work/ 가 보이면 영어 화면). null 이면 확인 안 함
//   NAV        { '메뉴 글자': '/path' } navTo(label) 용
//   RESET_KEYS preflight 에서 지울 sessionStorage 키 목록 (run.sh 에 RESET=1 일 때만 채워진다)
//   (선택) LOADING_RX, NAV_SCOPE, DISCARD_TEXTS, DRY_CLOSE: 아래 VDL 기본값 참고
//
// 제공 함수 (p = 대상 탭 page)
//   settle(ms)                 로딩 글자가 사라질 때까지 기다림
//   want(loc, ms)              요소가 생길 때까지 기다렸다가 loc 를 돌려줌 (없으면 오류)
//   text()                     body 글자 전체
//   hold(ms)                   말에 맞춰 멈춤 (= sleep)
//   go(path)                   커서 없이 주소로 이동 (촬영 밖 준비용)
//   navTo(label)               NAV 의 href 로 메뉴 링크를 찾아 가상 커서로 클릭, 주소가 맞을 때까지 다시 누름
//   btnIn(rowText, btnText)    rowText 줄 안의 btnText 버튼에 data-vd 표시를 붙이고 그 locator 를 돌려줌
//   openWith(loc, expect, ms)  눌러서 expect 글자가 안 보이면 한 번 더 누름 (이동 직후 첫 클릭이 씹힐 때)
//   closeDialog()              열린 창이 있으면 Esc, "Discard changes" 같은 확인이 뜨면 그 창 안의 버튼까지 누름
//   smoothTo(text, block)      스크롤 상자 안에서 글자가 있는 곳으로 부드럽게
//   stageFile()                FILE 을 ./artifacts 에 써 두고 경로를 돌려줌 (setInputFiles 용)
//   commit(loc, label)         데이터가 바뀌는 버튼. DRY 면 올려만 두고 DRY_STOP 마크 후 장면 끝, 아니면 클릭 + COMMIT 마크
//   preflight()                계정 이름·화면 언어·주소 확인, 아니면 ERROR 마크 후 멈춤. RESET_KEYS 지우기
//   resetKeys(keys)            sessionStorage 키 지우기 (장면 안에서 따로 부를 때)
//   fail(msg)                  ERROR 마크를 찍고 멈춤
//
// 조심
// - page.evaluate 안의 함수는 브라우저에서 돈다. 바깥 변수(VDL, MSG 등)가 안 보이므로 인자로 넘긴다:
//     p.evaluate(([a, b]) => ..., [a, b])
// - 체인 locator(loc.locator(...))나 ':has-text' 와 하위 선택자를 섞은 선택자는 이 REPL 에서 자주 안 먹는다.
//   줄 안의 버튼은 btnIn 처럼 DOM 에서 찾아 data-vd 표시를 붙이고 [data-vd="..."] 로 고른다.
// - commit() 을 try/catch 로 감싸지 않는다. DRY 멈춤 신호가 삼켜지면 다음 동작이 실제로 실행된다.

// ── 설정값 (앞에서 정의되지 않았으면 기본값) ───────────────
const VDL = {
  tab: typeof TAB === 'string' ? TAB : '',
  acctName: typeof ACCT_NAME === 'string' ? ACCT_NAME : '',
  base: typeof BASE === 'string' ? BASE.replace(/\/$/, '') : '',
  dry: typeof DRY !== 'undefined' ? !!DRY : false,
  msg: typeof MSG === 'string' ? MSG : '',
  fileName: typeof FILE_NAME === 'string' ? FILE_NAME : '',
  fileB64: typeof FILE_B64 === 'string' ? FILE_B64 : '',
  langRx: typeof LANG_RX !== 'undefined' && LANG_RX ? LANG_RX : null,
  nav: typeof NAV === 'object' && NAV ? NAV : {},
  resetKeys: typeof RESET_KEYS !== 'undefined' && Array.isArray(RESET_KEYS) ? RESET_KEYS : [],
  loadingRx: typeof LOADING_RX !== 'undefined' && LOADING_RX ? LOADING_RX : /Loading/,
  navScope: typeof NAV_SCOPE === 'string' ? NAV_SCOPE : 'nav',            // 메뉴 링크를 찾을 범위 선택자
  discardTexts: typeof DISCARD_TEXTS !== 'undefined' && Array.isArray(DISCARD_TEXTS)
    ? DISCARD_TEXTS : ['Discard changes', '변경 사항 삭제'],   // 닫기 확인 버튼 글자 (열린 창 안에서만 찾는다)
  dryClose: typeof DRY_CLOSE !== 'undefined' ? !!DRY_CLOSE : true,          // DRY_STOP 뒤 창 닫기
  settleMs: 30000,
  wantMs: 30000,
  navTries: 3,              // 서랍·창이 열려 있으면 첫 클릭은 그걸 닫기만 한다
  navWaitMs: 4000,
  openTries: 2,
};

// ── 순수 함수 ───────────────────────────────────────────
// 'https://app.example.com/a/b?x=1' → '/a/b'
const vdPathOf = (url) => { try { return new URL(url).pathname.replace(/\/$/, '') || '/'; } catch { return ''; } };
// 메뉴 경로와 지금 경로가 같은지 ('/tests' 와 '/tests/' 를 같게)
const vdSamePath = (a, b) => (a.replace(/\/$/, '') || '/') === (b.replace(/\/$/, '') || '/');
// 마크 라벨: 줄바꿈만 없앤다 (marks.py 는 마지막 토큰을 시각으로 읽어서 공백은 괜찮다)
const vdLabel = (s) => String(s).replace(/\s*\n\s*/g, ' ').slice(0, 120);
// preflight 판정: 문제 목록 (빈 배열이면 통과)
const vdPreflightProblems = ({ bodyText, url, acctName, langRx, base }) => {
  const out = [];
  if (acctName && !bodyText.includes(acctName)) out.push('계정이 다름: "' + acctName + '" 이 화면에 없음');
  if (langRx && !langRx.test(bodyText)) out.push('화면 언어가 다름: ' + langRx + ' 없음');
  if (base && !url.startsWith(base)) out.push('다른 사이트: ' + url);
  return out;
};

// ── 멈춤 신호 ───────────────────────────────────────────
class VdDryStop extends Error {
  constructor(label) { super('DRY_STOP ' + label); this.vdDryStop = true; this.label = label; }
}
const fail = (msg) => {
  vdMark('ERROR ' + vdLabel(msg));
  const e = new Error(msg);
  e.vdMarked = true;
  throw e;
};

// ── 탭 붙이기 ───────────────────────────────────────────
if (!VDL.tab) fail('TAB 없음: run.sh 의 TAB_<계정> 또는 config 의 tabId 를 채운다');
const p = await attachBrowserTab(VDL.tab);
await p.bringToFront();

// ── 기본 ────────────────────────────────────────────────
const hold = (ms) => sleep(ms);
const text = async () => (await p.locator('body').innerText());

// 화면이 다 그려질 때까지 (로딩 글자가 사라질 때까지)
const settle = async (ms = VDL.settleMs) => {
  const rx = VDL.loadingRx;
  const r = await vdWaitIdle(async () => !rx.test(await text()), ms, 500);
  await sleep(400);
  return r.ok;
};

// 요소가 생길 때까지 기다렸다가 그 locator 를 돌려준다 (이동 직후 목록이 늦게 그려질 때)
const want = async (loc, ms = VDL.wantMs) => {
  const r = await vdWaitIdle(async () => (await loc.count()) > 0, ms, 300);
  if (!r.ok) fail('want: 요소가 안 나타남 (' + ms + 'ms)');
  return loc;
};

// ── 이동 ────────────────────────────────────────────────
// 촬영 밖 이동 (커서 없이 주소로)
const go = async (path) => {
  await p.goto(VDL.base + path);
  await settle();
  await vdEnsure(p);
};

// 왼쪽 메뉴 클릭으로 이동. 글자로 찾으면 다른 링크가 걸려서 NAV 의 href 로 찾는다
const navTo = async (label) => {
  const path = VDL.nav[label];
  if (!path) fail('navTo: NAV 에 없는 메뉴 ' + label);
  const sc = VDL.navScope;
  const link = await want(p.locator(`${sc} a[href="${path}"], ${sc} a[href^="${path}?"], ${sc} a[href="${VDL.base}${path}"]`).first());
  const at = () => vdSamePath(vdPathOf(p.url()), path);
  for (let i = 0; i < VDL.navTries && !at(); i++) {
    await vdClick(p, link, { fx: 0.3 });
    await vdWaitIdle(async () => at(), VDL.navWaitMs, 200);
  }
  if (!at()) fail('navTo: 이동 안 됨 ' + label + ' (지금 ' + vdPathOf(p.url()) + ')');
  await settle();
  await vdEnsure(p);
};

// ── 요소 찾기 ───────────────────────────────────────────
// rowText 글자가 든 가장 가까운 줄 안의 btnText 버튼에 data-vd 표시를 붙이고 그 locator 를 돌려준다
// opts.contains: true 면 rowText 를 포함하는 글자도 줄로 본다 (기본은 글자 전체가 같을 때만)
let vdTagN = 0;
const btnIn = async (rowText, btnText, opts = {}) => {
  const tag = opts.tag || 'vd' + Date.now() + '_' + (vdTagN++);
  // 브라우저에서 도는 함수라 바깥 변수 대신 인자로 넘긴다
  const ok = await p.evaluate(([rt, bt, tg, contains]) => {
    const same = (s) => (contains ? s.includes(rt) : s === rt);
    const hits = [...document.querySelectorAll('body *')].filter((e) => e.childElementCount === 0 && same(e.textContent.trim()));
    for (const e of hits) {
      for (let a = e; a && a !== document.body; a = a.parentElement) {
        const b = [...a.querySelectorAll('button, [role=button], a')].find((x) =>
          x.textContent.trim() === bt || x.getAttribute('aria-label') === bt);
        if (b) { b.setAttribute('data-vd', tg); return true; }
      }
    }
    return false;
  }, [rowText, btnText, tag, !!opts.contains]);
  if (!ok) fail('btnIn: 못 찾음 ' + rowText + ' / ' + btnText);
  return p.locator(`[data-vd="${tag}"]`);
};

// 버튼을 눌러 창 열기. expect 글자가 안 보이면 한 번 더 누른다 (이동 직후 첫 클릭이 씹힐 때가 있음)
const openWith = async (loc, expect, ms = 6000) => {
  for (let i = 0; i < VDL.openTries; i++) {
    await vdClick(p, loc);
    const r = await vdWaitIdle(async () => (await text()).includes(expect), ms, 300);
    if (r.ok) { await sleep(300); return; }
  }
  fail('openWith: 창이 안 열림 (' + expect + ' 안 보임)');
};

// 창 닫기. 입력한 게 있으면 "Discard your changes?" 같은 확인이 뜨므로 확인 버튼까지 누른다
// 열린 창이 없으면 아무것도 하지 않는다. 확인 버튼은 열린 창 안에서만 찾는다 (페이지의 다른 버튼을 누르지 않게)
// 창은 [role=dialog] · [role=alertdialog] · <dialog open> 으로 본다. 이 표시가 없는 서랍은 직접 닫는다
const vdOpenDialogs = () => p.evaluate(() =>
  document.querySelectorAll('[role=dialog], [role=alertdialog], dialog[open]').length);
const closeDialog = async () => {
  if (!(await vdOpenDialogs())) return false;
  await p.keyboard.press('Escape');
  await sleep(500);
  if (!(await vdOpenDialogs())) return true;
  const tag = 'vdc' + Date.now() + '_' + (vdTagN++);
  const found = await p.evaluate(([texts, tg]) => {      // 바깥 변수 대신 인자로
    const dlgs = [...document.querySelectorAll('[role=dialog], [role=alertdialog], dialog[open]')].reverse();
    for (const d of dlgs) {
      const b = [...d.querySelectorAll('button')].find((x) => texts.includes(x.textContent.trim()));
      if (b) { b.setAttribute('data-vd', tg); return true; }
    }
    return false;
  }, [VDL.discardTexts, tag]);
  if (found) { await p.locator(`[data-vd="${tag}"]`).click(); await sleep(500); }
  if (await vdOpenDialogs()) { await p.keyboard.press('Escape'); await sleep(400); }   // 그래도 남은 창
  return true;
};

// 스크롤 상자 안에서 글자가 있는 곳으로 부드럽게 (서랍 안처럼 휠이 안 먹는 곳)
const smoothTo = async (txt, block = 'start') => {
  const ok = await p.evaluate(([t, b]) => {
    const el = [...document.querySelectorAll('body *')].find((e) => e.childElementCount === 0 && e.textContent.trim() === t);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: b });
    return !!el;
  }, [txt, block]);
  if (!ok) console.log('smoothTo: 글자 없음', txt);
  await sleep(900);
  return ok;
};

// ── 파일 ────────────────────────────────────────────────
// FILE 로 받은 파일을 repl 의 ./artifacts 에 써 두고 경로를 돌려준다 (repl 의 fs 는 여기에만 쓸 수 있다)
// 쓰기: await p.locator('input[type="file"]').first().setInputFiles(await stageFile());  (OS 파일 창 없음)
const stageFile = async () => {
  if (!VDL.fileB64) fail('stageFile: FILE 없음 (run.sh 에 FILE=<경로>)');
  await fs.mkdir('./artifacts', { recursive: true });
  const fp = './artifacts/' + (VDL.fileName || 'upload.bin');
  await fs.writeFile(fp, Buffer.from(VDL.fileB64, 'base64'));
  return fp;
};

// ── 데이터가 바뀌는 버튼 ────────────────────────────────
// DRY: 커서만 올리고 DRY_STOP 마크 → 장면 끝 (vdScene 이 받아서 창을 닫고 정상 종료)
// 실제: 클릭 + COMMIT 마크, true 를 돌려준다
const commit = async (loc, label) => {
  if (VDL.dry) {
    await vdHover(p, loc);
    vdMark('DRY_STOP ' + vdLabel(label));
    throw new VdDryStop(label);
  }
  await vdClick(p, loc);
  vdMark('COMMIT ' + vdLabel(label));
  return true;
};

// ── 확인 ────────────────────────────────────────────────
const resetKeys = async (keys = VDL.resetKeys) => {
  if (!keys.length) return;
  await p.evaluate((ks) => ks.forEach((k) => sessionStorage.removeItem(k)), keys);
  console.log('RESET', JSON.stringify(keys));
};

// 이 탭이 맞는 계정·언어·사이트인지. 아니면 ERROR 마크를 찍고 멈춘다
const preflight = async () => {
  const probs = vdPreflightProblems({ bodyText: await text(), url: p.url(), acctName: VDL.acctName,
    langRx: VDL.langRx, base: VDL.base });
  if (probs.length) fail('PREFLIGHT ' + probs.join(' / '));
  await resetKeys();
  console.log('PREFLIGHT ok', VDL.acctName || '(이름 확인 안 함)', VDL.dry ? 'DRY' : 'LIVE');
};

// ── 장면 감싸기 (run.sh 가 부른다) ──────────────────────
const vdScene = async (fn) => {
  try {
    await fn();
    vdMark('SCENE_END');
  } catch (e) {
    if (e && e.vdDryStop) {
      if (VDL.dryClose) await closeDialog();
      vdMark('SCENE_END DRY');
      return;
    }
    if (!(e && e.vdMarked)) vdMark('ERROR ' + vdLabel(e && e.message ? e.message : e));
    throw e;
  }
};
