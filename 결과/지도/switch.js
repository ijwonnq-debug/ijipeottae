// 갈아타기 계산(지금 집 → 옮겨 갈 단지), 지역별 규제·조건, 필수 확인(내 조건) — 리포트·분양권 화면 공용.
// 페이지가 먼저 준비할 것: esc, section(minTier, title, desc, body), fmt.js(money·pct), chart.js(lineChart), combo.js, valuation.js, presale.js, rules.js.
// 사용: switchInit(옮겨 갈 단지) 한 뒤 화면 HTML에 ${switchSection()} ${costsSection()} 를 넣는다.
// ── 갈아타기: 지금 집 → 옮겨 갈 단지 ──
// 옮겨 갈 단지 = switchInit()으로 받은 단지(리포트·분양권 화면에서 지금 보는 단지)로 채워 둔다(바꿀 수 있음). 지금 집은 사용자가 먼저 종류를 고른다:
// 서비스 지역 아파트(검색) / 다른 지역 집·아파트 아닌 집(시세 자료 없음 → 가격·규제 여부 직접) / 집 없음(무주택 계산).
const SW_V = window.VALUATION;
const GROUP_ORDER = Object.keys(SW_V.meta.groups).sort((a, b) => a.localeCompare(b, 'ko'));  // 생활권 ㄱㄴㄷ 순
const PICK = SW_V.complexes.filter(c => c.series.length >= 4)
  .sort((a, b) => GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group) || a.name.localeCompare(b.name, 'ko'));
const PAIR = { home: null, cur: null, to: null, curAdj: null };  // home: 'list' | 'other' | 'none', curAdj: 다른 지역 집이 규제지역인지 'yes'|'no'|'unknown'
const PY84_ = 84 / 3.3058;
const est84 = c => Math.round((c.latest || c.series[c.series.length - 1])[1] * PY84_ / 1000) * 1000;  // 최근 분기 평당가로 어림한 84㎡ 가격(만원)
// 옮겨 갈 단지에는 분양권 거래 단지와 분양 전(공고만 있는) 단지도 넣는다. 매매 추이가 없어 가격 차이만 비교한다.
const near84 = list => list.reduce((b, t) => !b || Math.abs(t.area - 84) < Math.abs(b.area - 84) ? t : b, null);
const PRE = window.PRESALE || { complexes: [], upcoming: [] };
const EXTRA = [
  ...PRE.complexes.map(c => { const t = near84(c.types.filter(t => t.recentMedian)); return t && { kind: 'presale', name: c.name, group: c.group, address: c.address,
    est: { area: Math.round(t.area), price: t.recentMedian, basis: `최근 3개월 분양권 거래 중위(${t.recentN}건)` } }; }),
  ...(PRE.upcoming || []).map(u => { const t = near84(u.types.map(([area, price]) => ({ area, price }))); return t && { kind: 'upcoming', name: u.name, group: u.group, address: u.address,
    est: { area: t.area, price: t.price, basis: `분양가(최고) · 공고 ${u.noticeDate}` } }; }),
].filter(Boolean);
const KIND = { presale: '분양권', upcoming: '분양 전' };
const item = c => ({ ref: c, label: c.name, group: c.group, tag: c === TARGET ? '★ 지금 보는 단지' : KIND[c.kind] || '',
  sub: c.kind ? `${c.address.split(' ').slice(-2).join(' ')} · 전용 ${c.est.area}㎡ ${money(c.est.price)}` : c.address.split(' ').slice(-2).join(' ') });
const byGroup = (a, b) => GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group) || (a.ref.kind ? 1 : 0) - (b.ref.kind ? 1 : 0) || a.label.localeCompare(b.label, 'ko');
// 목록은 그릴 때 만든다(★ 표시가 지금 보는 단지를 따라가게). 보는 단지가 목록 조건(분기 4개)에 못 미쳐도 옮겨 갈 단지 목록에는 넣는다.
const curItems = () => PICK.map(item).sort(byGroup);
const toItems = () => [...new Set([TARGET, ...PICK, ...EXTRA])].filter(Boolean).map(item).sort(byGroup);
let TARGET = null;
// 옮겨 갈 단지를 정한다. 같은 단지로 다시 부르면(화면 다시 그리기) 사용자가 고른 내용을 지우지 않는다.
function switchInit(t) {
  if (TARGET === t) return;
  TARGET = t; PAIR.to = t; MY.priceTouched = false;
}
// 분양권 화면에서 고른 단지 → 옮겨 갈 단지 항목. kind 'presale'(분양권 거래 중, 최근 3개월 거래 평형 없으면 null) · 'upcoming'(분양 전, 분양가 기준)
const presaleTarget = (name, kind = 'presale') => EXTRA.find(e => e.kind === kind && e.name === name) || null;
const HOME = [['list', '서울·수원·화성·오산 아파트'], ['other', '다른 지역 집 · 아파트 아닌 집'], ['none', '집이 없어요 (무주택·전월세)']];
function setHome(v) {
  PAIR.home = v;
  if (v === 'none') MY.houses = '0'; else if (MY.houses === '0') MY.houses = null;  // 집이 있다고 골랐으면 '무주택' 답은 지운다
  drawSwitch();
}
// 지금 집의 지역 조건. 목록 단지는 규칙표, 다른 지역 집은 사용자가 고른 규제 여부, 무주택은 없음.
function fromReg() {
  if (PAIR.home === 'list') return R.regions[PAIR.cur.group];
  return { 규제지역: PAIR.curAdj === 'yes', 토허구역: false, manual: PAIR.home === 'other', none: PAIR.home === 'none' };
}
const homeName = () => PAIR.home === 'list' ? `${esc(PAIR.cur.name)} (${esc(PAIR.cur.group)})` : PAIR.home === 'other' ? '다른 지역·아파트 아닌 집' : '없음 (무주택)';
// 받침에 따라 은/는
const eunNeun = w => { const ch = w.charCodeAt(w.length - 1); return ch >= 0xAC00 && ch <= 0xD7A3 ? ((ch - 0xAC00) % 28 ? '은' : '는') : '은(는)'; };
console.assert(eunNeun('캐슬') === '은' && eunNeun('자이') === '는' && eunNeun('SK') === '은(는)', 'eunNeun');

