// report.html·presale.html 공용: 분기/월 추이 선그래프(SVG). esc()는 각 페이지에 있다.
// 11px 글자의 대략 폭: 한글 11, 그 밖 6.5
const textW = t => [...t].reduce((w, ch) => w + (ch.charCodeAt(0) > 0x1100 ? 11 : 6.5), 0);
console.assert(textW('5억 9천만 원') > 50 && textW('+12%') < 30, 'textW');
function lineChart(series, { avg, avgLabel, fmt = v => v, height = 200 }) {
  if (series.length < 2) return '<p class="muted">가격 점이 2개 이상 있어야 그래프를 그립니다.</p>';
  // 그래프 폭 = 실제 화면 폭(1단위 ≈ 1px). 고정 820이면 휴대폰에서 글자가 4px로 줄고 왼쪽 금액이 잘린다.
  const W = Math.round(Math.min(820, Math.max(300, (document.querySelector('main')?.clientWidth || 820) - 40))), H = height, R = 12, T = 12, B = 26;
  const vals = series.map(s => s[1]).concat(avg ?? []);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = (hi - lo) * 0.15 || hi * 0.05; lo -= pad; hi += pad;
  const tickVals = [lo + pad, (lo + hi) / 2, hi - pad];
  const L = 16 + Math.max(...tickVals.map(v => textW(String(fmt(v)))));  // 왼쪽 여백 = 가장 긴 금액 글자 폭
  const x = i => L + (W - L - R) * i / (series.length - 1), y = v => T + (H - T - B) * (hi - v) / (hi - lo);
  const path = series.map((s, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(s[1]).toFixed(1)}`).join('');
  const ticks = tickVals.map(v => `<text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text><line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#f2ede4"/>`).join('');
  const every = Math.ceil(series.length / Math.max(2, Math.floor((W - L - R) / 60)));  // 아래 날짜 글자가 겹치지 않게
  const n = series.length - 1;  // 마지막 날짜는 오른쪽 끝에 맞춰 잘리지 않게, 바로 앞 라벨과 겹치면 그 라벨은 뺀다
  const xl = series.map((s, i) => i === n ? `<text x="${W - R}" y="${H - 6}" text-anchor="end">${s[0]}</text>`
    : i % every === 0 && x(n) - x(i) > 60 ? `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${s[0]}</text>` : '').join('');
  const avgLine = avg == null ? '' : `<line x1="${L}" x2="${W - R}" y1="${y(avg)}" y2="${y(avg)}" stroke="#b4481c" stroke-dasharray="5 4"/><text x="${W - R}" y="${y(avg) - 6}" text-anchor="end" style="fill:#b4481c">${esc(avgLabel)} ${fmt(avg)}</text>`;
  const last = series[series.length - 1];
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="분기별 추이 그래프">${ticks}${avgLine}
    <path d="${path}" fill="none" stroke="#2e5aac" stroke-width="2.5"/>
    ${series.map((s, i) => `<circle cx="${x(i)}" cy="${y(s[1])}" r="3" fill="#2e5aac"><title>${s[0]}: ${fmt(s[1])}</title></circle>`).join('')}
    <circle cx="${x(series.length - 1)}" cy="${y(last[1])}" r="6" fill="#c2410c"/>${xl}</svg>`;
}
