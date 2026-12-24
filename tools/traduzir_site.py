#!/usr/bin/env python3
"""Gera as versões do site noutras línguas (en, fr, es, de, zh) a partir das páginas em português.

O português continua a ser o original, escrito à mão. Este script:

1. põe (ou atualiza) em TODAS as páginas portuguesas o seletor de língua e as
   ligações <link rel="alternate" hreflang>, entre marcadores LINGUAS e HREFLANG;
2. parte cada página em frases ("unidades") e guarda-as em tools/traducoes/pt.json
   (id -> texto português);
3. escreve en/, fr/, es/, de/ e zh/ com a mesma estrutura de pastas, trocando cada
   frase pela tradução de tools/traducoes/<língua>.json (id -> tradução).
   As frases que não precisam de tradução (nomes de modelos, números) estão em
   tools/traducoes/iguais.json.

Preços, links Stripe, fotos e endereços são copiados tal e qual do português, por isso
nunca ficam diferentes. Uma frase sem tradução fica em português (o site não parte)
e aparece no relatório.

Uso (na raiz do site):
    python3 tools/traduzir_site.py               # gera tudo e mostra o que falta traduzir
    python3 tools/traduzir_site.py --em-falta    # escreve tools/traducoes/em-falta.json
                                                 # (por língua: id -> português) para traduzir
    python3 tools/traduzir_site.py --importar en ficheiro.txt
                                                 # junta traduções a en.json; cada linha do
                                                 # ficheiro é "<id> <tradução>" (id de 10 letras)

Marcas nas frases: <1>…</1> são as etiquetas HTML da frase (ligações, negrito); [1], [2]
são números e preços. Na tradução têm de aparecer as mesmas marcas.
"""
import hashlib
import json
import os
import re
import sys
from urllib.parse import quote, unquote

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_TRAD = os.path.join(RAIZ, 'tools', 'traducoes')
SITE = 'https://www.pcinfor.pt/'

# código da pasta, lang do HTML, hreflang, nome curto, nome da língua
LINGUAS = [
    ('pt', 'pt-PT', 'pt-PT', 'PT', 'Português'),
    ('en', 'en', 'en', 'EN', 'English'),
    ('fr', 'fr', 'fr', 'FR', 'Français'),
    ('es', 'es', 'es', 'ES', 'Español'),
    ('de', 'de', 'de', 'DE', 'Deutsch'),
    ('zh', 'zh-Hans', 'zh-Hans', '中文', '简体中文'),
]
OUTRAS = [l[0] for l in LINGUAS[1:]]
ROTULO_SELETOR = {'pt': 'Língua', 'en': 'Language', 'fr': 'Langue', 'es': 'Idioma',
                  'de': 'Sprache', 'zh': '语言'}

PAGINAS_LEGAIS = {'condicoes/index.html', 'privacidade/index.html'}
AVISO_LEGAL = {
    'en': 'This translation is for information only. If there is any difference, the <a href="{url}" lang="pt-PT">Portuguese version</a> prevails.',
    'fr': 'Cette traduction est fournie à titre informatif. En cas de divergence, la <a href="{url}" lang="pt-PT">version portugaise</a> fait foi.',
    'es': 'Esta traducción es solo informativa. En caso de diferencia, prevalece la <a href="{url}" lang="pt-PT">versión en portugués</a>.',
    'de': 'Diese Übersetzung dient nur zur Information. Bei Abweichungen gilt die <a href="{url}" lang="pt-PT">portugiesische Fassung</a>.',
    'zh': '本译文仅供参考。如有出入，以<a href="{url}" lang="pt-PT">葡萄牙语版本</a>为准。',
}

IGNORAR_PASTAS = {'.git', 'assinatura', 'tools', 'img', 'fonts', 'video', 'capturas'} | set(OUTRAS)

INLINE = {'a', 'strong', 'b', 'em', 'i', 's', 'u', 'sup', 'sub', 'abbr', 'mark', 'time', 'label', 'br', 'wbr'}
VAZIAS = {'br', 'wbr', 'img', 'input', 'meta', 'link', 'hr', 'source', 'area', 'col', 'base', 'embed', 'track'}
ATRIBUTOS_TEXTO = ('alt', 'title', 'aria-label', 'placeholder')
ATRIBUTOS_URL = ('href', 'src', 'action', 'poster')