function pairHtml(A, B) {
  if (A === B) return '<p class="muted">현재 단지와 옮겨 갈 단지가 같습니다. 둘 중 하나를 다른 단지로 고르세요.</p>';
  if (B.kind) {
    const a = est84(A), b = B.est.price, d = b - a;
    return `<p class="summary">${esc(A.name)} 84㎡를 지금 시세(약 ${money(a)})로 팔면, ${esc(B.name)} 전용 ${B.est.area}㎡ ${B.kind === 'presale' ? '분양권 최근 거래가' : '분양가'} ${money(b)}보다 <b>${money(Math.abs(d))} ${d > 0 ? '모자랍니다' : '남습니다'}</b>.</p>
      <p class="desc">${KIND[B.kind]} 단지는 매매 실거래 추이가 없어 평소와 비교하는 타이밍 그래프 대신 <b>지금 가격 차이</b>만 보여줍니다. 현재 단지 가격은 최근 분기 평당가로 어림한 84㎡ 값이고, 옮겨 갈 단지 가격은 ${esc(B.est.basis)}입니다.${B.kind === 'upcoming' ? ' 분양가로 사려면 청약에 당첨돼야 합니다.' : ''}</p>`;
  }
  const bq = Object.fromEntries(B.series.map(s => [s[0], s[1]]));
  const pair = A.series.filter(s => bq[s[0]]).map(s => [s[0], (s[1] / bq[s[0]] - 1) * 100]);  // 현재 단지가 옮겨 갈 단지보다 몇 % 높은지
  if (pair.length < 2) return '<p class="muted">두 단지 모두 거래가 있는 분기가 부족합니다.</p>';
  const avg = pair.reduce((a, p) => a + p[1], 0) / pair.length, now = pair[pair.length - 1][1];
  // 차이가 100% 이상이면 배수(소수 한 자리)로 쓴다 (CLAUDE.md 4장)
  const big = v => v >= 100, x = v => (1 + v / 100).toFixed(1);
  const hl = v => `${Math.abs(pct(v))}% ${pct(v) >= 0 ? '높' : '낮'}`;
  const nowTxt = big(now) ? `<b>${x(now)}배</b> 수준으로` : `<b>${hl(now)}게</b>`;
  const avgTxt = big(avg) ? `${x(avg)}배 수준이었습니다` : `${hl(avg)}았습니다`;
  return `<p class="summary">${esc(A.name)}${eunNeun(A.name)} 지금 ${esc(B.name)}보다 평당가가 ${nowTxt} 거래되고, 평소에는 ${avgTxt}. 그래서 지금은 평소보다 <b>옮기기에 ${now > avg ? '유리한' : '불리한'}</b> 구간입니다.</p>` +
    lineChart(pair, { avg, avgLabel: '평소', fmt: v => `${pct(v) > 0 ? '+' : ''}${pct(v)}%` }) +
    `<p class="desc">현재 단지 평당가가 옮겨 갈 단지보다 몇 % 높게(+)·낮게(−) 거래됐는지입니다. 선이 빨간 점선(평소)보다 위면, 지금 집을 팔아 옮겨 갈 집을 사기가 평소보다 수월한 때입니다. 과거 패턴 기준이며 앞으로를 뜻하지 않습니다.</p>`;
}

function pairBody() {
  if (!PAIR.home) return '<p class="muted">먼저 위에서 지금 사는 집을 골라 주세요.</p>';
  if (PAIR.home === 'none') return '<p class="desc">팔 집이 없으니 타이밍 비교 대신, 아래 <b>필수 확인 사항</b>에서 무주택 기준 대출·취득세·필요한 현금을 보여드려요.</p>';
  if (PAIR.home === 'other') return `<p class="desc">이 집은 앱에 실거래 추이가 없어 타이밍 그래프는 그릴 수 없어요. 아래 <b>필수 확인 사항</b>에서 지금 집 팔 가격을 직접 맞추면 필요한 현금을 계산합니다. 빌라·단독은 물론 주거용 오피스텔도 세금에서 주택 수에 들어갈 수 있어요.</p>`;
  if (!PAIR.cur) return '<p class="muted">지금 사는 단지를 검색해 고르면, 두 단지 가격 차이가 평소보다 지금 유리한지 보여드려요.</p>';
  return pairHtml(PAIR.cur, PAIR.to);
}

