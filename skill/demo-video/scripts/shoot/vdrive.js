// vdrive.js: 가상 마우스 + 실제 타이핑 드라이버 (aside repl 앞에 붙여 쓰는 prelude)
// 사용: SH=~/.claude/skills/demo-video/scripts/shoot
//       aside repl [--account <id>] "$(cat $SH/vdrive.js; echo '{'; cat tools/s1_scene.js; echo '}')"
//   - 장면 스크립트는 { } 로 감싼다 (여러 개를 이어 붙여도 const 이름이 겹치지 않게)
//   - 서비스와 무관한 드라이버다. 버튼 찾기·탭 ID 같은 서비스별 내용은 장면 스크립트(templates/scene.js)에 둔다.
//   - 제공 함수: vdEnsure · vdMove · vdHover · vdClick · vdClickAt · vdType · vdScroll · vdMark
//               vdCursorHide · vdCursorShow · vdWaitIdle
//               vdPlanPath (DOM 없는 경로 계획기, 테스트용으로도 씀)
//   - 이동·클릭 함수의 마지막 opts (모두 선택):
//       exact: true  끝점 흩어짐·클릭 전 흔들림 없이 정확히 (동기화 마커 등)
//       box          {x, y, width, height}. 끝점이 이 상자 안에 떨어지게 (vdClick·vdHover 는 자동)
//       w            표적 크기 px (Fitts 시간 계산용, 기본 min(상자 폭, 높이) 또는 TARGET_W)
//       seed         숫자를 주면 같은 궤적이 재현된다 (테스트용). 없으면 Math.random

// ── 설정값 ──────────────────────────────────────────────
const VD = {
  // 이동 시간: Fitts 법칙 MT = A + B·log2(D/W + 1), 여기에 로그정규 흔들림
  FITTS_A: 150,             // ms
  FITTS_B: 130,             // ms/bit
  MT_JITTER: 0.12,          // 로그정규 σ (같은 거리라도 매번 다른 시간)
  MOVE_MIN_MS: 250,
  MOVE_MAX_MS: 1400,
  TARGET_W: 32,             // 상자 없을 때 표적 크기 px
  SAMPLE_MS: 8,             // 궤적 샘플 간격 (재생은 rAF 에서 시간 보간)
  // 속도: 주 움직임(비대칭 종 모양) + 작은 교정 움직임 1~2개 (sigma-lognormal)
  PEAK_FRAC: 0.45,          // 주 움직임 안에서 최고 속도 시점 (평균, 0.5 미만이면 감속이 더 김)
  PEAK_SD: 0.03,
  SPEED_JITTER: [0.06, 0.14], // 주 움직임 속도에 섞는 느린 요동 (2~6Hz, 종 모양이 매끈하지 않게)
  REACH: [0.92, 0.98],      // 주 움직임이 덮는 거리 비율 (보통 조금 못 미침)
  OVERSHOOT_P: 0.2,         // 지나치는 확률 (긴 이동만)
  OVERSHOOT_MIN_D: 300,
  OVERSHOOT: [1.02, 1.06],
  AIM_ERR_RAD: 0.025,       // 주 움직임 방향 오차 (교정이 메움)
  CORR_TAIL: [0.16, 0.24],  // 교정이 차지하는 끝부분 시간 비율 (1번일 때)
  CORR_TAIL2: [0.24, 0.32], //   (2번일 때)
  CORR_START: [0.88, 1.0],  // 첫 교정이 시작하는 지점 (주 움직임 시간 대비, 꼬리와 겹침)
  TWO_CORR_P: 0.4,          // 교정 2번 확률 (짧은 이동은 절반)
  // 경로 모양
  BOW: [0.03, 0.12],        // 휨 (거리 대비)
  BOW_BIAS: 0.7,            // 오른손처럼 한쪽(왼쪽 위로 볼록)으로 휠 확률
  WOBBLE: 0.01,             // 느린 흔들림 진폭 (거리 대비, 가운데서 가장 큼)
  WOBBLE_CYCLES: [0.5, 1.8], //   경로 전체에 걸친 주기 수
  TREMOR_PX: [0.3, 0.8],    // 손 떨림 진폭
  TREMOR_HZ: [8, 12],
  // 끝점 흩어짐
  SCATTER_K: 1,             // 상자: σ = K · min(폭, 높이) / 4.133 (유효 폭 정의)
  BOX_MARGIN_PX: 3,         // 상자 안쪽 여백: min(3px, 15%)
  BOX_MARGIN_FRAC: 0.15,
  AT_SIGMA: 2.5,            // 상자 없는 좌표 클릭: σ px
  AT_MAX: 5,                //   최대 반지름 px
  SETTLE_PX: 0.8,           // 클릭 전 멈춤 동안 미끄러짐 σ (최대 2px)
  REAL_PATH: false,         // true 면 실제 마우스도 궤적을 따라감 (메뉴 위를 지나면 열릴 수 있어 기본은 끝점 한 번만)
  CLICK_PRESS_MS: 90,
  PRE_CLICK_MS: 160,        // 도착 후 클릭까지 멈춤 (이 동안 1~2px 흔들림)
  TYPE_MIN_MS: 55,          // 글자 사이 최소 간격
  TYPE_MAX_MS: 125,
  TYPE_SPACE_EXTRA: 70,     // 띄어쓰기 뒤 추가 멈춤
  TYPE_PUNCT_EXTRA: 160,    // 문장부호 뒤 추가 멈춤
  JAMO: true,               // 한글을 자모 조합 단계로 입력 (ㄱ→겨→견)
};