RE_TOKEN = re.compile(r'(<!--.*?-->|<script\b.*?</script\s*>|<style\b.*?</style\s*>|<svg\b.*?</svg\s*>|<![^>]*>|<[^>]+>)',
                      re.S | re.I)
RE_ATTR = re.compile(r'([a-zA-Z_:][-a-zA-Z0-9_:.]*)(\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'>]+)))?')
RE_NUM = re.compile(r'\d[\d.,]*\s?€|(?<![\w.,/:\-–#+×])\d+(?![\w.,/:\-–×″%+])')
RE_SO_ENDERECO = re.compile(r'^[\w.@/+\-]+\.[a-z]{2,}[\w/.\-]*$')

MARCA_INI = {'LINGUAS': '<!-- LINGUAS:INICIO -->', 'HREFLANG': '<!-- HREFLANG:INICIO -->'}
MARCA_FIM = {'LINGUAS': '<!-- LINGUAS:FIM -->', 'HREFLANG': '<!-- HREFLANG:FIM -->'}


# ---------------------------------------------------------------- páginas
def paginas():
    lista = []
    for pasta, subpastas, ficheiros in os.walk(RAIZ):
        rel = os.path.relpath(pasta, RAIZ)
        partes = [] if rel == '.' else rel.split(os.sep)
        if partes and partes[0] in IGNORAR_PASTAS:
            subpastas[:] = []
            continue
        subpastas[:] = [s for s in subpastas if not (not partes and s in IGNORAR_PASTAS)]
        for f in ficheiros:
            if f.endswith('.html'):
                lista.append('/'.join(partes + [f]))
    return sorted(lista)


def e_redirecionamento(html):
    return 'http-equiv="refresh"' in html


# ---------------------------------------------------------------- seletor e hreflang
def caminho_lingua(codigo, pagina):
    return pagina if codigo == 'pt' else codigo + '/' + pagina


def url_publico(codigo, pagina):
    p = caminho_lingua(codigo, pagina)
    if p.endswith('index.html'):
        p = p[:-len('index.html')]
    return SITE + p


def bloco_hreflang(pagina):
    linhas = ['<link rel="alternate" hreflang="%s" href="%s">' % (h, url_publico(c, pagina))
              for c, _, h, _, _ in LINGUAS]
    linhas.append('<link rel="alternate" hreflang="x-default" href="%s">' % url_publico('pt', pagina))
    return MARCA_INI['HREFLANG'] + '\n' + '\n'.join(linhas) + '\n' + MARCA_FIM['HREFLANG']


def bloco_seletor(atual, pagina):
    fundo = '../' * (caminho_lingua(atual, pagina).count('/'))
    curto = {c: n for c, _, _, n, _ in LINGUAS}
    itens = []
    for c, lang, _, _, nome in LINGUAS:
        href = fundo + caminho_lingua(c, pagina)
        marca = ' class="atual" aria-current="true"' if c == atual else ''
        itens.append('        <a href="%s" lang="%s" hreflang="%s"%s>%s</a>' % (href, lang, lang, marca, nome))
    return ('%s\n      <details class="linguas">\n'
            '        <summary aria-label="%s"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/>'
            '<path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>%s</summary>\n'
            '        <div class="linguas-lista">\n%s\n        </div>\n      </details>\n      %s') % (
        MARCA_INI['LINGUAS'], ROTULO_SELETOR[atual], curto[atual], '\n'.join(itens), MARCA_FIM['LINGUAS'])


def tirar_bloco(html, nome):
    return re.sub(r'\s*' + re.escape(MARCA_INI[nome]) + r'.*?' + re.escape(MARCA_FIM[nome]), '', html, flags=re.S)