function drawSwitch() {
  const box = document.getElementById('switch'); if (!box) return;
  const btn = (on, js, label) => `<button type="button" aria-pressed="${on}" onclick="${js}">${label}</button>`;
  box.innerHTML = `
    <div class="q"><div class="qt">지금 사는 집은 어떤 집인가요?</div>
      <div class="qw">옮겨 갈 단지는 지금 보고 계신 <b>${esc(TARGET.name)}</b>로 넣어 두었어요. 지금 집에 따라 비교할 수 있는 내용이 달라집니다.</div>
      <div class="chips">${HOME.map(([v, l]) => btn(PAIR.home === v, `setHome('${v}')`, l)).join('')}</div></div>
    ${PAIR.home === 'other' ? `<div class="q"><div class="qt">지금 집이 있는 곳이 규제지역(조정대상지역)인가요?</div>
      <div class="qw">두 집이 모두 규제지역이면 지금 집을 팔아야 하는 세금 기한이 3년에서 2년으로 줄어듭니다. 모르면 비규제로 계산하고 표시해 둘게요.</div>
      <div class="chips">${[['yes', '예'], ['no', '아니요'], ['unknown', '모르겠어요']].map(([v, l]) => btn(PAIR.curAdj === v, `PAIR.curAdj='${v}';drawSwitch()`, l)).join('')}</div></div>` : ''}
    <div class="pairsel">
      ${PAIR.home === 'list' ? '<label><span>지금 사는 단지 (팔 집)</span><div id="pickCur"></div></label>' : ''}
      <label><span>옮겨 갈 단지 (살 집)</span><div id="pickTo"></div></label>
    </div>
    <p class="muted" style="font-size:12px;margin:4px 0 0">칸을 누르고 단지 이름이나 동 이름을 치면 바로 찾아집니다(초성 'ㄷㅌ'도 됨). 옮겨 갈 단지에는 <b>분양권</b>·<b>분양 전</b> 단지도 있습니다.</p>
    <div id="pair" style="margin-top:12px">${pairBody()}</div>`;
  if (PAIR.home === 'list') combo(box.querySelector('#pickCur'), { items: curItems(), value: curItems().find(i => i.ref === PAIR.cur) || null, placeholder: '지금 사는 단지 이름 검색',
    onPick: it => { PAIR.cur = it.ref; MY.priceTouched = false; drawSwitch(); } });
  const TO = toItems();
  combo(box.querySelector('#pickTo'), { items: TO, value: TO.find(i => i.ref === PAIR.to), onPick: it => { PAIR.to = it.ref; MY.priceTouched = false; drawSwitch(); } });
  drawCosts();
}

function switchSection() {
  setTimeout(drawSwitch);
  return section(2, '갈아타기 타이밍 · 지금 집 → 옮겨 갈 단지',
    '지금 사는 집을 팔고 다른 단지를 사려는 분을 위한 비교입니다. 두 단지 평당가 차이가 평소보다 지금 유리한지, 옮기려면 현금이 얼마나 필요한지 봅니다.',
    '<div id="switch"></div>');
}

// ── 갈아타기 조건(대출·규제·세금): rules.js(조회설정/갈아타기_규칙.json)를 읽는다 ──
const R = window.RULES;
const PY84 = 84 / 3.3058;  // 전용 84㎡ = 약 25.4평. 평당가로 84㎡ 가격을 어림한다
const STATUS = { 공식: '법령·공식 발표 확인', 보도: '언론 보도 확인(원문 미확인)', 확인필요: '출처끼리 다름 · 확인 필요' };
const badge = st => `<span class="tier ${st === '공식' ? 't0' : st === '보도' ? 't1' : 't2'}" title="${esc(STATUS[st])}">${esc(st)}</span>`;
const eokStr = money;  // 금액 표기 (fmt.js)

function loanLimit(price, reg) {  // price, 결과 모두 만원. 1주택자가 처분 조건으로 받는 경우(무주택과 같은 LTV)
  const byLtv = price * (reg.규제지역 ? R.loan.ltv.규제지역 : R.loan.ltv.비규제지역) / 100;
  // 수도권 또는 규제지역이면 시가 구간별 상한(비규제 수도권도 포함)
  const cap = (reg.수도권 || reg.규제지역) ? R.loan.cap.구간.find(([upTo]) => upTo === null || price <= upTo)[1] : Infinity;
  return Math.min(byLtv, cap);
}
function acqTax(price) {  // 1주택(일시적 2주택 포함) 취득세 본세, 만원
  const e = price / 1e4, rate = e <= 6 ? 1 : e <= 9 ? e * 2 / 3 - 3 : 3;
  return { rate: Math.round(rate * 100) / 100, tax: price * rate / 100 };
}
// 자체 점검: 규칙표 숫자가 바뀌면 같이 고쳐야 하는 기준값
console.assert(acqTax(60000).rate === 1 && acqTax(75000).rate === 2 && acqTax(100000).rate === 3, 'acqTax');
console.assert(loanLimit(100000, { 규제지역: true, 수도권: true }) === 40000 && loanLimit(100000, { 규제지역: false, 수도권: true }) === 60000
  && loanLimit(200000, { 규제지역: true, 수도권: true }) === 40000 && loanLimit(200000, { 규제지역: false, 수도권: true }) === 40000, 'loanLimit');

