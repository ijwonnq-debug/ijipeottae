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
    `<div class="brand"><span class="logo"><img src="logo-dark.png?v=1" alt="${BRAND.name}"></span><span>${BRAND.sub}</span>`
    + (location.pathname.endsWith('help.html') ? '' : '<a class="help-link" href="help.html">❓ 앱 활용 방법</a>') + '</div>');
  document.title = `${document.title} · ${BRAND.name}`;
  // 본문이 다 읽힌 뒤 맨 아래에 붙인다(지금 붙이면 header 바로 뒤에 들어감)
  addEventListener('DOMContentLoaded', () =>
    document.body.insertAdjacentHTML('beforeend', `<footer class="disclaimer">${BRAND.notice} <a href="help.html#legal">법적 고지</a> · <a href="privacy.html">개인정보 처리방침</a></footer>`));
  // 앱 설치(PWA·안드로이드 TWA)용 서비스 워커. 로컬 파일로 열면(file://) 동작하지 않으니 건너뛴다.
  if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('sw.js').catch(() => {});
  document.head.insertAdjacentHTML('beforeend', `<style>
    header .brand{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;margin-bottom:6px}
    header .brand .logo{display:inline-flex}  /* logo-dark.png: 글자를 크림색으로 바꾼 진한 바탕용 */
    header .brand img{height:30px;width:auto;display:block}
    header .brand span{font-size:12px;color:#c8d3ea}
    header .brand .help-link{margin-left:auto;display:inline-flex;align-items:center;min-height:44px;padding:0 14px;border-radius:999px;border:1px solid #f5b82e;color:#f5b82e;font-size:13px;font-weight:700;text-decoration:none;white-space:nowrap}
    .disclaimer a{color:inherit;font-weight:700}
    .disclaimer{padding:14px 16px 24px;font-size:11px;line-height:1.6;color:#958d80;background:#fbfaf7;border-top:1px solid #ece6db;word-break:keep-all}
  </style>`);
})();
