// 내 기준(사는 곳·선호) 선택지와 저장 — 첫 화면(index.html)과 사용 방법(help.html)의 '내 기준'이 같이 쓴다.
// 답은 이 기기(localStorage 'profile')에만 저장한다. 서버로 보내지 않는다.
// home·homeComplex는 갈아타기 계산(switch.js)의 '지금 집'을 미리 채우고, floor·transport·edu·life는 나중 온톨로지(선호 가중치)용으로 모아 둔다.
const CHOICES = {
  home: [['list', '이 지역 아파트에 살아요', '서울 / 수원 / 화성 / 오산'], ['other', '다른 지역 · 아파트 아닌 집'], ['none', '집이 없어요 (전월세·무주택)']],
  floor: [['high', '고층'], ['mid', '중간층'], ['low', '저층'], ['any', '상관없어요']],
  // 교통: 대중교통형(역·광역버스)과 자차형(도로·주차)이 섞여 있어 출퇴근 수단을 따로 묻지 않아도 갈린다
  transport: [['station', '역세권'], ['bus', '광역버스'], ['road', '고속도로·IC'], ['parking', '주차 넉넉'], ['none', '크게 상관없어요']],
  edu: [['elem', '초품아 (초등학교)'], ['middle', '중학교·학원가'], ['kids', '놀이터·어린이집'], ['none', '해당 없어요']],
  life: [['amenity', '마트·병원'], ['park', '공원·산책로'], ['view', '강·하천·숲 뷰'], ['quiet', '조용한 동 (대로에서 먼)'],
    ['new', '신축'], ['big', '대단지·커뮤니티']],
};
function loadProfile() {
  let p = {};
  try { p = JSON.parse(localStorage.getItem('profile')) || {}; } catch {}
  for (const k of ['transport', 'edu', 'life']) p[k] = p[k] || [];
  delete p.priorities; delete p.commute;  // 2026-12-07 첫 버전 키 (카테고리로 바뀜)
  return p;
}
function saveProfile(p) {
  p.savedAt = new Date().toISOString().slice(0, 10);
  try { localStorage.setItem('profile', JSON.stringify(p)); } catch {}
}
// 여러 개 고르는 칸: '상관없음(none)'은 다른 것과 함께 고를 수 없다
function toggle(list, v) {
  if (list.includes(v)) return list.filter(x => x !== v);
  return v === 'none' ? ['none'] : [...list.filter(x => x !== 'none'), v];
}
console.assert(JSON.stringify(toggle(['a', 'b'], 'c')) === '["a","b","c"]' && JSON.stringify(toggle(['a'], 'a')) === '[]'
  && JSON.stringify(toggle(['a'], 'none')) === '["none"]' && JSON.stringify(toggle(['none'], 'a')) === '["a"]', 'toggle');
