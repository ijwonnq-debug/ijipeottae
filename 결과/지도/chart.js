// report.html·presale.html 공용: 분기/월 추이 선그래프(SVG). esc()는 각 페이지에 있다.
function lineChart(series, { avg, avgLabel, fmt = v => v, height = 200 }) {
  if (series.length < 2) return '<p class="muted">가격 점이 2개 이상 있어야 그래프를 그립니다.</p>';
  const W = 820, H = height, L = 50, R = 12, T = 12, B = 26;
  const vals = series.map(s => s[1]).concat(avg ?? []);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = (hi - lo) * 0.15 || hi * 0.05; lo -= pad; hi += pad;
  const x = i => L + (W - L - R) * i / (series.length - 1), y = v => T + (H - T - B) * (hi - v) / (hi - lo);
  const path = series.map((s, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(s[1]).toFixed(1)}`).join('');
  const ticks = [lo + pad, (lo + hi) / 2, hi - pad].map(v => `<text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${fmt(v)}</text><line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#f2ede4"/>`).join('');
  const every = Math.ceil(series.length / 8);
  const xl = series.map((s, i) => i % every === 0 || i === series.length - 1 ? `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${s[0]}</text>` : '').join('');
  const avgLine = avg == null ? '' : `<line x1="${L}" x2="${W - R}" y1="${y(avg)}" y2="${y(avg)}" stroke="#b4481c" stroke-dasharray="5 4"/><text x="${W - R}" y="${y(avg) - 6}" text-anchor="end" style="fill:#b4481c">${esc(avgLabel)} ${fmt(avg)}</text>`;
  const last = series[series.length - 1];
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="분기별 추이 그래프">${ticks}${avgLine}
    <path d="${path}" fill="none" stroke="#2e5aac" stroke-width="2.5"/>
    ${series.map((s, i) => `<circle cx="${x(i)}" cy="${y(s[1])}" r="3" fill="#2e5aac"><title>${s[0]}: ${fmt(s[1])}</title></circle>`).join('')}
    <circle cx="${x(series.length - 1)}" cy="${y(last[1])}" r="6" fill="#c2410c"/>${xl}</svg>`;
}
