// Carteiro das notificações do PCM. Não guarda nada: recebe do Apps Script os celulares, o texto e a chave, e entrega.
// Quem não tem a chave (que fica só no Apps Script) não consegue notificar ninguém.
const te = new TextEncoder();
const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const un64 = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
const junta = (...p) => { const o = new Uint8Array(p.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of p) { o.set(x, i); i += x.length; } return o; };
const EC = { name: 'ECDH', namedCurve: 'P-256' }, SIG = { name: 'ECDSA', namedCurve: 'P-256' };
// só entrega nos serviços oficiais de notificação (Google, Apple, Mozilla, Microsoft)
const CASAS = [/^fcm\.googleapis\.com$/, /\.push\.apple\.com$/, /\.push\.services\.mozilla\.com$/, /\.notify\.windows\.com$/];
async function hkdf(sal, ikm, info, n) {
  const k = await crypto.subtle.importKey('raw', ikm, 'HKDF', false, ['deriveBits']);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt: sal, info }, k, n * 8));
}
// RFC 8291: só o celular de destino consegue abrir o texto
export async function cifra(sub, txt) {
  const ua = un64(sub.keys.p256dh), auth = un64(sub.keys.auth), par = await crypto.subtle.generateKey(EC, true, ['deriveBits']);
  const as = new Uint8Array(await crypto.subtle.exportKey('raw', par.publicKey)), sal = crypto.getRandomValues(new Uint8Array(16));
  const seg = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: await crypto.subtle.importKey('raw', ua, EC, false, []) }, par.privateKey, 256));
  const ikm = await hkdf(auth, seg, junta(te.encode('WebPush: info\0'), ua, as), 32);
  const cek = await hkdf(sal, ikm, te.encode('Content-Encoding: aes128gcm\0'), 16), iv = await hkdf(sal, ikm, te.encode('Content-Encoding: nonce\0'), 12);
  const k = await crypto.subtle.importKey('raw', cek, 'AES-GCM', false, ['encrypt']);
  const c = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, k, junta(te.encode(txt), new Uint8Array([2]))));
  return junta(sal, new Uint8Array([0, 0, 16, 0, 65]), as, c);
}
// RFC 8292: assina o envio com a chave do PCM
export async function assina(origem, jwk, contato) {
  const k = await crypto.subtle.importKey('jwk', { kty: 'EC', crv: 'P-256', x: jwk.x, y: jwk.y, d: jwk.d }, SIG, false, ['sign']);
  const t = b64(te.encode('{"typ":"JWT","alg":"ES256"}')) + '.' + b64(te.encode(JSON.stringify({ aud: origem, exp: Math.floor(Date.now() / 1e3) + 43200, sub: contato })));
  const s = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, k, te.encode(t));
  return `vapid t=${t}.${b64(s)}, k=${b64(junta(new Uint8Array([4]), un64(jwk.x), un64(jwk.y)))}`;
}
async function entrega(sub, corpo, jwk, contato, busca) {
  try {
    const u = new URL(sub.endpoint);
    if (u.protocol !== 'https:' || u.port || !CASAS.some(r => r.test(u.hostname))) return 400;
    const r = await busca(u.href, { method: 'POST', redirect: 'manual', headers: { Authorization: await assina(u.origin, jwk, contato), 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', TTL: '86400', Urgency: 'high' }, body: await cifra(sub, corpo) });
    return r.status;
  } catch (e) { return 0; }
}
const sai = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });
export default {
  async fetch(req, env, ctx, busca = fetch) {
    const p = new URL(req.url).pathname;
    if (!p.startsWith('/push/')) return env.ASSETS.fetch(req);
    if (req.method !== 'POST') return sai({ erro: 'Use POST' }, 405);
    if (p === '/push/chave') {                       // par de chaves novo, entregue uma vez ao Apps Script; nada fica aqui
      const k = await crypto.subtle.exportKey('jwk', (await crypto.subtle.generateKey(SIG, true, ['sign', 'verify'])).privateKey);
      return sai({ x: k.x, y: k.y, d: k.d, publica: b64(junta(new Uint8Array([4]), un64(k.x), un64(k.y))) });
    }
    if (p === '/push/enviar') {
      let b; try { b = await req.json(); } catch (e) { return sai({ erro: 'JSON inválido' }, 400); }
      const L = Array.isArray(b?.subs) ? b.subs.slice(0, 40) : [], corpo = JSON.stringify(b?.msg || {});
      if (!b?.chave?.d || corpo.length > 3000) return sai({ erro: 'Pedido inválido' }, 400);
      return sai({ status: await Promise.all(L.map(s => entrega(s, corpo, b.chave, b.contato || 'https://pcm-melnex.melbsystem.workers.dev', busca))) });
    }
    return sai({ erro: 'Não encontrado' }, 404);
  }
};
