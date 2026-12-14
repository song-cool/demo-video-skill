// sync.js: 비교 영상용 동기화 마커 (aside repl 스니펫)
// 여러 탭(pane)에 동시에 1초 동안 "검은 화면 + 큰 흰 라벨"을 띄우고, 띄운 시각(epoch ms)을 출력한다.
// 녹화본에서 sync_find.py 로 이 검은 구간을 찾아 각 pane 의 시간을 맞춘다.
//
// 사용 (SH=~/.claude/skills/demo-video/scripts/shoot):
//   aside repl [--account <id>] "{ const SYNC_TABS = ['<targetIdA>', '<targetIdB>']; const SYNC_LABEL = 'SYNC 1';
//     $(cat $SH/sync.js) }" 2>&1 | command grep -E 'SYNC|"sync"|rror' | tee -a evidence/<take>_marks.txt
//   - 선택: const SYNC_MS = 1000;  (표시 시간)
//   - 출력: `SYNC <LABEL> <epochMs>`  (epochMs = 가장 먼저 뜬 pane 의 시각 = min) + 상세 JSON 한 줄
//   - marks.py 가 SYNC 줄도 읽는다 → 원본 몇 초인지 표로 나온다.
// - 장면 스크립트 안에서 쓰려면 이 파일을 vdrive.js 뒤에 붙이고 vdSync(ids, label, ms) 를 직접 부른다.
// - 오버레이는 페이지 안 DOM(position:fixed) 이라 브라우저 상단 바는 검게 안 된다 → sync_find.py 에 --crop 으로 페이지 영역만 준다.

// ── 설정값 ──────────────────────────────────────────────
const SYNC_DEFAULT_MS = 1000;
const SYNC_FONT = 'bold 160px/1 -apple-system, "Pretendard", sans-serif';

const vdSync = async (ids, label, ms = SYNC_DEFAULT_MS) => {
  // 모든 pane 을 먼저 붙여 둔다 (attach 시간이 표시 시각 차이에 섞이지 않게)
  const pages = await Promise.all(ids.map((id) => attachBrowserTab(id)));
  const show = (p) => p.evaluate(({ L, F }) => {
    document.getElementById('__sync_overlay')?.remove();
    const d = document.createElement('div');
    d.id = '__sync_overlay';
    d.style.cssText = `position:fixed;inset:0;z-index:2147483647;background:#000;color:#fff;display:flex;` +
      `align-items:center;justify-content:center;font:${F};pointer-events:none;`;
    d.textContent = L;
    document.documentElement.appendChild(d);
    return Date.now();
  }, { L: label, F: SYNC_FONT });
  const shown = await Promise.all(pages.map(show));
  await sleep(ms);
  await Promise.all(pages.map((p) => p.evaluate(() => document.getElementById('__sync_overlay')?.remove()).catch(() => {})));
  const epochMs = Math.min(...shown);
  console.log('SYNC', label, epochMs);
  console.log(JSON.stringify({ sync: label, epochMs, panes: Object.fromEntries(ids.map((id, i) => [id, shown[i]])),
    spreadMs: Math.max(...shown) - epochMs }));
  return epochMs;
};

if (typeof SYNC_TABS !== 'undefined') {
  await vdSync(SYNC_TABS, typeof SYNC_LABEL !== 'undefined' ? SYNC_LABEL : 'SYNC',
    typeof SYNC_MS !== 'undefined' ? SYNC_MS : SYNC_DEFAULT_MS);
}
