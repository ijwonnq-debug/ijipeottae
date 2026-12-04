// 앱 이름·부제·안내 문구. 세 화면이 같은 문구를 쓰도록 한곳에 둔다. <header> 다음에 불러온다.
const BRAND = {
  name: '이집어때',
  sub: '실거래 기준으로 확인하는 판단근거',
  notice: '이 앱은 “사라·사지 마라”는 답을 드리지 않습니다. 국토교통부 실거래가 등 공개 자료를 모아 정리한 근거로, '
    + '여러분의 판단을 돕기 위한 참고 정보입니다. 매수 여부와 그 결과에 대한 판단과 책임은 이용자 본인에게 있으며, '
    + '이집어때는 구매 결정에 대해 어떠한 책임도 지지 않습니다.',
};

(() => {
  const header = document.querySelector('header');
  header.insertAdjacentHTML('afterbegin',
    `<div class="brand"><span class="logo"><img src="logo.png?v=1" alt="${BRAND.name}"></span><span>${BRAND.sub}</span></div>`);
  document.title = `${document.title} · ${BRAND.name}`;
  // 본문이 다 읽힌 뒤 맨 아래에 붙인다(지금 붙이면 header 바로 뒤에 들어감)
  addEventListener('DOMContentLoaded', () =>
    document.body.insertAdjacentHTML('beforeend', `<footer class="disclaimer">${BRAND.notice}</footer>`));
  document.head.insertAdjacentHTML('beforeend', `<style>
    header .brand{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;margin-bottom:6px}
    header .brand .logo{display:inline-flex;background:#fff;border-radius:10px;padding:3px 8px}  /* 로고 글자가 검정이라 어두운 머리띠 위에 흰 바탕 */
    header .brand img{height:30px;width:auto;display:block}
    header .brand span{font-size:12px;color:#c8d3ea}
    .disclaimer{padding:14px 16px 24px;font-size:11px;line-height:1.6;color:#958d80;background:#fbfaf7;border-top:1px solid #ece6db;word-break:keep-all}
  </style>`);
})();
