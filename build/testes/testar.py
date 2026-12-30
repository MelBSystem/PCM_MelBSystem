#!/usr/bin/env python3
"""
ROTEIRO DE TESTES AUTOMÁTICO DO PCM  ·  rodar SEMPRE antes de publicar
-------------------------------------------------------------------------
Abre a versão que vai para o ar (pasta dist/, a mesma que o Cloudflare publica)
num navegador de verdade, com uma CÓPIA dos dados reais da planilha e um
servidor falso que imita o Apps Script. Nada é gravado na planilha de verdade.

Uso:   python3 build/testes/testar.py  [dados_reais.json]  [pasta_dos_pdfs]
Saída: tabela de testes (OK / FALHOU) + tempos; código de saída 1 se algo falhar.

Os dados reais NÃO ficam no repositório (ele pode ser público): o arquivo
dados_reais.json fica fora do projeto (padrão: ~/pcm_testes/dados_reais.json).
"""
import asyncio, base64, copy, functools, http.server, json, os, socketserver, sys, threading, time
from playwright.async_api import async_playwright

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIST = os.path.join(RAIZ, 'dist')
DADOS = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('PCM_DADOS','/home/claude/pcm_testes/dados_reais.json')
PDFS = sys.argv[2] if len(sys.argv) > 2 else os.environ.get('PCM_PDFS','/home/claude/manuais/pdf')
PORTA = 8960
CPU = 4            # simula celular comum (CPU 4x mais lenta que o computador)
LIM_ABA_MS = 600   # tempo máximo aceitável para trocar de aba (com CPU 4x)

BASE = json.load(open(DADOS, encoding='utf-8'))
for k in ['Checklist itens', 'Checklist registros', 'Pontos iluminação', 'Fotos registros', 'Compras', 'Kits', 'Refletores LED', 'Inversores', 'Equipamentos', 'Config app']:
    BASE.setdefault(k, {'cab': ['ID', 'A', 'B'], 'linhas': []})

# ------------------------------------------------------------------ servidor falso (imita o Apps Script)
class Srv:
    def __init__(self, perfil='administrador', usuario='Luiz', cad=''):
        self.A = copy.deepcopy(BASE); self.ops = []; self.perfil = perfil; self.usuario = usuario; self.versao = None
        if cad:
            self.A['Config app']['linhas'].append(['perm:cadastro', cad, ''])
        self.man = []
        if os.path.isdir(PDFS):
            for f in sorted(os.listdir(PDFS)):
                if f.lower().endswith('.pdf'):
                    self.man.append({'id': 'm%02d' % len(self.man), 'nome': f[:-4], 'tam': os.path.getsize(os.path.join(PDFS, f)), 'mod': 1, 'f': f})
    def col(self, cab, nome):
        n = nome.lower()
        for i, c in enumerate(cab):
            if c.lower() == n: return i
        for i, c in enumerate(cab):
            if c.lower().startswith(n[:8]): return i
        return -1
    def aplica(self, o):
        a = self.A.get(o.get('aba') or '')
        t = o.get('tipo')
        if t == 'config':
            L = self.A['Config app']['linhas']; r = [x for x in L if x[0] == o['chave']]
            if r: r[0][1] = o['valor']
            else: L.append([o['chave'], o['valor'], ''])
            return True, None
        if t == 'imagem': return True, None
        if a is None: return False, 'Aba não encontrada: ' + str(o.get('aba'))
        if o.get('admin') and t not in ('atualizar', 'imagem') and self.perfil != 'administrador':
            return False, 'Somente o administrador pode fazer isso'
        cab = a['cab']
        if t == 'incluirLote':
            for c in o.get('linhas') or []: self.aplica({'tipo': 'incluir', 'aba': o['aba'], 'campos': c})
            return True, None
        if t == 'incluir':
            r = [''] * len(cab)
            for k, v in (o.get('campos') or {}).items():
                i = self.col(cab, k)
                if i >= 0: r[i] = '' if v is None else (v if isinstance(v, str) else str(v))
            a['linhas'].append(r); return True, None
        r = [x for x in a['linhas'] if str(x[0]) == str(o.get('id'))]
        if not r: return False, 'Registro não encontrado: ' + str(o.get('id'))
        r = r[0]
        for k, v in (o.get('campos') or {}).items():
            i = self.col(cab, k)
            if i < 0: continue
            if t == 'somar':
                try: atual = float(str(r[i]).replace(',', '.') or 0)
                except ValueError: atual = 0
                nv = round(atual + float(v), 3); r[i] = str(int(nv)) if nv == int(nv) else str(nv).replace('.', ',')
            elif t == 'excluir': pass
            else: r[i] = '' if v is None else str(v)
        if t == 'excluir': a['linhas'].remove(r)
        return True, None
    def responde(self, b):
        ac = b.get('acao')
        self.cont = getattr(self, 'cont', {}); self.cont[ac] = self.cont.get(ac, 0) + 1
        if ac == 'login': return {'usuario': self.usuario, 'perfil': self.perfil, 'token': 't1'}
        if ac == 'dados': return {'abas': self.A, 'vistas': [], 'imgApp': [], 'hora': 'x', 'perfil': self.perfil}
        if ac == 'imagens': return {'lista': [], 'proximo': None, 'total': 0}
        if ac == 'usuarios': return [{'usuario': 'Luiz', 'perfil': 'administrador', 'ativo': True, 'temSenha': True}, {'usuario': 'Claudio', 'perfil': 'lançar', 'ativo': True, 'temSenha': True}]
        if ac == 'salvarUsuario': return self.responde({'acao': 'usuarios'})
        if ac == 'esquemaIdx': return {'linhas': [], 'total': 0, 'pdf': ''}
        if ac == 'pushChave':
            if not getattr(self, 'push', None): raise Exception('Ação desconhecida: pushChave')
            return {'publica': self.push}
        if ac == 'pushAssina':
            self.insc = getattr(self, 'insc', []); self.insc.append(b); return {'enviados': 1, 'total': 1}
        if ac == 'manuais': return [{k: v for k, v in m.items() if k != 'f'} for m in self.man]
        if ac == 'manualParte':
            m = [x for x in self.man if x['id'] == b['id']][0]; by = open(os.path.join(PDFS, m['f']), 'rb').read(); d = int(b.get('desde') or 0)
            return {'id': m['id'], 'desde': d, 'total': len(by), 'b64': base64.b64encode(by[d:d + 3 * 1024 * 1024]).decode()}
        if ac in ('sync', 'sincronizar', 'lote'):
            res = []
            for o in b.get('ops', []):
                self.ops.append(o); ok, er = self.aplica(o); res.append({'ok': ok, 'uid': o.get('uid'), 'erro': er})
            return {'resultados': res}
        return {}

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store'); super().end_headers()