// 내 조건(클릭으로만 고름). 단지를 바꿔도 유지한다. null = 아직 안 고름.
const MY = { movein: null, houses: null, hold2: null, adj: null, live2: null, debt: null, order: null, sell: null, buy: null, priceTouched: false };
// 분양권·분양 전 단지: 입주(잔금) 예정 시기. 그때 받는 잔금대출·취득세에 '지금 규칙이 그대로라면'을 붙인다.
const MOVEIN = { '6m': '6개월 안', '1y': '6개월~1년', '2y': '1~2년', 'later': '2년 넘게 남음' };
const isPre = T => !!T.kind;
// 분양권 양도세 특례(소득세법 시행령 제156조의3) 한 줄
const presaleCgtText = () => `분양권을 산 날부터 <b>${R.tax.presale_cgt.years}년 안</b>에 지금 집을 팔거나, 그 뒤라도 <b>새 아파트 완성 전·완성 후 ${R.tax.presale_cgt.years}년 안</b>에 팔고 완성 후 ${R.tax.presale_cgt.years}년 안에 세대 전원이 이사해 <b>1년 이상 거주</b>`;
const DEBT = { 0: '없음', 5000: '1억 미만', 15000: '1~2억', 25000: '2~3억', 40000: '3~5억', 50000: '5억 이상' };  // 값 = 계산에 쓰는 대표값(만원)

function chips(key, options, title, why) {
  return `<div class="q"><div class="qt">${title}</div>${why ? `<div class="qw">${why}</div>` : ''}
    <div class="chips">${options.map(([v, label]) => `<button type="button" aria-pressed="${MY[key] === v}" onclick="MY.${key}=${JSON.stringify(v).replace(/"/g, '&quot;')};drawMyCase()">${label}</button>`).join('')}</div></div>`;
}
function stepper(key, title) {
  const v = MY[key];
  const b = d => `<button type="button" onclick="MY.${key}=Math.max(5000, MY.${key}+${d});MY.priceTouched=true;drawMyCase()">${d > 0 ? '+' : '−'}${Math.abs(d) / 1e4}억</button>`;
  return `<div class="q"><div class="qt">${title}</div><div class="chips">${b(-10000)}${b(-1000)}<span class="price">${(v / 1e4).toFixed(1)}억</span>${b(1000)}${b(10000)}</div></div>`;
}