def por_blocos(html, codigo, pagina):
    """Põe o hreflang no <head> e o seletor no fim do nav.menu (páginas normais)."""
    html = tirar_bloco(tirar_bloco(html, 'HREFLANG'), 'LINGUAS')
    if e_redirecionamento(html):
        return html
    html = html.replace('</head>', bloco_hreflang(pagina) + '\n</head>', 1)
    m = re.search(r'<nav class="menu"[^>]*>.*?(\n?\s*)</nav>', html, re.S)
    if m:
        pos = m.start(1)
        html = html[:pos] + '\n      ' + bloco_seletor(codigo, pagina) + html[pos:]
    return html


# ---------------------------------------------------------------- tokens e unidades
class Token:
    __slots__ = ('raw', 'tipo', 'nome', 'fim')

    def __init__(self, raw):
        self.raw = raw
        if raw.startswith('<!--') or raw.startswith('<!') or raw.lower().startswith(('<script', '<style', '<svg')):
            self.tipo, self.nome, self.fim = 'outro', '', False
        elif raw.startswith('<'):
            m = re.match(r'<\s*(/)?\s*([a-zA-Z0-9]+)', raw)
            self.tipo = 'tag'
            self.fim = bool(m and m.group(1))
            self.nome = m.group(2).lower() if m else ''
        else:
            self.tipo, self.nome, self.fim = 'texto', '', False


def tokens(html):
    out = []
    for parte in RE_TOKEN.split(html):
        if parte:
            out.append(Token(parte))
    return out


def tem_letras(s):
    return re.search(r'[^\W\d_]', s) is not None


def normalizar(s):
    return ' '.join(s.split())


def com_marcas_numeros(texto, numeros):
    def troca(m):
        numeros.append(m.group(0))
        return '[%d]' % len(numeros)
    return RE_NUM.sub(troca, texto)


def precisa_traducao(chave):
    sem = re.sub(r'</?\d+>|<br>|\[\d+\]', ' ', chave)
    sem = normalizar(sem)
    if not tem_letras(sem):
        return False
    if RE_SO_ENDERECO.match(sem):
        return False
    return True


def ident(chave):
    return hashlib.sha1(chave.encode('utf-8')).hexdigest()[:10]


class Unidade:
    """Uma frase: chave (com marcas) e como voltar a montar o HTML."""

    def __init__(self, toks):
        self.tags = {}      # número -> (raw abertura, raw fecho)
        numeros = []
        partes = []
        pilha = []
        n = 0
        for t in toks:
            if t.tipo == 'texto':
                partes.append(com_marcas_numeros(t.raw, numeros))
            elif t.nome in ('br', 'wbr'):
                partes.append('<br>' if t.nome == 'br' else '')
                self.tags.setdefault('br', t.raw)
            elif not t.fim:
                n += 1
                pilha.append(n)
                self.tags[n] = [t.raw, None]
                partes.append('<%d>' % n)
            else:
                k = pilha.pop()
                self.tags[k][1] = t.raw
                partes.append('</%d>' % k)
        self.numeros = numeros
        self.chave = normalizar(''.join(partes))
        self.id = ident(self.chave)

    def montar(self, traducao):
        def tag(m):
            fecho, k = m.group(1), int(m.group(2))
            return self.tags[k][1] if fecho else self.tags[k][0]
        s = re.sub(r'<(/)?(\d+)>', tag, traducao)
        s = s.replace('<br>', self.tags.get('br', '<br>'))
        return re.sub(r'\[(\d+)\]', lambda m: self.numeros[int(m.group(1)) - 1], s)


def marcas(s):
    return sorted(re.findall(r'</?\d+>|\[\d+\]', s))