RES = []
def reg(nome, ok, det='', ms=None):
    RES.append((nome, bool(ok), det, ms))
    print(('  OK     ' if ok else '  FALHOU ') + nome + (f'  ({ms} ms)' if ms is not None else '') + (f'  — {det}' if det else ''), flush=True)

async def sessao(b, srv, w=390, h=844, sw=False, cfg_ver=None):
    ctx = await b.new_context(viewport={'width': w, 'height': h}, service_workers='allow' if sw else 'block')
    async def api(r):
        try: d = srv.responde(json.loads(r.request.post_data or '{}')); out = {'ok': True, 'dados': d}
        except Exception as e: out = {'ok': False, 'erro': str(e)}
        await r.fulfill(status=200, content_type='application/json', body=json.dumps(out))
    await ctx.route('https://script.google.com/**', api)
    await ctx.route('https://fonts.googleapis.com/**', lambda r: r.fulfill(status=200, content_type='text/css', body=''))
    await ctx.route('https://fonts.gstatic.com/**', lambda r: r.abort())
    if cfg_ver:
        n = {'c': 0}
        async def cfg(r):
            n['c'] += 1
            orig = open(os.path.join(DIST, 'config.js'), encoding='utf-8').read()
            if n['c'] > 1: orig = orig.replace(cfg_ver[0], cfg_ver[1])
            await r.fulfill(content_type='application/javascript', body=orig)
        await ctx.route('**/config.js*', cfg)
    pg = await ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    cdp = await ctx.new_cdp_session(pg); await cdp.send('Emulation.setCPUThrottlingRate', {'rate': CPU})
    await pg.goto(f'http://127.0.0.1:{PORTA}/')
    await pg.fill('#lgN', srv.usuario); await pg.fill('#lgP', 'x'); await pg.click('#lgB')
    await pg.wait_for_selector('#vApp:not([hidden])', timeout=30000); await pg.wait_for_timeout(1200)
    return ctx, pg, errs

async def clica_ms(pg, sel):
    return await pg.evaluate("(s)=>{const t=performance.now();document.querySelector(s).click();return Math.round(performance.now()-t)}", sel)

async def fecha_paineis(pg):
    await pg.evaluate("document.querySelectorAll('.sheet').forEach(s=>{const x=s.querySelector('[data-x],#epX,#rsX,#ppX,#mnX');if(x)x.click();})")
    await pg.wait_for_timeout(200)
    await pg.evaluate("document.querySelectorAll('#eqPick,.sheet[style*=\"z-index: 4\"]').forEach(s=>s.remove())")

