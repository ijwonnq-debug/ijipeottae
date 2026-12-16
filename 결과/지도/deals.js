// 최근 거래 표(점수·이상거래 표시). 지도 패널과 리포트가 같이 쓴다. fmt.js(moneyEok)·score.js(SCORE) 다음에 불러온다.
// 이집어때 스코어: 점수 = 100 × 합리적 가격 ÷ 거래(사려는) 가격. 합리적 가격은 분석/이집어때점수.py가 계산(score.js).
const scoreOf = (fair, price) => Math.round(100 * fair / price);
console.assert(scoreOf(94100, 94100) === 100 && scoreOf(94100, 85500) === 110 && scoreOf(94100, 117600) === 80, 'scoreOf');
// 층 반영: score.js의 합리적 가격은 '중층' 기준. 사려는 층 구간 계수(생활권 공통, 분석/층프리미엄.py)를 곱한다.
// 구간은 분석/층프리미엄.py band()와 같게: 1층 / 저층(~1/3) / 중층(~2/3) / 고층 / 최상층(거래된 가장 높은 층). 최고층 모르면 계수 1.
const FLOOR_BANDS = ['1층', '저층', '중층', '고층', '최상층'];
function floorBand(f, top) {
  if (f >= top) return '최상층';
  if (f <= 1) return '1층';
  const r = f / top;
  return r < 1 / 3 ? '저층' : r < 2 / 3 ? '중층' : '고층';
}
console.assert([1, 4, 5, 9, 10, 14, 15].map(f => floorBand(f, 15)).join() === '1층,저층,중층,중층,고층,고층,최상층', 'floorBand');
const floorFactorBand = (c, b) => window.SCORE_META?.floor?.[c.group]?.[b] ?? 1;
function floorFactor(c, floor) {
  const top = window.SCORE?.[c.address]?.top, f = parseInt(floor, 10);
  return top && f >= 1 ? floorFactorBand(c, floorBand(f, top)) : 1;
}
// 동 반영: 단지 평균과 2% 넘게 다른 동만 score.js dongs에 있다(분석/동프리미엄.py). 동 번호가 없는(등기 전) 거래는 단지 평균.
const dongFactor = (c, dong) => 1 + (window.SCORE?.[c.address]?.dongs?.[dong] ?? 0) / 100;
// 이 거래(그 평형·층·동)의 합리적 가격
const fairOf = (c, r) => { const f = window.SCORE?.[c.address]?.areas[String(Math.floor(r.area))]; return f && f * floorFactor(c, r.floor) * dongFactor(c, r.dong); };
function scoreTag(c, r) {
  const fair = fairOf(c, r);
  return fair ? ` <span class="sc">${scoreOf(fair, r.price * 1e4)}점</span>` : '';
}