def dividir_em_unidades(toks):
    """Devolve lista de (inicio, fim, Unidade) com índices de tokens [inicio, fim)."""
    unidades = []
    corrida = []

    def fechar():
        if not corrida:
            return
        # etiquetas sem par dentro da corrida partem-na
        pilha, sem_par = [], set()
        for i in corrida:
            t = toks[i]
            if t.tipo != 'tag' or t.nome in VAZIAS:
                continue
            if not t.fim:
                pilha.append(i)
            elif pilha and toks[pilha[-1]].nome == t.nome:
                pilha.pop()
            else:
                sem_par.add(i)
        sem_par.update(pilha)
        bocado = []
        for i in corrida + [None]:
            if i is None or i in sem_par:
                guardar(bocado)
                bocado = []
            else:
                bocado.append(i)
        corrida.clear()

    def guardar(idx):
        # tirar espaços e <br> das pontas
        while idx and ((toks[idx[0]].tipo == 'texto' and not toks[idx[0]].raw.strip()) or toks[idx[0]].nome == 'br'):
            idx = idx[1:]
        while idx and ((toks[idx[-1]].tipo == 'texto' and not toks[idx[-1]].raw.strip()) or toks[idx[-1]].nome == 'br'):
            idx = idx[:-1]
        # tirar etiquetas que embrulham a frase toda
        while len(idx) >= 2 and toks[idx[0]].tipo == 'tag' and not toks[idx[0]].fim and toks[idx[-1]].fim \
                and toks[idx[0]].nome == toks[idx[-1]].nome:
            prof, ok = 0, True
            for j, i in enumerate(idx):
                t = toks[i]
                if t.tipo == 'tag' and t.nome == toks[idx[0]].nome and t.nome not in VAZIAS:
                    prof += -1 if t.fim else 1
                    if prof == 0 and j != len(idx) - 1:
                        ok = False
                        break
            if not ok:
                break
            idx = idx[1:-1]
            while idx and toks[idx[0]].tipo == 'texto' and not toks[idx[0]].raw.strip():
                idx = idx[1:]
            while idx and toks[idx[-1]].tipo == 'texto' and not toks[idx[-1]].raw.strip():
                idx = idx[:-1]
        if not idx or not any(toks[i].tipo == 'texto' and tem_letras(toks[i].raw) for i in idx):
            return
        # a frase tem de ser contígua
        idx = list(range(idx[0], idx[-1] + 1))
        # espaços nas pontas do primeiro/último texto ficam fora
        u = Unidade([toks[i] for i in idx])
        if precisa_traducao(u.chave):
            unidades.append((idx[0], idx[-1] + 1, u))

    dentro_title = False
    for i, t in enumerate(toks):
        if t.tipo == 'texto':
            corrida.append(i)
        elif t.tipo == 'tag' and t.nome in INLINE:
            corrida.append(i)
        else:
            fechar()
    fechar()
    return unidades


def atributos(raw):
    """Lista de (nome, valor, início, fim do valor) dos atributos de uma etiqueta."""
    m = re.match(r'<\s*[a-zA-Z0-9]+', raw)
    pos = m.end() if m else 1
    out = []
    for a in RE_ATTR.finditer(raw, pos):
        if a.group(2) is None:
            continue
        for g in (3, 4, 5):
            if a.group(g) is not None:
                out.append((a.group(1).lower(), a.group(g), a.start(g), a.end(g)))
                break
    return out


def chave_texto_simples(texto):
    numeros = []
    chave = normalizar(com_marcas_numeros(texto, numeros))
    return chave, numeros


def unidades_de_atributos(t):
    """Frases dentro dos atributos de uma etiqueta: (início, fim, chave, números, tipo)."""
    if t.tipo != 'tag' or t.fim:
        return []
    attrs = atributos(t.raw)
    d = {n: v for n, v, _, _ in attrs}
    out = []
    for nome, valor, a, b in attrs:
        tipo = None
        if nome in ATRIBUTOS_TEXTO:
            tipo = 'attr'
        elif nome == 'content' and t.nome == 'meta' and d.get('name') == 'description':
            tipo = 'attr'
        elif nome == 'href' and valor.startswith('https://wa.me/') and '?text=' in valor:
            tipo = 'whats'
        if not tipo:
            continue
        texto = unquote(valor.split('?text=', 1)[1]) if tipo == 'whats' else valor
        chave, numeros = chave_texto_simples(texto)
        if precisa_traducao(chave):
            out.append((a, b, chave, numeros, tipo, valor))
    return out