async def principal():
    if not os.path.isdir(DIST): print('dist/ não existe: rode build/construir.py antes'); sys.exit(2)
    socketserver.TCPServer.allow_reuse_address = True
    s = socketserver.TCPServer(('127.0.0.1', PORTA), functools.partial(Q, directory=DIST))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    versao = json.dumps(open(os.path.join(DIST, 'config.js'), encoding='utf-8').read())[:0]
    print('PCM · roteiro de testes · ' + open(os.path.join(DIST, 'config.js'), encoding='utf-8').read().split('VERSAO')[1][:20].strip(':"\' ,;}') + f' · CPU {CPU}x mais lenta')
    async with async_playwright() as p:
        b = await p.chromium.launch()

        # ---------------- 1. administrador: abas, tempos, telas ----------------
        srv = Srv()
        t0 = time.time(); ctx, pg, errs = await sessao(b, srv)
        reg('Entrar no app (administrador) com os dados reais', True, ms=round((time.time() - t0) * 1000))
        abas = await pg.evaluate("[...document.querySelectorAll('nav.tabs .nb')].map(b=>b.dataset.t)")
        lentas = []
        for t in abas + abas:
            ms = await clica_ms(pg, f'nav.tabs .nb[data-t="{t}"]'); await pg.wait_for_timeout(150)
            if ms > LIM_ABA_MS: lentas.append(f'{t}={ms}ms')
        reg(f'Trocar entre as {len(abas)} abas sem travar (limite {LIM_ABA_MS} ms)', not lentas, ', '.join(lentas))
        # busca em peças
        await pg.click('nav.tabs .nb[data-t="pecas"]'); await pg.wait_for_timeout(200)
        n0 = await pg.evaluate("document.querySelectorAll('#lista .card,.list .card').length")
        await pg.fill('#q', 'contator'); await pg.wait_for_timeout(700)
        n1 = await pg.evaluate("document.querySelectorAll('.list .card').length")
        reg('Busca na aba Peças ("contator")', 0 < n1 < max(n0, 2) or n1 > 0, f'{n1} resultado(s)')
        await pg.fill('#q', ''); await pg.wait_for_timeout(400)
        # ficha da peça
        await pg.locator('.list [data-p]').first.click(); await pg.wait_for_timeout(400)
        reg('Abrir ficha de uma peça', await pg.is_visible('#pane'))
        # 🔔 lembretes da equipe
        try:
            await fecha_paineis(pg)
            await pg.click('#lemB'); await pg.wait_for_timeout(200)
            for t in ['Dosador Sangria precisa revisar', 'Trocar lâmpada do box']:
                await pg.fill('#lmT', t); await pg.click('#lmAdd'); await pg.wait_for_timeout(400)
            n2 = await pg.text_content('#lemB .bdg')
            await pg.locator('[data-ok]').first.click(); await pg.wait_for_timeout(400)
            n1 = await pg.text_content('#lemB .bdg')
            await pg.wait_for_timeout(2500)
            ops = [o for o in srv.ops if o.get('aba') == 'Config app']
            reg('🔔 Lembretes: adiciona, número no sino, marca como feito e envia', n2 == '2' and n1 == '1' and len(ops) >= 3, f'sino {n2}→{n1} · {len(ops)} envios')
            await fecha_paineis(pg)
        except Exception as e:
            reg('🔔 Lembretes', False, str(e).split('Call log')[0][:160])
        # mesmo modelo em vários equipamentos: 1 cartão, com reserva somada e lista de onde está instalado
        try:
            await fecha_paineis(pg)
            await pg.fill('#q', 'PN7834'); await pg.wait_for_timeout(500)
            ng = await pg.locator('#view .card[data-g]').count(); nt = await pg.locator('#view .card').count()
            await pg.locator('#view .card[data-g]').first.click(); await pg.wait_for_timeout(300)
            ni = await pg.locator('#gL .card').count(); txt = await pg.text_content('#pane')
            reg('Mesmo modelo em vários equipamentos aparece 1 vez (reserva somada + onde está instalado)', ng == 1 and nt == 1 and ni >= 2 and 'Reserva' in txt, f'cartões={nt} grupo={ng} linhas={ni}')
            await fecha_paineis(pg); await pg.fill('#q', ''); await pg.wait_for_timeout(300)
        except Exception as e:
            reg('Mesmo modelo agrupado', False, str(e).split('Call log')[0][:160])
        await fecha_paineis(pg)
        # equipamentos
        await pg.click('nav.tabs .nb[data-t="equip"]'); await pg.wait_for_timeout(300)
        nomes = await pg.evaluate("[...document.querySelectorAll('.list .card .cd')].slice(0,6).map(e=>e.textContent)")
        falhas = []
        for i in range(min(6, len(nomes))):
            await pg.click('nav.tabs .nb[data-t="equip"]'); await pg.wait_for_timeout(200)
            cards = pg.locator('.list .card')
            if await cards.count() <= i: break
            await cards.nth(i).click(); await pg.wait_for_timeout(300)
            sub = await pg.evaluate("[...document.querySelectorAll('[data-ea],[data-eqa],.seg button,.tabs2 button')].length")
            for j in range(await pg.locator('#vApp .chips button, #vApp [data-ea]').count()):
                try: await pg.locator('#vApp .chips button, #vApp [data-ea]').nth(j).click(timeout=1500); await pg.wait_for_timeout(120)
                except Exception: pass
            if errs: falhas.append(nomes[i] if i < len(nomes) else str(i))
        reg('Abrir 6 equipamentos e todas as sub-abas (Elétrica, Peças, Histórico, Plano…)', not falhas, ', '.join(falhas))
        # telas extras
        extras = []
        for t, sel in [('mais', None), ('compras', None), ('led', None), ('check', None), ('serras', None)]:
            await pg.click(f'nav.tabs .nb[data-t="{t}"]'); await pg.wait_for_timeout(250)
        await pg.click('nav.tabs .nb[data-t="mais"]'); await pg.wait_for_timeout(250)
        try:
            await pg.locator('button', has_text='Usuários').first.click(timeout=2000); await pg.wait_for_timeout(500)
        except Exception: extras.append('Usuários')
        await fecha_paineis(pg)
        reg('Telas Mais, Usuários, Compras, LED, Checklist e Serras abrem', not extras and not errs, ', '.join(extras + errs[:2]))

        # ---------------- 2. nova corretiva completa ----------------
        errs.clear(); srv.ops.clear()
        await pg.click('nav.tabs .nb[data-t="manut"]'); await pg.wait_for_timeout(300)
        await pg.click('#fab'); await pg.wait_for_timeout(500)
        await pg.click('#hEl'); await pg.wait_for_timeout(300)
        # HIG 007 instalado em 3 pontos: cada um aparece com o próprio nome
        try:
            await pg.fill('#epQ', 'HIG 007'); await pg.wait_for_timeout(300)
            nomes = [ ' '.join((await x.inner_text()).split()) for x in await pg.locator('#epL [data-ev]').all() ]
            quer = ['HIG 007 - Abate Zona Suja', 'HIG 007 - Abate Zona Limpa', 'HIG 007 - Miúdos/Bucharia Limpa']
            reg('Equipamento em 3 pontos (HIG 007) aparece com o nome de cada ponto', all(any(q in n for n in nomes) for q in quer), ' | '.join(nomes[:4]))
        except Exception as e:
            reg('Equipamento em 3 pontos (HIG 007)', False, str(e).split('Call log')[0][:160])
        await pg.fill('#epQ', 'ZSB 005'); await pg.wait_for_timeout(300)
        await pg.locator('#epL [data-ev]').first.click(); await pg.wait_for_timeout(200)
        eq = await pg.input_value('#hE')
        await pg.fill('#hDf', 'TESTE AUTOMATICO defeito'); await pg.fill('#hAc', 'TESTE AUTOMATICO ação')
        await pg.fill('#hR', ''); await pg.click('[data-resp="hR"]'); await pg.wait_for_timeout(300)
        cks = pg.locator('#rsL input[data-n]')
        if await cks.count() >= 2: await cks.nth(1).check(); await cks.nth(0).check()
        await pg.click('#rsOk'); await pg.wait_for_timeout(200)
        resp = await pg.input_value('#hR')
        resp_ok = resp and resp == ', '.join(sorted([x.strip() for x in resp.split(',')], key=lambda z: z.lower()))
        await pg.click('#hPl'); await pg.wait_for_timeout(400)
        await pg.fill('#ppQ', 'pluron'); await pg.wait_for_timeout(300)
        c = pg.locator('[data-pp="P|O001"]')
        tem_oleo = await c.count() > 0
        if tem_oleo:
            for _ in range(3): await c.locator('[data-m="1"]').click()
        await pg.click('#ppOk'); await pg.wait_for_timeout(300)
        pecas = await pg.input_value('#hP')
        if await pg.locator('#hPb').count(): await pg.check('#hPb')
        await pg.fill('#hTp', '15')
        await pg.click('#hS'); await pg.wait_for_timeout(2500)
        inc = [o for o in srv.ops if o.get('tipo') == 'incluir' and o.get('aba') == 'Histórico']
        som = [o for o in srv.ops if o.get('tipo') == 'somar']
        reg('Escolher equipamento pela 📋 Lista', 'ZSB 005' in eq, eq)
        reg('Responsáveis pela 👥 Lista em ordem alfabética com vírgula', resp_ok, resp)
        reg('Óleo em litros: 1,5 L no texto das peças', (not tem_oleo) or '1,5 L de O001' in pecas, pecas[:60])
        reg('Salvar corretiva → registro chega ao servidor', len(inc) == 1, json.dumps(inc[0]['campos'], ensure_ascii=False)[:120] if inc else 'nenhum registro enviado')
        reg('Baixa no estoque do óleo = −1,5 L', (not tem_oleo) or any(abs(float(list(o['campos'].values())[0]) + 1.5) < 1e-9 for o in som), str([o['campos'] for o in som]))
        reg('Corretiva sem erro de JavaScript', not errs, '; '.join(errs[:2]))
        await fecha_paineis(pg)

        # ---------------- 3. manual do equipamento ----------------
        errs.clear()
        await pg.click('nav.tabs .nb[data-t="serras"]'); await pg.wait_for_timeout(300)
        try:
            await pg.locator('.chip[data-c="Serra Fita Buster V"]').first.click(timeout=3000); await pg.wait_for_timeout(1200)
            n0 = srv.cont.get('imagens', 0); await pg.wait_for_timeout(4000); n1 = srv.cont.get('imagens', 0)
            reg('Tela não fica recarregando quando falta uma foto', n1 - n0 <= 1, f'{n1 - n0} pedidos de imagens em 4 s')
            nb = await pg.locator('.manslot button').count()
            reg('Botão "📘 Manual do equipamento" aparece na serra', nb > 0)
            if nb:
                t0 = time.time(); await pg.evaluate("document.querySelector('.manslot button').click()")
                await pg.wait_for_function("document.querySelector('#mnPg') && /de \\d+/.test(document.querySelector('#mnPg').textContent)", timeout=40000)
                reg('Manual abre com todas as páginas', True, await pg.text_content('#mnPg'), ms=round((time.time() - t0) * 1000))
                await pg.evaluate("document.querySelector('#mnX').click()")
        except Exception as e:
            try: await pg.screenshot(path=os.path.join(os.path.dirname(DADOS), 'falha_manual.png'))
            except Exception: pass
            reg('Manual do equipamento', False, str(e).split('Call log')[0][:160])
        await ctx.close()

        # ---------------- 4. perfis e permissões ----------------
        for perfil, cad, espera_fab_pecas, espera_fab_manut, nome in [
            ('lançar', '', False, True, 'Lançar SEM permissão de cadastro'),
            ('lançar', 'Claudio', True, True, 'Lançar COM permissão de cadastro'),
            ('consultar', '', False, False, 'Consultar (só leitura)')]:
            srv = Srv(perfil, 'Claudio', cad); ctx, pg, errs = await sessao(b, srv)
            await pg.click('nav.tabs .nb[data-t="pecas"]'); await pg.wait_for_timeout(250)
            fp = await pg.is_visible('#fab')
            await pg.click('nav.tabs .nb[data-t="manut"]'); await pg.wait_for_timeout(250)
            fm = await pg.is_visible('#fab')
            reg(f'Perfil {nome}: botões corretos', fp == espera_fab_pecas and fm == espera_fab_manut, f'+Peça={fp} +Manut={fm}')
            await ctx.close()

        # ---------------- 5. computador ----------------
        srv = Srv(); ctx, pg, errs = await sessao(b, srv, 1366, 768)
        for t in abas: await pg.click(f'nav.tabs .nb[data-t="{t}"]'); await pg.wait_for_timeout(150)
        reg('Versão de computador (1366×768) abre todas as abas', not errs, '; '.join(errs[:2]))
        # engrenagem ⚙️: tamanho da letra
        try:
            z0 = await pg.evaluate("parseFloat(getComputedStyle(document.documentElement).zoom)")
            await pg.click('#fonB'); await pg.wait_for_timeout(150)
            for _ in range(3): await pg.click('#fonP2')
            v = await pg.text_content('#fonV')
            z1 = await pg.evaluate("parseFloat(getComputedStyle(document.documentElement).zoom)")
            await pg.reload(); await pg.wait_for_selector('#vApp:not([hidden])', timeout=15000)
            z2 = await pg.evaluate("parseFloat(getComputedStyle(document.documentElement).zoom)")
            await pg.click('#fonB'); await pg.click('#fonR'); await pg.wait_for_timeout(100)
            z3 = await pg.evaluate("parseFloat(getComputedStyle(document.documentElement).zoom)")
            reg('⚙️ Tamanho da letra: aumenta, fica salvo e volta ao padrão', v == '130%' and z1 > z0 * 1.25 and abs(z2 - z1) < .01 and abs(z3 - z0) < .01, f'{v} zoom {z0:.2f}→{z1:.2f}→{z2:.2f}→{z3:.2f}')
        except Exception as e:
            reg('⚙️ Tamanho da letra', False, str(e).split('Call log')[0][:160])
        await ctx.close()

        # ---------------- 6. aviso de versão nova ----------------
        cfg = open(os.path.join(DIST, 'config.js'), encoding='utf-8').read()
        import re
        m = re.search(r"VERSAO\s*:\s*['\"]([^'\"]+)", cfg)
        srv = Srv(); ctx, pg, errs = await sessao(b, srv, cfg_ver=(m.group(1), m.group(1) + '.9'))
        await pg.wait_for_timeout(1500)
        reg('Aviso "Nova versão disponível → Atualizar" aparece', await pg.is_visible('#updBar'))
        await ctx.close()

        # ---------------- 7b. mapa de iluminação do abate ----------------
        try:
            srv = Srv(); srv.A['Pontos iluminação'].update(cab=['ID', 'Mapa', 'Região', 'Descrição', 'X (%)', 'Y (%)', 'Potência (W)', 'Qtd', 'Ativo', 'Observação', 'Modelo'])
            srv.A['Refletores LED'].update(cab=['ID', 'Data da troca', 'Mês', 'Setor / local', 'Refletor (identificação)', 'Potência (W)', 'Qtd', 'Motivo', 'Responsável', 'Observação', 'Modelo instalado', 'Status', 'Garantia (meses)', 'Garantia até'])
            PT = lambda: {r[0]: json.loads(r[9]) for r in srv.A['Pontos iluminação']['linhas'] if r[1] == 'ABATE'}
            ctx, pg, errs = await sessao(b, srv, sw=False)
            foto = lambda n: pg.screenshot(path=os.path.join(os.path.dirname(DADOS), n))
            await pg.click('nav.tabs .nb[data-t="led"]'); await pg.click('#ledMapa')
            f = pg.frame_locator('#ilumV iframe'); await f.locator('#seme').click(timeout=40000)
            await f.locator('#cv').wait_for(timeout=20000); await pg.wait_for_timeout(5000)
            I = PT(); reg('Mapa: carrega o piso superior na planilha', len(I) > 90 and not errs, f'{len(I)} itens ' + '; '.join(errs[:2]))
            await foto('mapa1.png')
            # nome de sala: tamanho real, cabe entre as paredes da planta
            try:
                fr = [x for x in pg.frames if 'iluminacao' in x.url][0]
                r = await fr.evaluate("()=>{const i={id:'t',pav:'sup',x:1797.3,y:2792.1},L=['SALA DE FACAS'],c=_ilT.caixa(i),fs=_ilT.salaFs(i,L),m=document.createElement('canvas').getContext('2d');m.font='600 100px Barlow,sans-serif';return{w:c&&c.w,tw:m.measureText(L[0]).width/100*fs}}")
                reg('Mapa: nome da sala cabe na largura da sala (acha as paredes da planta)', r['w'] and 150 < r['w'] < 800 and 0 < r['tw'] <= r['w'] * .81, str(r))
            except Exception as e:
                reg('Mapa: nome da sala cabe na largura da sala', False, str(e).split('Call log')[0][:160])
            # apagar um trecho de parede da planta original (ex.: corredor novo)
            try:
                await f.locator('#t-apaga').click(); await f.locator('#cv').click(position={'x': 300, 'y': 300}); await f.locator('#cv').click(position={'x': 380, 'y': 300})
                await pg.wait_for_timeout(4000)
                AP = [o for o in PT().values() if o.get('ap')]
                await foto('mapa_apaga.png')
                reg('Mapa: apagar trecho de parede da planta original (cobre com a cor do piso)', len(AP) == 1 and str(AP[0].get('cor', '')).startswith('#') and len(AP[0]['cor']) == 7 and AP[0]['larg'] > 0, str(AP[:1])[:160])
                await f.locator('#gp').click(); await pg.wait_for_timeout(300)
            except Exception as e:
                reg('Mapa: apagar trecho de parede da planta original', False, str(e).split('Call log')[0][:160])
            # piso inferior: criar lâmpada pelo app
            await f.locator('#p-inf').click(); await f.locator('#t-lamp').click(); await f.locator('#cv').click(position={'x': 190, 'y': 330})
            await pg.wait_for_timeout(1500); await foto('mapa2.png'); await pg.wait_for_timeout(3500)
            N = [o for o in PT().values() if o.get('pav') == 'inf']
            reg('Mapa: lâmpada criada no piso inferior é gravada', len(N) == 1 and N[0]['nome'] == 'LI-01', str([o['nome'] for o in N]))
            await f.locator('#df').click(); await pg.wait_for_timeout(4500)
            st = [o for o in PT().values() if o.get('pav') == 'inf'][0]
            # nome de sala na planta
            try:
                await f.locator('#t-sala').click(); await f.locator('#cv').click(position={'x': 120, 'y': 470}); await pg.wait_for_timeout(400)
                await f.locator('#f-nome').fill('Sala de aventais'); await f.locator('#f-nome').dispatch_event('change'); await pg.wait_for_timeout(4000)
                SL = [o for o in PT().values() if o.get('k') == 'sala']
                reg('Mapa: nome de sala é gravado na planta', len(SL) == 1 and SL[0]['nome'] == 'Sala de aventais' and SL[0]['pav'] == 'inf', str([o.get('nome') for o in SL]))
                await foto('mapa_sala.png')
            except Exception as e:
                reg('Mapa: nome de sala', False, str(e).split('Call log')[0][:160])
            # interruptor selecionado não pode sair do lugar ao arrastar/aproximar o mapa; só pela alça
            try:
                await f.locator('#t-inter').click(); await f.locator('#cv').click(position={'x': 230, 'y': 380}); await pg.wait_for_timeout(500)
                await f.get_by_text('Cancelar').click(); await pg.wait_for_timeout(3800)
                bb = await f.locator('#cv').bounding_box(); x, y = bb['x'] + 230, bb['y'] + 380
                IP = lambda: [(o['x'], o['y']) for o in PT().values() if o.get('k') == 'inter'][-1]
                a0 = IP(); await pg.mouse.move(x, y); await pg.mouse.down(); await pg.mouse.move(x + 60, y + 40, steps=8); await pg.mouse.up(); await pg.wait_for_timeout(3800); a1 = IP()
                await pg.mouse.move(x + 60, y + 92); await pg.mouse.down(); await pg.mouse.move(x + 90, y + 112, steps=8); await pg.mouse.up(); await pg.wait_for_timeout(3800); a2 = IP()
                reg('Mapa: interruptor selecionado não se move ao arrastar o mapa; só pela alça ✥', a0 == a1 and a2 != a1, f'{a0} → {a1} → {a2}')
                await f.locator('#gp').click(); await pg.wait_for_timeout(200)
            except Exception as e:
                reg('Mapa: interruptor fixo ao arrastar o mapa', False, str(e).split('Call log')[0][:160])
            await f.locator('#fx').click(); await pg.wait_for_timeout(800)
            al = await pg.text_content('#ilAl'); await foto('mapa3.png')
            reg('Mapa: defeito gera alarme para a equipe', st['st'] == 'queimada' and st['desde'] and 'com defeito' in al and 'LI-01' in al or '5 lâmpadas' in al, al[:90])
            # outro celular: defeito de 2 dias e 3 h atrás → troca guarda o tempo
            for r in srv.A['Pontos iluminação']['linhas']:
                if r[0] == st['id']: o = json.loads(r[9]); o['desde'] = int((time.time() - 51 * 3600 - 60) * 1000); r[9] = json.dumps(o)
            await ctx.close(); srv.perfil = 'lançar'; srv.usuario = 'Claudio'; srv.ops.clear()
            ctx, pg, errs = await sessao(b, srv)
            foto = lambda n: pg.screenshot(path=os.path.join(os.path.dirname(DADOS), n))
            await pg.click('#ilVer'); await pg.wait_for_timeout(400); await foto('mapa4.png')
            await pg.locator('.card', has_text='LI-01').click(); await pg.click('#ilMp')
            f = pg.frame_locator('#ilumV iframe'); await f.locator('#df').wait_for(timeout=40000); await pg.wait_for_timeout(1200); await foto('mapa5.png')
            tb = await f.locator('#tb').is_visible(); await f.locator('#df').click(); await pg.wait_for_timeout(500); await foto('mapa6.png')
            gpre = await pg.input_value('#lGm')
            reg('Garantia do refletor vem da peça cadastrada (Zagonel: 3 anos = 36 meses)', gpre == '36', f'campo veio com: {gpre!r}')
            gm0 = await pg.input_value('#lGm'); gat = await pg.input_value('#lGa'); vu = await pg.locator('#lVu').count()
            await pg.click('#lSv'); await pg.wait_for_timeout(2500); await foto('mapa7.png')
            L = [r for r in srv.A['Refletores LED']['linhas'] if r[4] == 'LI-01']; o = PT()[st['id']]
            reg('Mapa: troca registrada guarda o tempo com defeito', len(L) == 1 and 'Ficou 2 dias e 3 h com defeito' in L[0][9] and L[0][11] == 'Concluída' and o['st'] == 'ok' and len(o['hist']) == 1, (L[0][9] if L else 'sem registro'))
            import datetime as _dt; _h=_dt.date.today(); _y=_h.year+3
            reg('Troca de refletor: garantia do modelo (36 meses) e vida útil preenchidas sozinhas e gravadas com quem trocou e a data', len(L) == 1 and str(L[0][12]) == '36' and gm0 == '36' and vu == 1 and str(L[0][13]).startswith(str(_y)) and L[0][8] and L[0][1], f'garantia {L[0][12] if L else "-"} meses até {L[0][13] if L else "-"} (tela: {gat})')
            reg('Mapa: quem só lança marca e troca, mas não edita a planta', not tb and not [x for x in srv.ops if x.get('admin')] and not errs, '; '.join(errs[:2]))
            await f.locator('#fx').click(); await pg.wait_for_timeout(500); await foto('mapa8.png'); await ctx.close()
            # usuário "lançar" escolhido pelo administrador para editar a planta (Config perm:mapa)
            try:
                cf = srv.A['Config app']; cf['linhas'] = [r for r in cf['linhas'] if r[0] != 'perm:mapa'] + [['perm:mapa', 'Claudio', '']]
                srv.perfil = 'lançar'; srv.usuario = 'Claudio'; srv.ops.clear(); ctx, pg, errs = await sessao(b, srv)
                await pg.click('nav.tabs .nb[data-t="led"]'); await pg.click('#ledMapa')
                f = pg.frame_locator('#ilumV iframe'); await f.locator('#cv').wait_for(timeout=40000); await pg.wait_for_timeout(1500)
                tb2 = await f.locator('#tb').is_visible()
                await f.locator('#t-sala').click(); await f.locator('#cv').click(position={'x': 150, 'y': 500}); await pg.wait_for_timeout(400)
                await f.locator('#f-nome').fill('Sala do Claudio'); await f.locator('#f-nome').dispatch_event('change'); await pg.wait_for_timeout(3800)
                sid = [k for k, o in PT().items() if o.get('nome') == 'Sala do Claudio']
                await f.locator('#pn [data-a="exclui"]').click(); await pg.wait_for_timeout(3800)
                lin = [r for r in srv.A['Pontos iluminação']['linhas'] if sid and r[0] == sid[0]]
                rec = [x for x in srv.ops if x.get('erro')]
                reg('Mapa: usuário com permissão do mapa edita a planta (cria e apaga sem precisar ser administrador)', tb2 and len(sid) == 1 and lin and str(lin[0][8]) == 'Não' and not [x for x in srv.ops if x.get('admin')] and not errs, f'barra={tb2} sala={sid} ativo={lin[0][8] if lin else "-"} {errs[:1]}')
                await ctx.close()
            except Exception as e:
                reg('Mapa: usuário com permissão do mapa edita a planta', False, str(e).split('Call log')[0][:160])
            srv.perfil = 'consultar'; ctx, pg, errs = await sessao(b, srv)
            await pg.click('#ilVer'); await pg.locator('.card[data-il]').first.click(); tr = await pg.locator('#ilOk').count(); await pg.click('#ilMp')
            f = pg.frame_locator('#ilumV iframe'); await f.locator('#gp').wait_for(timeout=40000)
            reg('Mapa: quem só consulta não altera nada', tr == 0 and await f.locator('#df').count() == 0 and not errs, '; '.join(errs[:2])); await ctx.close()
        except Exception as e:
            try: await pg.screenshot(path=os.path.join(os.path.dirname(DADOS), 'falha_mapa.png'))
            except Exception: pass
            reg('Mapa de iluminação', False, str(e).split('Call log')[0][:200] + ' ' + '; '.join(errs[:2]))

        # ---------------- 7c. notificações no celular ----------------
        try:
            FALSO = """(()=>{let s=null;const mk=()=>({toJSON:()=>({endpoint:'https://fcm.googleapis.com/fcm/send/x',keys:{p256dh:'a',auth:'b'}}),unsubscribe:async()=>{s=null;return true}});
              const pm={getSubscription:async()=>s,subscribe:async o=>{window.__op=o.applicationServerKey.length;s=mk();return s}};
              Object.defineProperty(navigator.serviceWorker,'ready',{get:()=>Promise.resolve({pushManager:pm})});
              let perm='default';Object.defineProperty(Notification,'permission',{get:()=>perm});Notification.requestPermission=async()=>perm='granted';})()"""
            srv = Srv(); ctx, pg, errs = await sessao(b, srv)
            await pg.click('nav.tabs .nb[data-t="mais"]'); await pg.wait_for_timeout(500)
            sem = await pg.locator('#mPush .box').count(); await ctx.close()
            srv = Srv(); srv.push = base64.urlsafe_b64encode(b'\x04' + b'\x01' * 64).decode().rstrip('=')
            ctx, pg, errs = await sessao(b, srv); await pg.evaluate(FALSO)
            await pg.click('nav.tabs .nb[data-t="led"]'); await pg.click('#ledPush [data-ps="l"]'); await pg.wait_for_timeout(700)
            some = await pg.locator('#ledPush .box').count(); await pg.click('nav.tabs .nb[data-t="mais"]'); await pg.wait_for_selector('#mPush [data-ps="d"]')
            await pg.screenshot(path=os.path.join(os.path.dirname(DADOS), 'push1.png'))
            await pg.click('#mPush [data-ps="d"]'); await pg.wait_for_selector('#mPush [data-ps="l"]'); I = srv.insc
            reg('Notificações: ativa, testa e desativa (e fica escondido sem o PushApp)', sem == 0 and some == 0 and I[0].get('teste') and I[-1].get('sai') and await pg.evaluate('window.__op') == 65 and not errs, f'{len(I)} pedidos ' + '; '.join(errs[:2]))
            await ctx.close()
        except Exception as e:
            reg('Notificações', False, str(e).split('Call log')[0][:200])

        # ---------------- 7. sem internet ----------------
        srv = Srv(); ctx, pg, errs = await sessao(b, srv, sw=True)
        await pg.wait_for_timeout(2500)
        await ctx.set_offline(True)
        await pg.reload(); await pg.wait_for_timeout(3000)
        reg('Abre sem internet (depois de usado uma vez)', await pg.is_visible('#vApp:not([hidden])') or await pg.is_visible('#vApp'))
        await ctx.close()
        await b.close()
    s.shutdown()
    falhas = [r for r in RES if not r[1]]
    print(f'\nRESULTADO: {len(RES) - len(falhas)} de {len(RES)} testes OK' + ('' if not falhas else f' · {len(falhas)} FALHARAM — NÃO PUBLICAR'))
    json.dump([{'teste': n, 'ok': o, 'detalhe': d, 'ms': ms} for n, o, d, ms in RES], open(os.path.join(os.path.dirname(DADOS), 'ultimo_teste.json'), 'w'), ensure_ascii=False, indent=1)
    sys.exit(1 if falhas else 0)

if __name__ == "__main__":
    asyncio.run(principal())