function drawCosts() {
  const box = document.getElementById('costs'); if (!box || !R) return;
  if (!PAIR.home || (PAIR.home === 'list' && !PAIR.cur) || (PAIR.home === 'other' && !PAIR.curAdj)) {
    box.innerHTML = '<p class="muted">위에서 지금 집을 고르면 지역 조건과 필요한 현금 계산이 나옵니다.</p>'; return;
  }
  const A = PAIR.cur, T = PAIR.to, from = fromReg(), to = R.regions[T.group];
  const ppNow = c => (c.latest || c.series[c.series.length - 1])[1];
  if (!MY.priceTouched || MY.sell === null) {  // 사용자가 가격을 안 건드렸으면 단지가 바뀔 때 추정가로 다시 맞춘다
    MY.buy = T.kind ? T.est.price : Math.round(ppNow(T) * PY84 / 1000) * 1000;
    MY.sell = PAIR.home === 'list' ? Math.round(ppNow(A) * PY84 / 1000) * 1000 : MY.buy;  // 다른 지역 집은 시세 자료가 없어 살 집 가격에서 시작
  }
  const bothAdj = from.규제지역 && to.규제지역;
  const years = bothAdj ? R.tax.temp2_cgt.years.둘다조정_2026_08_04이후 : R.tax.temp2_cgt.years.기본;
  const row = (k, a, b) => `<tr><th>${k}</th><td data-l="지금 집">${from.none ? '<span class="muted">해당 없음</span>' : a}</td><td data-l="옮겨 갈 단지">${b}</td></tr>`;
  const regText = r => r.manual ? `${{ yes: '<b class="up">규제지역</b>', no: '비규제지역', unknown: '모름' }[PAIR.curAdj]}<br><span class="muted">직접 고름${PAIR.curAdj === 'unknown' ? ' · 비규제로 계산' : ''}</span>` : r.규제지역 ? `<b class="up">규제지역</b><br><span class="muted">${esc(r.규제종류)} · ${esc(r.규제시작)}~</span>` : '비규제지역';
  const toheoText = r => r.manual ? '<span class="muted">직접 확인</span>' : r.토허구역 ? `<b class="up">토지거래허가구역</b><br><span class="muted">${esc(r.토허기간)} · 2년 실거주, 갭투자 불가${r.토허만료임박 ? '<br>⚠ 곧 만료 · 연장 여부 미발표' : ''}</span>` : '해당 없음';
  box.innerHTML = `
    <div class="deals"><table class="stack">
      <thead><tr><th></th><th>지금 집 · ${homeName()}</th><th>옮겨 갈 단지 · ${esc(T.name)} (${esc(T.group)})</th></tr></thead>
      <tbody>
        ${row('규제지역', regText(from), regText(to))}
        ${row('토지거래허가', toheoText(from), toheoText(to))}
        ${row('주담대 LTV<br><span class="muted" style="font-weight:400">(무주택·처분조건 1주택)</span>', '-', `${to.규제지역 ? R.loan.ltv.규제지역 : R.loan.ltv.비규제지역}%`)}
        ${row('주담대 조건', (to.수도권 || to.규제지역) ? `1주택자가 대출 받으면 <b>${R.loan.movein.months}개월 안에 처분</b>` : '-', (to.수도권 || to.규제지역) ? `${isPre(T) ? '입주 때 잔금대출 기준 · ' : ''}${R.loan.movein.months}개월 안 전입` : `<span class="muted">${isPre(T) ? '입주 때 잔금대출 기준 · ' : ''}해당 규칙 없음</span>`)}
        ${isPre(T) ? row('양도세 특례 처분기한', presaleCgtText(), '<span class="muted">분양권 특례(소득세법 시행령 제156조의3)</span>')
          + row('취득세 1주택 세율 기한', `입주(새 집 취득)일부터 <b>${bothAdj ? 2 : 3}년 안</b>에 지금 집 처분`, bothAdj ? '<span class="muted">두 집 모두 조정대상지역 → 2년</span>' : '<span class="muted">한쪽이 비조정 → 3년</span>')
          : row('세금 특례 처분기한', `새 집 취득 후 <b>${years}년 안</b>`, bothAdj ? '<span class="muted">두 집 모두 조정대상지역 → 2년</span>' : '<span class="muted">한쪽이 비조정 → 3년</span>')}
      </tbody></table></div>
    <p class="muted" style="font-size:12px">규칙 기준일 ${esc(R.기준일)} · 지역 공통 조건입니다. 실제로 나에게 적용되는 대출·세금은 아래 필수 확인 사항에서 내 조건을 골라야 나옵니다.</p>
    <button type="button" class="must" aria-expanded="${!!MY.open}" onclick="MY.open=!MY.open;drawCosts()">📋 필수 확인 사항 — 내 조건 고르고 결과 보기 ${MY.open ? '▴' : '▾'}</button>
    <div id="mycase" ${MY.open ? '' : 'hidden'}></div>
    <details style="margin-top:12px;font-size:13px"><summary>규칙과 출처 보기</summary>
      <ul style="line-height:1.7;padding-left:18px">${[R.loan.ltv, R.loan.cap, R.loan.dsr, R.loan.movein, R.regulation.toheo, R.tax.temp2_cgt, R.tax.temp2_acq, R.tax.presale_cgt, R.tax.presale_acq, R.tax.one_house, R.tax.acq_rate, R.tax.heavy]
        .map(r => `<li>${badge(r.status)} ${esc(r.desc)} ${(r.src || []).map(k => `<a href="${esc(R.sources[k])}" target="_blank" rel="noopener">[출처]</a>`).join(' ')}</li>`).join('')}</ul>
      <p class="muted">${esc(R.주의)}</p></details>`;
  if (MY.open) drawMyCase();
}

