// 서비스 워커: 앱 설치(PWA·안드로이드 TWA) 조건 + 인터넷이 끊겼을 때 안내.
// - 화면(HTML)은 늘 인터넷에서 새로 받고, 안 되면 저장해 둔 화면 → 그것도 없으면 offline.html.
// - 자료·스크립트(같은 사이트 파일)는 저장본을 먼저 보여 주고 뒤에서 새로 받아 둔다. 자료 파일은 ?v= 값이 바뀌면 새 파일로 받는다.
// - 카카오 지도 등 다른 사이트 파일은 건드리지 않는다.
// 이 파일 내용을 바꾸면 CACHE 이름 숫자를 올린다(옛 저장본을 지우게).
const CACHE = 'ijipeottae-v1';
const SHELL = ['offline.html', 'icons/icon-192.png', 'manifest.webmanifest'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).then(res => {
      const copy = res.clone();
      caches.open(CACHE).then(c => c.put(req, copy));
      return res;
    }).catch(() => caches.match(req).then(hit => hit || caches.match('offline.html'))));
    return;
  }
  e.respondWith(caches.open(CACHE).then(c => c.match(req).then(hit => {
    const fresh = fetch(req).then(res => { if (res.ok) c.put(req, res.clone()); return res; });
    if (hit) { e.waitUntil(fresh.catch(() => {})); return hit; }
    return fresh;
  })));
});