# ---------------------------------------------------------------- caminhos
def reescrever_url(url, pagina):
    """Numa página de língua (uma pasta mais funda), os ficheiros partilhados (css, img, js…)
    ficam um nível acima; as páginas .html continuam dentro da pasta da língua."""
    if not url or re.match(r'^([a-z][a-z0-9+.-]*:|#|/|\?)', url, re.I):
        return url
    caminho = re.split(r'[?#]', url, maxsplit=1)[0]
    base = os.path.dirname(pagina)
    alvo = os.path.normpath(os.path.join(base, caminho)) if caminho else pagina
    if caminho == '' or caminho.endswith('/') or caminho.endswith('.html') or os.path.isdir(os.path.join(RAIZ, alvo)):
        return url
    return '../' + url


def reescrever_tag(raw, pagina):
    attrs = atributos(raw)
    for nome, valor, a, b in reversed(attrs):
        novo = valor
        if nome in ATRIBUTOS_URL:
            novo = reescrever_url(valor, pagina)
        elif nome == 'content' and 'url=' in valor:
            novo = re.sub(r'url=(\S+)', lambda m: 'url=' + reescrever_url(m.group(1), pagina), valor)
        if novo != valor:
            raw = raw[:a] + novo + raw[b:]
    return raw


# ---------------------------------------------------------------- traduções
def ler_json(nome, vazio):
    p = os.path.join(PASTA_TRAD, nome)
    if os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    return vazio


def gravar_json(nome, dados):
    os.makedirs(PASTA_TRAD, exist_ok=True)
    with open(os.path.join(PASTA_TRAD, nome), 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False, indent=0, sort_keys=True)
        f.write('\n')


def escapar_attr(s):
    return s.replace('&', '&amp;').replace('"', '&quot;').replace('&amp;amp;', '&amp;') \
        .replace('&amp;quot;', '&quot;').replace('&amp;nbsp;', '&nbsp;')


def traduzir_pagina(html, pagina, codigo, trad, iguais, falta, usados):
    html = tirar_bloco(tirar_bloco(html, 'HREFLANG'), 'LINGUAS')
    toks = tokens(html)
    unidades = dividir_em_unidades(toks)

    def obter(chave):
        i = ident(chave)
        usados.add(i)
        if i in iguais:
            return None
        t = trad.get(i)
        if t is None:
            falta.setdefault(i, chave)
            return None
        if marcas(t) != marcas(chave):
            print('  ! [%s] marcas diferentes em %s: %s' % (codigo, i, chave[:70]), file=sys.stderr)
            falta.setdefault(i, chave)
            return None
        return t

    # atributos e caminhos, etiqueta a etiqueta
    for t in toks:
        if t.tipo == 'outro' and t.raw.lower().startswith('<script'):
            fim_abertura = t.raw.index('>') + 1
            t.raw = reescrever_tag(t.raw[:fim_abertura], pagina) + t.raw[fim_abertura:]
            continue
        if t.tipo != 'tag' or t.fim:
            continue
        raw = t.raw
        for a, b, chave, numeros, tipo, valor in sorted(unidades_de_atributos(t), key=lambda x: -x[0]):
            tr = obter(chave)
            if tr is None:
                continue
            texto = re.sub(r'\[(\d+)\]', lambda m: numeros[int(m.group(1)) - 1], tr)
            if tipo == 'whats':
                novo = valor.split('?text=', 1)[0] + '?text=' + quote(texto, safe='')
            else:
                novo = escapar_attr(texto)
            raw = raw[:a] + novo + raw[b:]
        t.raw = reescrever_tag(raw, pagina)
        if t.nome == 'html':
            t.raw = re.sub(r'lang="[^"]*"', 'lang="%s"' % dict((l[0], l[1]) for l in LINGUAS)[codigo], t.raw)

    # frases do texto
    saida = []
    i = 0
    pos_unidade = {u[0]: u for u in unidades}
    while i < len(toks):
        if i in pos_unidade:
            ini, fim, u = pos_unidade[i]
            tr = obter(u.chave)
            if tr is None:
                saida.extend(t.raw for t in toks[ini:fim])
            else:
                # manter os espaços das pontas
                primeiro, ultimo = toks[ini].raw, toks[fim - 1].raw
                esq = re.match(r'\s*', primeiro).group(0) if toks[ini].tipo == 'texto' else ''
                dir_ = re.search(r'\s*$', ultimo).group(0) if toks[fim - 1].tipo == 'texto' else ''
                saida.append(esq + u.montar(tr) + dir_)
            i = fim
        else:
            saida.append(toks[i].raw)
            i += 1
    html = ''.join(saida)

    # nas páginas legais, avisar que a versão em português é a que vale
    if pagina in PAGINAS_LEGAIS:
        aviso = ('<p class="aviso-lingua">' + AVISO_LEGAL[codigo].format(
            url='../../' + pagina.rsplit('/', 1)[0] + '/') + '</p>')
        html = re.sub(r'(<p class="atualizado">.*?</p>)', lambda m: m.group(1) + '\n' + aviso, html, count=1, flags=re.S)

    # canonical da página traduzida
    html = re.sub(r'(<link rel="canonical" href=")' + re.escape(SITE),
                  lambda m: m.group(1) + SITE + codigo + '/', html)
    return por_blocos(html, codigo, pagina)