function drawMyCase() {
  const box = document.getElementById('mycase'); if (!box) return;
  const T = PAIR.to, from = fromReg(), to = R.regions[T.group];
  const owner = MY.houses === '1';
  const needLive = owner && (MY.adj === 'yes' || MY.adj === 'unknown');
  const keys = [...(isPre(T) ? ['movein'] : []), ...(from.none ? [] : ['houses']), ...(owner ? ['hold2', 'adj', ...(needLive ? ['live2'] : []), 'debt', 'order'] : [])];
  const done = keys.filter(k => MY[k] !== null).length;
  const form = `
    <div class="why-box"><b>왜 내 조건이 필요한가요?</b><br>
      같은 집을 사도 <b>지금 집이 몇 채인지, 얼마나 보유·거주했는지, 대출이 얼마 남았는지, 어떤 순서로 사고파는지</b>에 따라
      대출 한도·처분 기한·양도세 비과세 여부가 완전히 달라집니다. 지역 공통 표만 보고 계획하면 "대출이 안 나온다", "세금이 나온다"를 계약 뒤에 알게 될 수 있어요.
      모두 <b>버튼만 눌러</b> 고르면 되고, 고른 내용은 이 화면 밖으로 보내지 않습니다.</div>
    ${isPre(T) ? chips('movein', Object.entries(MOVEIN), `입주(잔금)까지 얼마나 남았나요?`, `${esc(T.name)}${eunNeun(T.name)} 입주할 때 잔금대출을 받고 취득세를 냅니다. 그때까지 지금 규칙·조건이 그대로라고 보고 계산해요. 모집공고·분양계약서의 입주 예정월을 보면 됩니다.`) : ''}
    ${from.none ? '' : chips('houses', [['1', '1채 (지금 집)'], ['2+', '2채 이상']], '1. 지금 가진 집은 몇 채인가요?', '집 수에 따라 대출 가능 여부와 세율이 달라집니다. 분양권·입주권, 주거용 오피스텔도 1채로 셀 수 있습니다.')}
    ${owner ? `
      ${chips('hold2', [['n', '2년 미만'], ['y', '2년 이상']], '2. 지금 집을 가진 지 얼마나 됐나요?', '1주택 양도세 비과세는 2년 이상 보유가 기본 조건입니다. 등기부 등본의 소유권 이전 날짜 기준.')}
      ${chips('adj', [['yes', '예'], ['no', '아니요'], ['unknown', '모르겠어요']], '3. 지금 집을 살 때, 그 지역이 조정대상지역이었나요?',
        `취득 당시 조정대상지역이었다면 비과세에 <b>2년 거주</b>도 필요합니다. ${from.manual ? '지금 집 지역의' : `지금 ${esc(PAIR.cur.group)}은 ${from.규제지역 ? `${esc(from.규제시작)}부터 규제지역` : '비규제지역'}이지만,`} 과거 지정 이력은 따로 확인해야 합니다(경기 많은 지역이 2020~2022년에 조정대상지역이었습니다).`)}
      ${needLive ? chips('live2', [['n', '2년 미만'], ['y', '2년 이상']], '4. 지금 집에 실제로 산 기간은요?', '주민등록 전입 기간 기준입니다.') : ''}
      ${chips('debt', Object.entries(DEBT).map(([v, l]) => [Number(v), l]), `${needLive ? 5 : 4}. 지금 집에 남은 주택담보대출은요?`, '집을 팔면 이 대출부터 갚아야 해서, 새 집에 쓸 수 있는 돈이 줄어듭니다. 구간 대표값으로 계산합니다.')}
      ${chips('order', [['sellFirst', isPre(T) ? '분양권 사기 전에 지금 집을 판다' : '먼저 팔고 산다'], ['buyFirst', isPre(T) ? '분양권 먼저 사고 입주 전후에 판다' : '먼저 사고 나중에 판다']], `${needLive ? 6 : 5}. 어떤 순서로 하실 건가요?`, '먼저 사면 잠시 2주택이 되어, 대출은 6개월·세금은 2~3년 안에 지금 집을 팔아야 합니다.')}
      ${stepper('sell', '지금 집 팔 가격')}` : ''}
    ${MY.houses !== null ? stepper('buy', '옮겨 갈 집 살 가격') : ''}
    ${MY.houses !== null ? `<p class="muted" style="font-size:12px">가격 처음 값은 최근 분기 평당가로 어림한 전용 84㎡ 가격입니다${T.kind ? ` (옮겨 갈 단지는 ${esc(T.est.basis)}, 전용 ${T.est.area}㎡)` : ''}. 실제 매물 가격에 맞게 버튼으로 조정하세요.</p>` : ''}
    <p class="progress">${done}/${keys.length} 선택${done < keys.length ? ' · 모두 고르면 결과가 나옵니다' : ''}</p>`;
  box.innerHTML = form + (done === keys.length ? myResult(T, from, to) : '');
}

