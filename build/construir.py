#!/usr/bin/env python3
"""Gera dist/ (versão publicada) a partir de v2/: código compactado e embaralhado + marca de autoria."""
import os,re,shutil,subprocess,sys
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC=os.path.join(R,'v2');DST=os.path.join(R,'dist')
ESB='/opt/npm-tools/node_modules/esbuild/bin/esbuild'
AUT='PCM (MelNex) · © 2026 Luiz Eduardo Borges dos Santos. Todos os direitos reservados. Uso licenciado; proibida a cópia, alteração ou distribuição sem autorização do autor.'
def esb(code,loader,extra=()):
    p=subprocess.run([ESB,'--loader='+loader,'--minify','--legal-comments=none','--charset=utf8',*extra],input=code.encode(),capture_output=True)
    if p.returncode:print(p.stderr.decode());sys.exit(1)
    return p.stdout.decode().strip()
shutil.rmtree(DST,ignore_errors=True);shutil.copytree(SRC,DST)
def pagina(rel):
    h=open(os.path.join(SRC,rel),encoding='utf8').read()
    BL=[]
    def guarda(t):BL.append(t);return '\x00%d\x00'%(len(BL)-1)
    h=re.sub(r'<script>(.*?)</script>',lambda m:guarda('<script>/*'+AUT+'*/'+esb(m.group(1),'js',['--target=es2019'])+'</script>'),h,flags=re.S)
    h=re.sub(r'<style([^>]*)>(.*?)</style>',lambda m:guarda('<style'+m.group(1)+'>'+esb(m.group(2),'css')+'</style>'),h,flags=re.S)
    h=re.sub(r'<!--(?!\[).*?-->','',h,flags=re.S)
    h=re.sub(r'>\s*\n\s*<','><',h)
    h=re.sub('\x00(\\d+)\x00',lambda m:BL[int(m.group(1))],h)
    h=h.replace('<head>','<head><!-- '+AUT+' -->',1)
    open(os.path.join(DST,rel),'w',encoding='utf8').write(h)
pagina('index.html')
pagina(os.path.join('iluminacao','index.html'))
for f in ('sw.js','config.js'):
    c=open(os.path.join(SRC,f),encoding='utf8').read()
    open(os.path.join(DST,f),'w',encoding='utf8').write('/*'+AUT+'*/'+esb(c,'js',['--target=es2019']))
open(os.path.join(DST,'_headers'),'w').write('/*\n  X-Robots-Tag: noindex, nofollow\n  Referrer-Policy: no-referrer\n  X-Content-Type-Options: nosniff\n/sw.js\n  Cache-Control: no-cache\n/config.js\n  Cache-Control: no-cache\n/index.html\n  Cache-Control: no-cache\n')
open(os.path.join(DST,'robots.txt'),'w').write('User-agent: *\nDisallow: /\n')
print('ok', os.path.getsize(os.path.join(SRC,'index.html')),'->',os.path.getsize(os.path.join(DST,'index.html')))