def recolher(html):
    """Todas as frases (id -> chave) de uma página portuguesa."""
    html = tirar_bloco(tirar_bloco(html, 'HREFLANG'), 'LINGUAS')
    toks = tokens(html)
    out = {}
    for _, _, u in dividir_em_unidades(toks):
        out[u.id] = u.chave
    for t in toks:
        for _, _, chave, _, _, _ in unidades_de_atributos(t):
            out[ident(chave)] = chave
    return out


def importar(codigo, ficheiros):
    trad = ler_json(codigo + '.json', {})
    pt = ler_json('pt.json', {})
    n = 0
    for nome in ficheiros:
        with open(nome, encoding='utf-8') as f:
            for num, linha in enumerate(f, 1):
                linha = linha.rstrip('\n')
                if not linha.strip():
                    continue
                i, _, texto = linha.partition(' ')
                texto = texto.strip()
                if i not in pt:
                    print('  ! %s:%d id desconhecido %s' % (nome, num, i), file=sys.stderr)
                    continue
                if marcas(texto) != marcas(pt[i]):
                    print('  ! %s:%d marcas diferentes (%s): %s' % (nome, num, i, texto[:70]), file=sys.stderr)
                    continue
                trad[i] = texto
                n += 1
    gravar_json(codigo + '.json', trad)
    print('%s: %d traduções importadas' % (codigo, n))


def main():
    os.chdir(RAIZ)
    if len(sys.argv) > 3 and sys.argv[1] == '--importar':
        importar(sys.argv[2], sys.argv[3:])
        return
    lista = paginas()
    textos = {}
    pt = {}
    for p in lista:
        with open(p, encoding='utf-8') as f:
            html = f.read()
        novo = por_blocos(html, 'pt', p)
        if novo != html:
            with open(p, 'w', encoding='utf-8') as f:
                f.write(novo)
        textos[p] = novo
        pt.update(recolher(novo))
    gravar_json('pt.json', pt)

    iguais = set(ler_json('iguais.json', []))
    relatorio = {}
    for codigo in OUTRAS:
        trad = ler_json(codigo + '.json', {})
        falta, usados = {}, set()
        for p in lista:
            destino = os.path.join(codigo, p)
            os.makedirs(os.path.dirname(destino) or '.', exist_ok=True)
            html = traduzir_pagina(textos[p], p, codigo, trad, iguais, falta, usados)
            with open(destino, 'w', encoding='utf-8') as f:
                f.write(html)
        # páginas que deixaram de existir em português
        for pasta, _, ficheiros in os.walk(codigo):
            for f in ficheiros:
                rel = os.path.relpath(os.path.join(pasta, f), codigo).replace(os.sep, '/')
                if f.endswith('.html') and rel not in textos:
                    os.remove(os.path.join(pasta, f))
        relatorio[codigo] = falta
        nao_usadas = len(set(trad) - usados)
        print('%s: %d páginas, %d frases por traduzir%s' % (
            codigo, len(lista), len(falta), (', %d traduções antigas sem uso' % nao_usadas) if nao_usadas else ''))

    if '--em-falta' in sys.argv:
        gravar_json('em-falta.json', relatorio)
        print('Frases em falta escritas em tools/traducoes/em-falta.json')


if __name__ == '__main__':
    main()
