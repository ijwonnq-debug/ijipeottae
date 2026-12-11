// 검색되는 드롭다운(콤보박스). <select> 대신 쓴다. 한글 검색용: 띄어쓰기 무시, 초성 검색(ㄷㅌ → 동탄), 한글 조합 중 Enter 무시.
// 사용: combo(부모요소, { items: [{ label, sub, group, tag }], value: items 중 하나, onPick: item => {}, placeholder, start: () => 고른 값이 없을 때 처음 가리킬 순번 })
// 클릭하면 전체 목록 → 입력하면 바로 거름 → 클릭 또는 ↑↓ + Enter로 고름 → Esc·바깥 클릭이면 원래 값으로 돌아감.

const CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
const chosung = s => [...s].map(ch => { const c = ch.charCodeAt(0) - 0xAC00; return c >= 0 && c < 11172 ? CHO[Math.floor(c / 588)] : ch; }).join('');
const squash = s => String(s || '').replace(/\s+/g, '').toLowerCase();
const isCho = s => s.length > 0 && [...s].every(ch => CHO.includes(ch));
// 검색어가 항목에 맞는지: 초성만 쳤으면 이름 초성에서, 아니면 이름·주소 글자에서 찾는다
function comboMatch(item, q) {
  const k = squash(q);
  if (!k) return true;
  if (isCho(k)) return chosung(squash(item.label)).includes(k);
  return squash(item.label + item.sub).includes(k);
}
console.assert(comboMatch({ label: '동탄2하우스디더레이크', sub: '송동' }, 'ㄷㅌ') && comboMatch({ label: '세교 우남', sub: '' }, '세교우남')
  && comboMatch({ label: '병점역아이파크캐슬', sub: '병점동 881' }, '병점동') && !comboMatch({ label: '오산', sub: '' }, '동탄'), 'comboMatch');

let comboSeq = 0;
function combo(host, opt) {
  const id = `combo${++comboSeq}`;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  let value = opt.value, shown = [], active = -1;
  host.classList.add('combo');
  host.innerHTML = `<input type="text" role="combobox" aria-expanded="false" aria-controls="${id}-list" aria-autocomplete="list"
      autocomplete="off" spellcheck="false" placeholder="${esc(opt.placeholder || '단지 이름 검색 (초성도 됨)')}">
    <span class="combo-caret" aria-hidden="true">▾</span>
    <ul class="combo-list" id="${id}-list" role="listbox" hidden></ul>`;
  const input = host.querySelector('input'), list = host.querySelector('ul');
  const label = it => it ? it.label : '';
  input.value = label(value);

  function draw() {
    const q = input.value === label(value) ? '' : input.value;  // 방금 연 상태(선택값 그대로)면 전체 목록
    shown = opt.items.filter(it => comboMatch(it, q));
    if (active >= shown.length) active = shown.length - 1;
    let last = null;
    list.innerHTML = shown.length ? shown.map((it, i) => {
      const head = it.group !== last ? `<li class="combo-group" role="presentation">${esc(last = it.group)}</li>` : '';
      return `${head}<li role="option" id="${id}-o${i}" data-i="${i}" aria-selected="${i === active}" class="${it === value ? 'cur' : ''}">
        <span class="combo-name">${esc(it.label)}${it.tag ? ` <span class="combo-tag">${esc(it.tag)}</span>` : ''}</span><span class="combo-sub">${esc(it.sub)}</span></li>`;
    }).join('') : '<li class="combo-empty" role="presentation">검색 결과가 없습니다</li>';
    input.setAttribute('aria-activedescendant', active >= 0 ? `${id}-o${active}` : '');
    list.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' });
  }
  function open() {
    if (!list.hidden) return;
    active = Math.max(0, value ? opt.items.indexOf(value) : opt.start ? opt.start() : 0);  // 고른 게 없으면 start(예: 지금 생활권 첫 단지)부터
    list.hidden = false; input.setAttribute('aria-expanded', 'true');
    draw();
    if (!value && opt.start) { const o = list.querySelector('[aria-selected=true]'); if (o) list.scrollTop = (o.previousElementSibling || o).offsetTop; }  // 생활권 제목이 맨 위에 오게
    input.select();  // 바로 타이핑하면 검색어로 바뀐다
  }
  function close(restore = true) {
    list.hidden = true; input.setAttribute('aria-expanded', 'false');
    if (restore) input.value = label(value);
  }
  function pick(it) {
    value = it; input.value = label(it); close(false);
    opt.onPick(it);
  }

  input.addEventListener('focus', open);
  input.addEventListener('click', open);
  input.addEventListener('input', () => { if (list.hidden) { list.hidden = false; input.setAttribute('aria-expanded', 'true'); } active = 0; draw(); });
  input.addEventListener('keydown', e => {
    if (e.isComposing || e.keyCode === 229) return;  // 한글 조합 중 Enter·방향키는 조합 확정용
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault(); open();
      if (shown.length) { active = (active + (e.key === 'ArrowDown' ? 1 : -1) + shown.length) % shown.length; draw(); }
    } else if (e.key === 'Enter') {
      if (!list.hidden && shown[active]) { e.preventDefault(); pick(shown[active]); }
    } else if (e.key === 'Escape') {
      close(); input.blur();
    }
  });
  list.addEventListener('mousedown', e => e.preventDefault());  // 목록을 누를 때 입력칸 포커스가 빠져 닫히지 않게
  list.addEventListener('click', e => { const li = e.target.closest('li[data-i]'); if (li) pick(shown[+li.dataset.i]); });
  input.addEventListener('blur', () => close());
  return { set(it) { value = it; input.value = label(it); } };
}

// 모양: 기존 select와 같은 테두리·둥근 모서리, 손가락으로 누르기 쉬운 높이(44px)
document.head.insertAdjacentHTML('beforeend', `<style>
  .combo{position:relative}
  .combo input{width:100%;min-height:44px;font-size:16px;padding:8px 32px 8px 10px;border-radius:8px;border:1px solid #ded7ca;background:#fff;font-family:inherit}
  .combo input:focus{outline:2px solid #2e5aac;outline-offset:1px}
  .combo-caret{position:absolute;right:10px;top:12px;color:#6e665b;pointer-events:none}
  .combo-list{position:absolute;z-index:20;left:0;right:0;top:calc(100% + 4px);max-height:320px;overflow:auto;margin:0;padding:4px 0;list-style:none;background:#fff;border:1px solid #ded7ca;border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.12)}
  .combo-list li[role=option]{display:flex;flex-direction:column;gap:1px;padding:9px 12px;cursor:pointer;min-height:44px;justify-content:center}
  .combo-list li[aria-selected=true]{background:#fff4d6}
  .combo-list li.cur .combo-name{color:#2e5aac;font-weight:700}
  .combo-name{font-size:14px;font-weight:600}.combo-sub{font-size:12px;color:#6e665b;font-weight:400}
  .combo-tag{font-size:11px;font-weight:700;padding:1px 6px;border-radius:999px;background:#fde7dc;color:#b4481c;margin-left:4px}
  .combo-group{font-size:11px;font-weight:700;color:#2e5aac;padding:8px 12px 2px;background:#fbfaf7}
  .combo-empty{padding:14px 12px;color:#958d80;font-size:14px}
</style>`);
