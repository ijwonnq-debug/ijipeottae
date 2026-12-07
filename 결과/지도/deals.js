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
// 이 거래(그 층)의 합리적 가격
const fairOf = (c, r) => { const f = window.SCORE?.[c.address]?.areas[String(Math.floor(r.area))]; return f && f * floorFactor(c, r.floor); };
function scoreTag(c, r) {
  const fair = fairOf(c, r);
  return fair ? ` <span class="sc">${scoreOf(fair, r.price * 1e4)}점</span>` : '';
}

// 이상거래: 같은 평형·같은 층 구간 100점 가격보다 20% 넘게 싸거나 비싼 거래(최근 거래의 약 1%). 가족 간·급매·특수 층 등일 수 있어 따로 표시.
const ODD = 0.2;
function oddOf(c, r) {
  const fair = fairOf(c, r);
  const d = fair ? r.price * 1e4 / fair - 1 : 0;
  return Math.abs(d) > ODD ? Math.round(d * 100) : null;  // 시세 대비 % (음수 = 쌈)
}
console.assert(oddOf({ address: 'x' }, { area: 84, price: 1 }) === null, 'oddOf');
function recentTable(c) {
  const presale = c.type === '분양권';
  const head = '<tr><th>계약일</th><th>면적·층</th><th>거래가</th></tr>';
  let odd = 0;
  const body = c.recent.map(r => {
    const o = oddOf(c, r);
    if (o != null) odd++;
    const mark = o == null ? '' : ` <span class="odd" role="img" aria-label="이상거래: 시세보다 ${Math.abs(o)}% ${o < 0 ? '낮음' : '높음'}" title="시세보다 ${Math.abs(o)}% ${o < 0 ? '낮은' : '높은'} 거래">!</span>`;
    return `<tr><td>${esc(String(r.date).slice(2))}${presale && r.kind === '입주권' ? ' <span class="tag">입주권</span>' : ''}</td><td>${Math.floor(r.area)}㎡ ${esc(r.floor)}층</td><td>${moneyEok(r.price)}${mark}${r.direct ? ' <span class="tag">직거래</span>' : ''}${o == null ? scoreTag(c, r) : ''}</td></tr>`;  // 이상거래엔 점수를 안 붙임(158점 같은 숫자가 좋은 가격처럼 보이지 않게)
  }).join('');
  return c.recent.length
    ? `<div class="deals"><table><thead>${head}</thead><tbody>${body}</tbody></table></div>${odd ? `<p class="odd-note"><span class="odd" aria-hidden="true">!</span> 같은 평형 시세(100점 가격)보다 ${ODD * 100}% 넘게 싸거나 비싼 거래예요. 가족 간 거래·급매·특수한 층 등일 수 있어, 시세를 볼 때는 따로 떼어 보세요.</p>` : ''}`
    : '<p class="muted">최근 3개월 동안 거래가 없습니다.</p>';
}

document.head.insertAdjacentHTML('beforeend', `<style>
  .sc{display:inline-block;font-size:11px;font-weight:700;padding:1px 6px;border-radius:999px;background:#fff1cc;color:#2e5aac}
  .odd{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;background:#c2410c;color:#fff;font-size:11px;font-weight:800;margin-left:3px;vertical-align:1px}
  .odd-note{font-size:12px;color:#6e665b;margin:6px 0 0;line-height:1.5}
  .tag{font-size:11px;color:#b4481c}
</style>`);