// 이상거래: 같은 평형·같은 층 구간(·차이 뚜렷한 동) 100점 가격보다 20% 넘게 싸거나 비싼 거래(최근 거래의 약 1%). 가족 간·급매·특수 층 등일 수 있어 따로 표시.
const ODD = 0.2;
function oddOf(c, r) {
  const fair = fairOf(c, r);
  const d = fair ? r.price * 1e4 / fair - 1 : 0;
  return Math.abs(d) > ODD ? Math.round(d * 100) : null;  // 시세 대비 % (음수 = 쌈)
}
console.assert(oddOf({ address: 'x' }, { area: 84, price: 1 }) === null, 'oddOf');
// 차이가 뚜렷한 동의 거래가 표에 있으면, 그 점수에 동 차이를 넣었다고 알려 준다
function dongNote(c) {
  const ds = window.SCORE?.[c.address]?.dongs || {}, hit = [...new Set(c.recent.map(r => r.dong).filter(d => d in ds))];
  return hit.length ? `<p class="odd-note">${hit.map(d => `${esc(d)}동(${ds[d] > 0 ? '+' : '−'}${Math.abs(ds[d])}%)`).join(' · ')}은 같은 평형·층이라도 단지 평균과 가격 차이가 뚜렷한 동이라 점수에 반영했어요. 동 번호는 등기 전 거래엔 아직 없어요.</p>` : '';
}
// 실거래는 계약 후 30일 안에 신고한다 → 자료 마지막 날에서 30일 안 계약은 아직 더 늘 수 있다(먼저 신고된 거래만 보임).
const REPORT_DAYS = 30;
const md = d => `${+d.slice(5, 7)}월 ${+d.slice(8, 10)}일`;  // '2026-12-01' → '12월 1일'
const lastDayOf = c => window.META?.groups?.[c.group]?.recentTo;
const reportingFrom = c => { const l = lastDayOf(c); return l && new Date(Date.parse(l) - REPORT_DAYS * 864e5).toISOString().slice(0, 10); };
console.assert(md('2026-12-01') === '12월 1일', 'md');
function recentTable(c) {
  const rf = reportingFrom(c);
  const presale = c.type === '분양권';
  const head = '<tr><th>계약일</th><th>면적·동·층</th><th>거래가</th></tr>';
  let odd = 0;
  const body = c.recent.map(r => {
    const o = oddOf(c, r);
    if (o != null) odd++;
    const mark = o == null ? '' : ` <span class="odd" role="img" aria-label="이상거래: 시세보다 ${Math.abs(o)}% ${o < 0 ? '낮음' : '높음'}" title="시세보다 ${Math.abs(o)}% ${o < 0 ? '낮은' : '높은'} 거래">!</span>`;
    return `<tr><td>${esc(String(r.date).slice(2))}${rf && r.date > rf ? ' <span title="신고 기간 중 — 같은 기간 거래가 더 늘 수 있어요">⏳</span>' : ''}${presale && r.kind === '입주권' ? ' <span class="tag">입주권</span>' : ''}</td><td>${Math.floor(r.area)}㎡ ${r.dong ? `${esc(r.dong)}동 ` : ''}${esc(r.floor)}층</td><td>${moneyEok(r.price)}${mark}${r.direct ? ' <span class="tag">직거래</span>' : ''}${o == null ? scoreTag(c, r) : ''}</td></tr>`;  // 이상거래엔 점수를 안 붙임(158점 같은 숫자가 좋은 가격처럼 보이지 않게)
  }).join('');
  return c.recent.length
    ? `<div class="deals"><table><thead>${head}</thead><tbody>${body}</tbody></table></div>${rf ? `<p class="odd-note">⏳ 자료는 ${md(lastDayOf(c))} 계약까지예요. 실거래는 계약 뒤 30일 안에 신고해서 <b>${md(rf)} 이후 거래는 아직 더 늘 수 있어요.</b></p>` : ''}${dongNote(c)}${odd ? `<p class="odd-note"><span class="odd" aria-hidden="true">!</span> 같은 평형 시세(100점 가격)보다 ${ODD * 100}% 넘게 싸거나 비싼 거래예요. 가족 간 거래·급매·특수한 층 등일 수 있어, 시세를 볼 때는 따로 떼어 보세요.</p>` : ''}`
    : '<p class="muted">최근 3개월 동안 거래가 없습니다.</p>';
}

document.head.insertAdjacentHTML('beforeend', `<style>
  .sc{display:inline-block;font-size:11px;font-weight:700;padding:1px 6px;border-radius:999px;background:#fff1cc;color:#2e5aac}
  .odd{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;background:#c2410c;color:#fff;font-size:11px;font-weight:800;margin-left:3px;vertical-align:1px}
  .odd-note{font-size:12px;color:#6e665b;margin:6px 0 0;line-height:1.5}
  .tag{font-size:11px;color:#b4481c}
</style>`);

// 최근 1년 가격 변화(momentum.js, 분석/상승속도.py): 고정 기간 '최근 2분기 vs 1년 전 같은 2분기', 같은 단지끼리 비교한 평균.
// 판단 말(과열·거품 등) 없이 숫자와 순위만 보여 준다. 단지 값이 없으면(분기 거래 부족) 생활권 평균을 쓴다.
const momPct = r => `${r >= 1 ? '+' : '−'}${Math.abs(Math.round((r - 1) * 100))}%`;
console.assert(momPct(1.328) === '+33%' && momPct(0.977) === '−2%', 'momPct');
const momQ = qs => `${qs[0].slice(2, 4)}년 ${qs[0].slice(5)}~${qs[1].slice(5)}분기`;
function momRatio(c) {
  const M = window.MOMENTUM, r = M?.complexes[c.address], g = M?.groups[c.group];
  return r ? { r, who: '이 단지' } : g ? { r: g.chg, who: `${c.group} 평균` } : null;
}
function momLine(c) {
  const M = window.MOMENTUM, g = M?.groups[c.group];
  if (!g) return '';
  const own = M.complexes[c.address];
  return `<p class="mom">📈 ${esc(c.group)} 최근 1년 <b>${momPct(g.chg)}</b> · ${M.meta.groupsN}개 생활권 중 ${g.rank}위 (3개 시 평균 ${momPct(M.meta.mean)})${own ? ` · 이 단지 <b>${momPct(own)}</b>` : ''}
    <small>${momQ(M.meta.ago)} → ${momQ(M.meta.now)}${lastDayOf(c) ? `(${md(lastDayOf(c))} 계약까지)` : ''} 같은 단지 평당가가 1년 동안 변한 비율의 평균 · 지난 사실이고 앞으로를 뜻하지 않아요</small></p>`;
}
