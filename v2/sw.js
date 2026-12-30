// Service worker do PCM: guarda o app no celular para abrir sem internet.
const CACHE = 'pcm2-gassen-v2.28.2';
const ARQS = ['./', 'index.html', 'config.js', 'manifest.webmanifest', 'icons/icon-192.png', 'icons/icon-512.png', 'marca/PCM-Logo-Horizontal-FundoEscuro.svg', 'marca/PCM-Logo-Vertical-FundoClaro.svg', 'marca/PCM-Logo-Vertical-FundoEscuro.svg', 'iluminacao/'];
self.addEventListener('install', e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(ARQS)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('pcm2-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;   // API do Google passa direto
  // rede primeiro (pega atualizações), cache se estiver sem internet
  // index, config e sw sempre buscados sem o cache do navegador (atualização chega na hora)
  const nucleo = e.request.mode === 'navigate' || /(\/|index\.html|config\.js|sw\.js)$/.test(u.pathname);
  const busca = nucleo ? fetch(u.href, { cache: 'no-store', credentials: 'same-origin' }) : fetch(e.request);
  e.respondWith(busca.then(r => { if (!u.search && r.ok) { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); } return r; })
    .catch(() => caches.match(e.request).then(r => r || caches.match('index.html'))));
});
// notificações: chegam mesmo com o app fechado
self.addEventListener('push', e => {
  let m = {}; try { m = e.data.json(); } catch (x) {}
  e.waitUntil(self.registration.showNotification(m.t || 'PCM', { body: m.c || 'Há um aviso novo no PCM.', icon: 'icons/icon-192.png', tag: m.tag || 'pcm', renotify: true, vibrate: [200, 100, 200], lang: 'pt-BR' }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(async L => {
    const c = L.find(x => x.url.startsWith(self.registration.scope) && !x.url.includes('/truco/') && !x.url.includes('/iluminacao/'));
    if (c) { try { const f = await c.focus(); (f || c).postMessage('pcm-led'); return; } catch (x) {} }
    return self.clients.openWindow('./#led');
  }));
});