function myResult(T, from, to) {
  const ok = t => `<li class="ok">✅ ${t}</li>`, warn = t => `<li class="warn">⚠ ${t}</li>`, stop = t => `<li class="stop">⛔ ${t}</li>`;
  const metro = to.수도권 || to.규제지역, m = R.loan.movein.months;
  if (MY.houses === '2+') {
    return `<p class="summary">2채 이상이면 대출·세금 규칙이 크게 달라져, 은행·세무사 상담이 먼저 필요합니다.</p><ul class="res">${stop(`2채 이상 보유자는 이 계산에서 다루지 않습니다. ${to.규제지역 ? '옮겨 갈 곳이 규제지역이라 추가 구입 주담대가 막혀 있고(LTV 0%), ' : ''}조정대상지역에서는 취득세·양도세 중과가 적용될 수 있습니다. 은행과 세무사 상담이 먼저입니다.`)}</ul>`;
  }
  const buy = MY.buy, acq = acqTax(buy), loan = loanLimit(buy, to);
  const items = [];
  if (isPre(T)) items.push(warn(`${esc(T.name)}${eunNeun(T.name)} ${T.kind === 'upcoming' ? '아직 분양 전이라 청약에 당첨돼야 이 가격에 살 수 있습니다. ' : ''}입주(약 ${MOVEIN[MOVEIN[MY.movein] ? MY.movein : '1y']} 뒤) 때 <b>지금 규칙·조건이 그대로라고 가정</b>한 계산입니다. 대출은 입주 때 받는 잔금대출(주담대) 기준이고, 그 전 중도금 대출·계약금은 따로입니다. 규제·대출 규칙이 바뀌면 숫자도 바뀌니 입주 전에 은행에서 다시 확인하세요.`));
  if (to.토허구역) items.push(warn(`옮겨 갈 곳은 토지거래허가구역입니다. 계약 전 허가가 필요하고, 2년 실거주해야 해서 전세를 끼고 살 수 없습니다.`));
  if (MY.houses === '0') {
    items.push(ok(`무주택 기준 ${isPre(T) ? '입주 때 잔금대출' : '주담대'} 최대 ${eokStr(loan)} (LTV ${to.규제지역 ? R.loan.ltv.규제지역 : R.loan.ltv.비규제지역}%, 상한 적용, 소득에 따른 DSR 미반영)`));
    if (metro) items.push(warn(`주담대를 받으면 ${m}개월 안에 전입해야 합니다.`));
    items.push(ok(`취득세 본세 ${acq.rate}% = ${eokStr(acq.tax)}`));
    const use = loanUse(buy + acq.tax, loan), need = buy + acq.tax - use;
    const line = `${cashLine(need)}, ${metro ? `대출을 받으면 ${m}개월 안에 전입해야 합니다` : '확인된 큰 제약은 없습니다'}.`;
    return `<p class="summary">${line}</p><ul class="res">${items.join('')}</ul>${cashTable([['옮겨 갈 집 가격', buy], ['+ 취득세 본세', acq.tax], [loanLabel(use, loan), -use]], need)}`;
  }
  // 1주택자
  const bothAdj = from.규제지역 && to.규제지역;
  const years = bothAdj ? R.tax.temp2_cgt.years.둘다조정_2026_08_04이후 : R.tax.temp2_cgt.years.기본;
  if (MY.order === 'buyFirst' && isPre(T)) {
    items.push(metro ? warn(`<b>대출 조건:</b> 입주 때 잔금대출(최대 ${eokStr(loan)})을 받으면 <b>${m}개월 안에 지금 집 명의이전</b>까지 끝내야 합니다(지금 규칙 기준). 입주 전에 지금 집을 팔면 이 조건은 없습니다.`)
                     : ok(`입주 때 잔금대출 최대 ${eokStr(loan)} (지금 집 처분 조건, 은행 약정 확인)`));
    items.push(warn(`<b>양도세 기한:</b> ${presaleCgtText()}해야 지금 집 양도세 비과세 특례를 받습니다. 지금 집을 산 지 1년이 지난 뒤 분양권을 샀어야 합니다.`));
    items.push(warn(`<b>취득세 기한:</b> 입주(새 집 취득)일부터 ${bothAdj ? 2 : 3}년 안에 지금 집을 팔아야 1주택 세율입니다.`));
  } else if (MY.order === 'buyFirst') {
    items.push(metro ? warn(`<b>대출 조건:</b> 새 집 주담대(최대 ${eokStr(loan)})를 받으면 <b>${m}개월 안에 지금 집 명의이전</b>까지 끝내야 합니다. 어기면 대출이 바로 회수되고 3년간 주택 대출이 막힙니다.`)
                     : ok(`주담대 최대 ${eokStr(loan)} (지금 집 처분 조건, 은행 약정 확인)`));
    items.push(warn(`<b>세금 기한:</b> 새 집 취득 후 <b>${years}년 안</b>에 지금 집을 팔아야 일시적 2주택 특례(양도세 비과세·취득세 1주택 세율)를 받습니다.${metro ? ` 대출 조건(${m}개월)이 더 빠듯합니다.` : ''}`));
  } else {
    items.push(ok(`먼저 팔면 ${isPre(T) ? '입주 때' : '새 집을 살 때'} 무주택이라 처분 조건 없이 ${isPre(T) ? '잔금대출' : '주담대'} 최대 ${eokStr(loan)}${metro ? ` · ${m}개월 안 전입 필요` : ''}`));
  }
  const exempt = MY.hold2 === 'y' && (MY.adj === 'no' || MY.live2 === 'y');
  if (exempt) {
    items.push(ok(`지금 집 양도세: 1세대 1주택 비과세 요건 충족${MY.order === 'buyFirst' ? `(${isPre(T) ? '위 양도세 기한 안' : `${years}년 안`} 양도 시)` : ''}`));
    if (MY.sell > 120000) items.push(warn(`판 가격 ${eokStr(MY.sell)} 중 12억을 넘는 부분은 과세됩니다. 아래 계산에는 빠져 있어요.`));
  } else if (MY.hold2 === 'y' && MY.adj === 'unknown') {
    items.push(warn(`거주 2년이 안 돼서, 살 때 조정대상지역이었다면 양도세가 나옵니다. 등기부 취득일과 그때 지정 여부를 먼저 확인하세요.`));
  } else {
    items.push(stop(`지금 집 양도세 비과세 요건이 안 됩니다(${MY.hold2 === 'n' ? '보유 2년 미만' : '거주 2년 미만'}). 양도세가 나오며 아래 계산에는 빠져 있습니다. 세무사 상담을 권합니다.`));
  }
  items.push(ok(`새 집 취득세 본세 ${acq.rate}% = ${eokStr(acq.tax)}${MY.order === 'buyFirst' ? ` (기한 안에 지금 집을 팔 때. 못 팔면 중과세율로 추징)` : ''}`));
  const net = MY.sell - MY.debt, use = loanUse(buy + acq.tax - net, loan), need = buy + acq.tax - use - net;
  const extra = MY.order === 'buyFirst' && metro ? `대출을 받으면 <b>${m}개월 안에 지금 집을 팔아야</b> 합니다`
    : exempt ? (to.토허구역 ? '새 집에 2년 실거주해야 합니다' : '확인된 큰 제약은 없습니다')
    : MY.hold2 === 'y' && MY.adj === 'unknown' ? '지금 집 양도세가 나오는지 먼저 확인해야 합니다' : '지금 집 <b>양도세가 나옵니다</b>(계산에서 빠짐)';
  return `<p class="summary">${cashLine(need)}, ${extra}.</p><ul class="res">${items.join('')}</ul>${cashTable([['옮겨 갈 집 가격', buy], ['+ 취득세 본세', acq.tax], [loanLabel(use, loan), -use], [`− 지금 집 판 돈 (${eokStr(MY.sell)} − 남은 대출 ${DEBT[MY.debt]})`, -net]], need)}`;
}

