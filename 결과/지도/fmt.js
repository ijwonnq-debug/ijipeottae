// 공용 숫자 표기 (CLAUDE.md 4장: 초보자용으로 쉽고 짧게). index·report·presale이 함께 쓴다.

// 만원 → "5억 7천만 원" (1억 이상은 천만 단위 반올림) / "4,800만 원" (1억 미만은 백만 단위)
function money(man) {
  if (man == null || man === '' || isNaN(man)) return '-';
  const sign = man < 0 ? '-' : '';
  const v = Math.abs(Number(man));
  const small = Math.round(v / 100) * 100;
  if (small < 10000) return `${sign}${small.toLocaleString()}만 원`;
  const r = Math.round(v / 1000);  // 천만 단위 개수
  const e = Math.floor(r / 10), ch = r % 10;
  return `${sign}${e}억${ch ? ` ${ch}천만` : ''} 원`;
}
const moneyEok = eok => (eok === '' || eok == null ? '-' : money(Number(eok) * 1e4));  // 억 단위 값 → money
const perPy = man => `${Math.round(man).toLocaleString()}만 원/평`;
const pct = v => Math.round(v);
// 색 있는 +N% (정수)
const signed = v => { const p = pct(v); return `<span class="${p > 0 ? 'up' : p < 0 ? 'down' : ''}">${p > 0 ? '+' : ''}${p}%</span>`; };
// 비율(1.0 = 기준과 같음) → "기준보다 21% 낮음"
const vsText = (ratio, base) => {
  const p = pct((ratio - 1) * 100);
  return p === 0 ? `${base}과 비슷함` : `${base}보다 ${Math.abs(p)}% ${p > 0 ? '높음' : '낮음'}`;
};

console.assert(money(57120) === '5억 7천만 원' && money(133000) === '13억 3천만 원' && money(4800) === '4,800만 원'
  && money(-26000) === '-2억 6천만 원' && money(100000) === '10억 원' && money(9960) === '1억 원', 'money');
console.assert(vsText(0.78, '평균') === '평균보다 22% 낮음' && vsText(1.0, '평균') === '평균과 비슷함', 'vsText');

// 링크의 생활권 이름 → 실제 생활권. 정확히 같으면 그대로, '동탄구'처럼 일부만 맞으면 하나로 정해질 때만, 아니면 기본값.
function pickGroup(want, groups, fallback) {
  const w = String(want || '').replace(/\s/g, '');
  if (!w) return fallback;
  const hit = groups.filter(g => g.replace(/\s/g, '').includes(w));
  return groups.includes(want) ? want : hit.length === 1 ? hit[0] : fallback;
}
console.assert(pickGroup('동탄구', ['오산시', '화성시 동탄구'], '오산시') === '화성시 동탄구'
  && pickGroup('수원', ['수원시 영통구', '수원시 권선구'], 'x') === 'x' && pickGroup('엉뚱', ['오산시'], '오산시') === '오산시'
  && pickGroup(null, ['오산시'], '오산시') === '오산시', 'pickGroup');