// ── 오버레이 커서 (페이지 안 DOM) ─────────────────────────
const vdEnsure = async (p) => {
  await p.evaluate(() => {
    if (document.getElementById('__vcur')) return;
    const st = document.createElement('style');
    st.id = '__vcur_style';
    st.textContent = `
#__vcur{position:fixed;left:0;top:0;width:26px;height:26px;z-index:2147483647;pointer-events:none;
  transform:translate(var(--x,960px),var(--y,540px));will-change:transform;filter:drop-shadow(0 1px 1.5px rgba(0,0,0,.45));}
#__vcur svg{position:absolute;left:-3px;top:-2px;transition:transform .09s ease-out;transform-origin:3px 2px;}
#__vcur.down svg{transform:scale(.86);}
.__vripple{position:fixed;z-index:2147483646;pointer-events:none;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;
  border:2px solid rgba(255,255,255,.85);background:rgba(255,255,255,.18);animation:__vr .45s ease-out forwards;}
@keyframes __vr{from{transform:scale(.3);opacity:1}to{transform:scale(1.25);opacity:0}}`;
    document.documentElement.appendChild(st);
    const c = document.createElement('div');
    c.id = '__vcur';
    c.innerHTML = `<svg width="24" height="30" viewBox="0 0 24 30"><path d="M3 2 L3 24 L8.6 18.8 L12.4 27.4 L16 25.8 L12.3 17.4 L19.8 17.4 Z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
    document.documentElement.appendChild(c);
    const pos = window.__vcpos || { x: innerWidth * 0.62, y: innerHeight * 0.55 };
    window.__vcpos = pos;
    c.style.setProperty('--x', pos.x + 'px'); c.style.setProperty('--y', pos.y + 'px');
  });
};

// ── 궤적 계획 (DOM 없음, Node 쪽에서 계산) ─────────────────
// 난수: seed 가 있으면 mulberry32, 없으면 Math.random
const vdRand = (seed) => {
  if (seed == null) return Math.random;
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0; let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};
const vdGauss = (R) => { let u = 0; while (u === 0) u = R(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * R()); };
const vdUni = (R, [a, b]) => a + R() * (b - a);
const vdClamp = (v, a, b) => Math.max(a, Math.min(b, v));
const vdPhi = (z) => { // 표준정규 누적분포 (Abramowitz-Stegun 7.1.26)
  const x = Math.abs(z) / Math.SQRT2, t = 1 / (1 + 0.3275911 * x);
  const e = 1 - t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429)))) * Math.exp(-x * x);
  return 0.5 * (1 + (z < 0 ? -e : e));
};

// 로그정규 움직임 하나 (Plamondon): ts 에 시작해 T 동안, 최고 속도가 pf 지점에 오는 진행률 함수 0→1
// 구간은 ±2.5σ. pf(σ) = (e^-σ² − e^-2.5σ) / (2·sinh 2.5σ) 는 σ 가 커질수록 작아지므로 이분법으로 σ 를 찾는다.
const vdLognormal = (ts, T, pf) => {
  const Z = 2.5, pfOf = (s) => (Math.exp(-s * s) - Math.exp(-Z * s)) / (2 * Math.sinh(Z * s));
  let lo = 0.005, hi = 1.2;
  for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2; if (pfOf(m) > pf) lo = m; else hi = m; }
  const sg = (lo + hi) / 2, mu = Math.log(T / (2 * Math.sinh(Z * sg))), t0 = ts - Math.exp(mu - Z * sg);
  const a = vdPhi(-Z), b = vdPhi(Z);
  return (t) => (t <= ts ? 0 : t >= ts + T ? 1 : (vdPhi((Math.log(t - t0) - mu) / sg) - a) / (b - a));
};

// 끝점 = 노린 점 + 2D 가우시안. 상자가 있으면 여백 안에 들 때까지 다시 뽑고, 그래도 안 되면 잘라 넣는다.
const vdScatter = (to, box, R) => {
  if (!box) {
    let ox = VD.AT_SIGMA * vdGauss(R), oy = VD.AT_SIGMA * vdGauss(R);
    const r = Math.hypot(ox, oy); if (r > VD.AT_MAX) { ox *= VD.AT_MAX / r; oy *= VD.AT_MAX / r; }
    return { x: to.x + ox, y: to.y + oy };
  }
  const sd = VD.SCATTER_K * Math.min(box.width, box.height) / 4.133;
  const mx = Math.min(VD.BOX_MARGIN_PX, box.width * VD.BOX_MARGIN_FRAC), my = Math.min(VD.BOX_MARGIN_PX, box.height * VD.BOX_MARGIN_FRAC);
  const inX = (x) => vdClamp(x, box.x + mx, box.x + box.width - mx), inY = (y) => vdClamp(y, box.y + my, box.y + box.height - my);
  for (let i = 0; i < 12; i++) {
    const x = to.x + sd * vdGauss(R), y = to.y + sd * vdGauss(R);
    if (x === inX(x) && y === inY(y)) return { x, y };
  }
  return { x: inX(to.x + sd * vdGauss(R) * 0.3), y: inY(to.y + sd * vdGauss(R) * 0.3) };
};

// from → to 궤적. 반환 { samples: [{t, x, y}] (t: ms, 첫 점 = from, 끝 점 = end), end, dur, meta }
const vdPlanPath = (from, to, opts = {}) => {
  const R = vdRand(opts.seed), G = () => vdGauss(R);
  const box = opts.box || null;
  const W = opts.w ?? (box ? Math.min(box.width, box.height) : VD.TARGET_W);
  const end = opts.exact ? { x: to.x, y: to.y } : vdScatter(to, box, R);
  const dx = end.x - from.x, dy = end.y - from.y, D = Math.hypot(dx, dy);
  if (D < 1) return { samples: [{ t: 0, x: from.x, y: from.y }, { t: VD.SAMPLE_MS, x: end.x, y: end.y }], end, dur: VD.SAMPLE_MS, meta: { corr: 0 } };

  // 1) 시간 (Fitts + 흔들림)
  const D0 = Math.hypot(to.x - from.x, to.y - from.y) || D;
  const mt = (VD.FITTS_A + VD.FITTS_B * Math.log2(D0 / W + 1)) * Math.exp(VD.MT_JITTER * G());
  const dur = vdClamp(mt, VD.MOVE_MIN_MS, VD.MOVE_MAX_MS);

  // 2) 주 움직임: 조금 못 미치거나(가끔 지나침) 방향도 살짝 틀린다
  const over = D > VD.OVERSHOOT_MIN_D && R() < VD.OVERSHOOT_P;
  const reach = vdUni(R, over ? VD.OVERSHOOT : VD.REACH), ang = VD.AIM_ERR_RAD * G();
  const ux = dx / D, uy = dy / D, ca = Math.cos(ang), sa = Math.sin(ang);
  const L = reach * D, vx = L * (ux * ca - uy * sa), vy = L * (ux * sa + uy * ca);
  const nx = -vy / L, ny = vx / L; // 주 움직임에 수직인 단위 벡터
  const nC = R() < (D > 250 ? VD.TWO_CORR_P : VD.TWO_CORR_P / 2) ? 2 : 1;
  const tail = dur * vdUni(R, nC === 2 ? VD.CORR_TAIL2 : VD.CORR_TAIL);
  const T1 = (dur - tail) / vdUni(R, VD.CORR_START);
  let pf1 = VD.PEAK_FRAC + VD.PEAK_SD * G();
  pf1 = vdClamp(pf1 > 0.495 ? 0.99 - pf1 : pf1, 0.33, 0.495); // 0.5 넘으면 접어서 한 값에 몰리지 않게
  const f1 = vdLognormal(0, T1, pf1);

  // 3) 경로 모양: 휨(오른손 쪽 치우침) + 비대칭 + 느린 흔들림 (양 끝 0)
  let side = (nx * -0.6 + ny * -0.8) >= 0 ? 1 : -1; // 왼쪽 위로 볼록한 쪽
  if (R() > VD.BOW_BIAS) side = -side;
  const bow = side * vdUni(R, VD.BOW) * L, skew = vdUni(R, [-0.5, 0.5]);
  const waves = Array.from({ length: 2 + (R() < 0.5 ? 1 : 0) }, () => ({ a: VD.WOBBLE * L * vdUni(R, [0.3, 1]) * (R() < 0.5 ? -1 : 1), f: vdUni(R, VD.WOBBLE_CYCLES), ph: R() * 2 * Math.PI }));
  const off = (s) => bow * 4 * s * (1 - s) * (1 + skew * (2 * s - 1))
    + Math.sin(Math.PI * s) * waves.reduce((acc, w) => acc + w.a * Math.sin(2 * Math.PI * w.f * s + w.ph), 0);

  // 4) 교정 움직임 1~2개: 주 움직임 꼬리와 겹쳐 시작, 남은 오차를 메워 정확히 end 에서 끝남
  let rx = end.x - (from.x + vx), ry = end.y - (from.y + vy), ts = dur - tail;
  const subs = [];
  for (let i = 0; i < nC; i++) {
    const last = i === nC - 1, Tc = last ? dur - ts : (dur - ts) * vdUni(R, [0.55, 0.75]);
    const k = last ? 1 : vdUni(R, [0.65, 0.9]), e = last ? 0 : 0.15 * G();
    const cx = k * (rx * Math.cos(e) - ry * Math.sin(e)), cy = k * (rx * Math.sin(e) + ry * Math.cos(e));
    subs.push({ f: vdLognormal(ts, Tc, vdClamp(0.45 + 0.03 * G(), 0.38, 0.49)), cx, cy });
    rx -= cx; ry -= cy;
    ts += Tc * vdUni(R, [0.5, 0.8]);
  }

  // 5) 손 떨림 8~12Hz (진폭이 천천히 변함, 시작·끝 40ms 에서 0으로)
  const tr = { a: vdUni(R, VD.TREMOR_PX), fx: vdUni(R, VD.TREMOR_HZ), fy: vdUni(R, VD.TREMOR_HZ), px: R() * 6.283, py: R() * 6.283, pm: R() * 6.283 };
  const trem = (t, ph, f) => {
    const env = vdClamp(Math.min(t, dur - t) / 40, 0, 1), s = t / 1000;
    return env * tr.a * (0.75 + 0.25 * Math.sin(2 * Math.PI * 0.9 * s + tr.pm)) * Math.sin(2 * Math.PI * f * s + ph);
  };

  // 6) 주 움직임 속도에 느린 요동을 곱해 다시 적분 (시작 0, 끝 1 은 그대로, 뒤로 가지 않음)
  const T = []; for (let t = 0; ; t = Math.min(dur, t + VD.SAMPLE_MS)) { T.push(t); if (t >= dur) break; }
  const amp = vdUni(R, VD.SPEED_JITTER), jit = [0, 1].map(() => ({ f: vdUni(R, [2, 6]), ph: R() * 6.283 }));
  const prog = [0];
  for (let i = 1; i < T.length; i++) {
    const tm = (T[i] + T[i - 1]) / 2000, n = jit.reduce((acc, j) => acc + (amp / 2) * Math.sin(2 * Math.PI * j.f * tm + j.ph), 0);
    prog.push(prog[i - 1] + (f1(T[i]) - f1(T[i - 1])) * (1 + n));
  }
  const pEnd = prog[prog.length - 1];

  const samples = T.map((t, i) => {
    const s = prog[i] / pEnd, o = off(s);
    let x = from.x + s * vx + o * nx + trem(t, tr.px, tr.fx), y = from.y + s * vy + o * ny + trem(t, tr.py, tr.fy);
    for (const c of subs) { const q = c.f(t); x += q * c.cx; y += q * c.cy; }
    return { t, x, y };
  });
  samples[0] = { t: 0, x: from.x, y: from.y };
  samples[samples.length - 1] = { t: dur, x: end.x, y: end.y }; // 부동소수 오차 없이 정확히
  return { samples, end, dur, meta: { T1, pf1, corr: nC, over, reach, W, D, D0 } };
};

// 클릭 전 멈춤: 1~2px 미끄러짐 + 떨림. 마지막 점(정수 px)이 클릭 좌표다 (상자 여백 안).
const vdPlanSettle = (pos, ms, opts = {}) => {
  const R = vdRand(opts.seed), box = opts.box || null;
  let gx = VD.SETTLE_PX * vdGauss(R), gy = VD.SETTLE_PX * vdGauss(R);
  const r = Math.hypot(gx, gy); if (r > 2) { gx *= 2 / r; gy *= 2 / r; }
  let end = { x: Math.round(pos.x + gx), y: Math.round(pos.y + gy) }; // 정수 px: click 이벤트의 clientX/Y 와 커서 끝이 정확히 같게
  if (box) {
    const mx = Math.min(VD.BOX_MARGIN_PX, box.width * VD.BOX_MARGIN_FRAC), my = Math.min(VD.BOX_MARGIN_PX, box.height * VD.BOX_MARGIN_FRAC);
    end = { x: vdClamp(end.x, box.x + mx, box.x + box.width - mx), y: vdClamp(end.y, box.y + my, box.y + box.height - my) };
  }
  const a = vdUni(R, [0.2, 0.4]), f = vdUni(R, VD.TREMOR_HZ), ph = R() * 6.283;
  const samples = [];
  for (let t = 0; ; t = Math.min(ms, t + VD.SAMPLE_MS)) {
    const u = t / ms, k = u * u * (3 - 2 * u), w = a * Math.sin(Math.PI * u) * Math.sin(2 * Math.PI * f * t / 1000 + ph);
    samples.push({ t, x: pos.x + (end.x - pos.x) * k + w, y: pos.y + (end.y - pos.y) * k + w * 0.7 });
    if (t >= ms) break;
  }
  samples[0] = { t: 0, x: pos.x, y: pos.y };
  samples[samples.length - 1] = { t: ms, x: end.x, y: end.y };
  return { samples, end, dur: ms };
};

// 페이지에서 rAF 로 재생 (경과 시간으로 보간). 마지막 프레임은 마지막 샘플 그대로.
const vdPlay = (p, samples) => p.evaluate((S) => new Promise((res) => {
  const c = document.getElementById('__vcur');
  const put = (x, y) => { if (c) { c.style.setProperty('--x', x + 'px'); c.style.setProperty('--y', y + 'px'); } window.__vcpos = { x, y }; };
  const last = S[S.length - 1], t0 = performance.now();
  let i = 0;
  const step = (now) => {
    const t = now - t0;
    if (t >= last.t) { put(last.x, last.y); res(); return; }
    while (S[i + 1].t <= t) i++;
    const a = S[i], b = S[i + 1], k = (t - a.t) / (b.t - a.t || 1);
    put(a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k);
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}), samples);

// 사람 손처럼 이동. 실제 마우스는 끝점에서 한 번만 움직인다 (REAL_PATH 참고). 반환: 실제 도착점
const vdMove = async (p, x, y, opts = {}) => {
  await vdEnsure(p);
  const from = await p.evaluate(() => window.__vcpos);
  const plan = vdPlanPath(from, { x, y }, opts);
  const play = vdPlay(p, plan.samples);
  if (VD.REAL_PATH) {
    const t0 = Date.now();
    for (let i = 4; i < plan.samples.length - 1; i += 4) {
      const s = plan.samples[i], wait = s.t - (Date.now() - t0);
      if (wait > 0) await sleep(wait);
      await p.mouse.move(s.x, s.y);
    }
  }
  await play;
  await p.mouse.move(plan.end.x, plan.end.y); // 실제 hover 상태
  return plan.end;
};

const vdBox = async (p, loc) => {
  await loc.scrollIntoViewIfNeeded().catch(() => {});
  const b = await loc.boundingBox();
  if (!b) throw new Error('vdBox: no bounding box');
  return b;
};

// 요소 중심(또는 fx, fy 비율 지점) 근처로 이동. 끝점은 요소 안에 떨어진다. 반환: 실제 도착점
const vdHover = async (p, loc, fx = 0.5, fy = 0.5, opts = {}) => {
  const b = await vdBox(p, loc);
  return vdMove(p, b.x + b.width * fx, b.y + b.height * fy, { box: b, ...opts });
};

// 이동 → 멈춤(1~2px 흔들림) → 물결 + 실제 클릭. 클릭 좌표 = 그려진 커서 끝 좌표. 반환: 클릭 좌표
const vdClickAt = async (p, x, y, opts = {}) => {
  let at = await vdMove(p, x, y, opts);
  if (opts.exact) await sleep(VD.PRE_CLICK_MS);
  else {
    const st = vdPlanSettle(at, VD.PRE_CLICK_MS, { box: opts.box, seed: opts.seed == null ? undefined : opts.seed + 1 });
    await vdPlay(p, st.samples);
    at = st.end;
    await p.mouse.move(at.x, at.y); // 흔들린 뒤 위치로 실제 마우스도 맞춤 (1~2px)
  }
  await p.evaluate(({ x, y }) => {
    document.getElementById('__vcur')?.classList.add('down');
    const r = document.createElement('div'); r.className = '__vripple';
    r.style.left = x + 'px'; r.style.top = y + 'px';
    document.documentElement.appendChild(r); setTimeout(() => r.remove(), 600);
  }, at);
  if (opts.double) { await p.mouse.dblclick(at.x, at.y); }
  else { await p.mouse.down(); await sleep(VD.CLICK_PRESS_MS); await p.mouse.up(); }
  await p.evaluate(() => document.getElementById('__vcur')?.classList.remove('down'));
  return at;
};

const vdClick = async (p, loc, opts = {}) => {
  const b = await vdBox(p, loc);
  const fx = opts.fx ?? 0.5, fy = opts.fy ?? 0.5;
  return vdClickAt(p, b.x + b.width * fx, b.y + b.height * fy, { box: b, ...opts });
};

// ── 타이핑 ──────────────────────────────────────────────
const CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
const JUNG_BASE = { 9: 8, 10: 8, 11: 8, 14: 13, 15: 13, 16: 13, 19: 18 }; // 복합 모음 → 첫 모음 (ㅘ→ㅗ 등)
const JONG_BASE = { 3: 1, 5: 4, 6: 4, 9: 8, 10: 8, 11: 8, 12: 8, 13: 8, 14: 8, 15: 8, 18: 17 }; // 겹받침 → 첫 받침
const hangulSteps = (ch) => {
  const code = ch.charCodeAt(0) - 0xac00;
  if (code < 0 || code > 11171) return [ch];
  const cho = Math.floor(code / 588), jung = Math.floor((code % 588) / 28), jong = code % 28;
  const mk = (j, g) => String.fromCharCode(0xac00 + cho * 588 + j * 28 + g);
  const steps = [CHO[cho]];
  if (JUNG_BASE[jung] !== undefined) steps.push(mk(JUNG_BASE[jung], 0));
  steps.push(mk(jung, 0));
  if (jong) { if (JONG_BASE[jong] !== undefined) steps.push(mk(jung, JONG_BASE[jong])); steps.push(mk(jung, jong)); }
  return steps;
};
const rnd = (a, b) => a + Math.random() * (b - a);

const vdType = async (p, text) => {
  for (const ch of text) {
    const steps = VD.JAMO ? hangulSteps(ch) : [ch];
    for (let i = 0; i < steps.length; i++) {
      if (i > 0) await p.keyboard.press('Backspace');
      await p.keyboard.insertText(steps[i]);
      if (i < steps.length - 1) await sleep(rnd(VD.TYPE_MIN_MS * 0.6, VD.TYPE_MAX_MS * 0.6));
    }
    let d = rnd(VD.TYPE_MIN_MS, VD.TYPE_MAX_MS);
    if (ch === ' ') d += VD.TYPE_SPACE_EXTRA;
    if (/[.,!?]/.test(ch)) d += VD.TYPE_PUNCT_EXTRA;
    await sleep(d);
  }
};

// 스크롤 (휠 이벤트로 실제처럼)
const vdScroll = async (p, dy, steps = 8) => {
  for (let i = 0; i < steps; i++) { await p.mouse.wheel(0, dy / steps); await sleep(28); }
};

const vdMark = (label) => console.log('MARK', label, Date.now());

// ── 보조 함수 (추가) ────────────────────────────────────
// 커서 숨기기/보이기: 전체 화면 스틸, 동기화 마커 직전 등 커서가 화면에 없어야 할 때
const vdCursorHide = async (p) => {
  await p.evaluate(() => { const c = document.getElementById('__vcur'); if (c) c.style.visibility = 'hidden'; });
};
const vdCursorShow = async (p) => {
  await vdEnsure(p);
  await p.evaluate(() => { const c = document.getElementById('__vcur'); if (c) c.style.visibility = 'visible'; });
};

// 조건이 참이 될 때까지 기다리기 (폴링). fn 은 async 가능, 참 같은 값을 돌려주면 끝.
// 반환: { ok, value, ms }. 시간 초과면 ok:false (예외를 던지지 않으니 호출부에서 판단)
// aside repl 한 번의 호출은 120초 제한이 있으므로 timeoutMs 는 100000 이하로 쓴다.
const vdWaitIdle = async (fn, timeoutMs = 60000, intervalMs = 1000) => {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    let v = null;
    try { v = await fn(); } catch (e) { v = null; }
    if (v) return { ok: true, value: v, ms: Date.now() - t0 };
    await sleep(intervalMs);
  }
  return { ok: false, value: null, ms: Date.now() - t0 };
};