// 대출은 모자란 만큼만 받는다고 본다(최대 한도까지 다 받으면 '돈이 남는다'로 잘못 보임)
const loanUse = (short, limit) => Math.min(limit, Math.max(0, short));
const loanLabel = (use, limit) => use < limit ? `− ${PAIR.to && isPre(PAIR.to) ? '잔금대출' : '주담대'} (모자란 만큼 · 최대 ${eokStr(limit)})` : `− ${PAIR.to && isPre(PAIR.to) ? '잔금대출' : '주담대'} 최대`;
console.assert(loanUse(30000, 40000) === 30000 && loanUse(-5000, 40000) === 0 && loanUse(90000, 40000) === 40000, 'loanUse');
// 한 문장 요약 앞부분: 더 필요한 현금 또는 남는 돈
const cashLine = need => need > 0 ? `현금이 약 <b>${money(need)}</b> 더 필요하고` : need < 0 ? `약 <b>${money(-need)}</b>이 남고` : `추가 현금 없이 되고`;

function cashTable(rows, need) {
  return `<div class="deals" style="margin-top:8px"><table><tbody>
    ${rows.map(([k, v]) => `<tr><td>${k}</td><td>${eokStr(Math.abs(v))}</td></tr>`).join('')}
    <tr><th>= 추가로 필요한 현금</th><th>${need > 0 ? `<span class="up">${eokStr(need)}</span>` : need < 0 ? `<span class="down">${eokStr(-need)} 남음</span>` : `없음`}</th></tr>
  </tbody></table></div>
  <p class="muted" style="font-size:12px">빠진 것: 소득에 따른 DSR 한도(실제 대출은 더 적을 수 있음), 양도세 과세분, 중개보수·지방교육세·이사비. 계약 전 은행·세무사 확인이 필요합니다.</p>`;
}


function costsSection() {
  return section(2, '지역별 규제·조건', '위에서 고른 지금 집과 옮겨 갈 단지 기준입니다. 고른 내용을 바꾸면 이 표도 바뀝니다.', '<div id="costs"></div>');
}

document.head.insertAdjacentHTML('beforeend', `<style>
  .must{display:block;width:100%;margin-top:12px;padding:14px;border:0;border-radius:12px;background:#1e2b4a;color:#fff;font-size:15px;font-weight:700;cursor:pointer;text-align:left}
  .why-box{background:#fff7e6;border:1px solid #f1d49a;border-radius:12px;padding:14px;font-size:13px;line-height:1.7;margin:12px 0}
  .q{margin:14px 0}.qt{font-weight:700;font-size:14px}.qw{font-size:12px;color:#6e665b;margin:2px 0 6px;line-height:1.5}
  .chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
  .chips button{border:1px solid #ded7ca;background:#fff;border-radius:999px;padding:8px 14px;font-size:14px;cursor:pointer;min-height:44px}
  .chips button[aria-pressed=true]{background:#2e5aac;color:#fff;border-color:#2e5aac}
  .pairsel{display:grid;grid-template-columns:1fr 1fr;gap:10px}.pairsel label{display:flex;flex-direction:column;gap:4px;font-size:13px;font-weight:700}
  .price{font-size:20px;font-weight:700;min-width:80px;text-align:center}
  .progress{font-size:13px;color:#2e5aac;font-weight:700}
  .res{list-style:none;padding:0;margin:8px 0;font-size:14px;line-height:1.6}.res li{padding:8px 10px;border-radius:8px;margin:4px 0}
  .res .ok{background:#eef3fb}.res .warn{background:#fff7e6}.res .stop{background:#fdecea}
  #switch p.summary,#costs p.summary{background:#eef3fb;color:#2b2420;font-size:15px;border-radius:16px;padding:16px 18px;line-height:1.6}
  #switch .deals td,#costs .deals td,#costs .deals th{white-space:normal;text-align:left}  /* 분양권 화면 표는 한 줄·오른쪽 정렬이라 여기선 되돌림 */
  #costs .deals td:last-child{text-align:right}
  @media(max-width:600px){
    .pairsel{grid-template-columns:1fr}.chips button{padding:10px 12px}
    .stack thead{display:none}.stack tr{display:block;padding:8px 0;border-bottom:1px solid #f2ede4}
    .stack th,.stack td{display:block;border:0;padding:2px 12px;text-align:left!important}
    .stack td[data-l]::before{content:attr(data-l) " · ";color:#958d80;font-size:12px}
  }
</style>`);

// 첫 화면(index.html)에서 답한 '지금 사는 곳'(localStorage 'profile')으로 지금 집을 미리 채운다. 사용자가 바꿀 수 있다.
(() => {
  let p = null;
  try { p = JSON.parse(localStorage.getItem('profile')); } catch {}
  if (!p || PAIR.home) return;
  const h = p.homeComplex, c = p.home === 'list' && h && PICK.find(x => x.group === h.group && x.address === h.address && x.name === h.name);
  if (c) { PAIR.home = 'list'; PAIR.cur = c; }
  else if (p.home === 'other') PAIR.home = 'other';
  else if (p.home === 'none') { PAIR.home = 'none'; MY.houses = '0'; }
})();
