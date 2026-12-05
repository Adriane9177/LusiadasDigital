"""Converte o OCR (hOCR do Internet Archive) do Dicionário d'Os Lusíadas de
Afrânio Peixoto e Pedro A. Pinto (1924) em TEI-XML.

Entrada:  fonte/dicionariodoslus00peix_hocr.html (baixado do IA se faltar),
          fonte/dicionariodoslus00peix_scandata.xml (mapa folha -> página)
Saída:    ../dicionarioPeixotoPinto.xml       (TEI, um <entry> por verbete)
          revisao_verbetes.csv                (verbetes que pedem conferência)

Uso (na raiz do repositório):
    python -I LusiadasTextos/dicionario/extrair_verbetes.py

O dicionário propriamente dito vai da p. 61 à p. 616. Cada verbete começa
na margem esquerda ("Abalar, sacudir, partir:"); as abonações vêm recuadas
(~120 px), com a referência (canto.estrofe) no fim; "Ib." repete o canto da
abonação anterior; "V. cantos (2.19), (57); (3.7)" lista outras ocorrências.
A página digitalizada é inclinada, então o recuo é medido em relação à
posição das abonações naquela altura da página, não a um x fixo.

O texto é mantido como no OCR (ortografia de 1924). Nada é corrigido aqui:
o arquivo de revisão indica o que conferir com o fac-símile.
"""
import csv
import re
import statistics
import sys
import unicodedata
from pathlib import Path

from lxml import etree

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from hocr_linhas import extrair  # noqa: E402

ITEM = "dicionariodoslus00peix"
TEI = "http://www.tei-c.org/ns/1.0"
XML = "http://www.w3.org/XML/1998/namespace"
PRIMEIRA, ULTIMA = 61, 616  # páginas impressas do dicionário

ESTROFES = {1: 106, 2: 113, 3: 143, 4: 104, 5: 100, 6: 99, 7: 87, 8: 99, 9: 95, 10: 156}

ASPAS = "“”\"„«»'‘’`"
CITACAO = re.compile(r"\(\s*(\d{1,2})\s*[.,:;]\s*(\d{1,3})\s*\)")
IBIDEM = re.compile(r"\(\s*[IlTt1][bd]\.?\s*,?\s*(\d{1,3})?\s*\)")
VER = re.compile(r"^[VY][.:,;]?\s*[cC]anto")
INICIAL = re.compile(r"^[A-ZÁÉÍÓÚÂÊÔÃÕÇÀÜ]")


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def ident(orth):
    base = re.sub(r"[^a-z0-9]+", "-", sem_acento(orth).lower()).strip("-") or "x"
    return base if base[0].isalpha() else "v-" + base


def mapa_paginas():
    arvore = etree.parse(str(AQUI / "fonte" / f"{ITEM}_scandata.xml"))
    return {int(p.findtext("pageNumber")): int(p.get("leafNum"))
            for p in arvore.iter("page") if (p.findtext("pageNumber") or "").isdigit()}


def facs(folha):
    return f"https://archive.org/details/{ITEM}/page/n{folha - 1}/mode/1up"


# ---------------------------------------------------------------------------
# Linhas de cada página
# ---------------------------------------------------------------------------

def linhas_do_corpo(folha):
    altura = folha["bbox"][3]
    corpo = []
    for l in folha["linhas"]:
        x0, y0, x1, y1 = l["bbox"]
        t = l["texto"].strip()
        if not t or (l["fsize"] or 0) < 38:
            continue  # ruído (manchas, letras do verso da folha)
        if y0 < 440 and len(t) < 30 and not t.startswith(tuple(ASPAS)):
            continue  # cabeço: número da página
        if y0 > altura - 700 and (re.match(r"^Dicion", t) or len(t) < 5):
            continue  # assinatura do caderno ("Dicionario 38")
        corpo.append(l)
    corpo.sort(key=lambda l: l["bbox"][1])
    return corpo


def x_texto(l):
    """x0 da linha, descontando a aspa de abertura, que fica pendurada à esquerda."""
    return l["bbox"][0]


def ajuste_abonacoes(linhas):
    """x esperado de uma abonação em função de y (reta robusta) ou None."""
    # linhas que começam com aspas, ou que terminam com (canto.estrofe) sem ser "V. cantos"
    pts = [(l["bbox"][1], x_texto(l)) for l in linhas
           if l["texto"].lstrip()[:1] in ASPAS
           or (CITACAO.search(l["texto"][-14:]) and not VER.match(limpar_inicio(l["texto"]))
               and l["texto"].count("(") == 1)]
    if len(pts) < 2:
        return None
    def reta(p):
        if len(p) < 3:
            m = statistics.median(x for _, x in p)
            return 0.0, m
        my = statistics.mean(y for y, _ in p)
        mx = statistics.mean(x for _, x in p)
        vy = sum((y - my) ** 2 for y, _ in p) or 1
        b = sum((y - my) * (x - mx) for y, x in p) / vy
        b = max(-0.03, min(0.03, b))  # inclinação plausível
        return b, mx - b * my
    b, a = reta(pts)
    # descarta quem se afasta (aspas em notas, linhas tortas) e refaz
    bons = [(y, x) for y, x in pts if abs(x - (a + b * y)) < 40]
    if len(bons) >= 2:
        b, a = reta(bons)
    return a, b


def limpar_inicio(t):
    """Tira lixo de OCR antes da palavra-entrada: '�Vez,' 'c Variamente,'."""
    t = t.lstrip(" .,;:|'\"“”‘’*-_~•")
    m = re.match(r"^[a-zçé]\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])", t)
    if m:
        t = t[m.end():]
    return t


# ---------------------------------------------------------------------------
# Construção do TEI
# ---------------------------------------------------------------------------

def E(tag, texto=None, **attrs):
    el = etree.Element(f"{{{TEI}}}{tag}")
    for k, v in attrs.items():
        el.set(k, v)
    if texto is not None:
        el.text = texto
    return el


def juntar(a, b):
    """Concatena linhas desfazendo a hifenização de fim de linha."""
    if not a:
        return b
    if a.endswith("-") and b[:1].islower():
        return a[:-1] + b
    return a + " " + b


class Verbete:
    def __init__(self, texto, pagina, folha, conf):
        self.cabeca = texto
        self.pagina, self.folha = pagina, folha
        self.partes = []          # [(tipo, texto, pagina_em_que_começa)]
        self.confs = [conf]
        self.problemas = []
        self.orth, self.flexao, self.definicao = self._cabeca(texto)

    def _cabeca(self, t):
        t = limpar_inicio(t)
        # palavra-entrada = até a primeira vírgula/dois-pontos (fora de parênteses)
        m = re.match(r"^([^,:(]+(?:\([^)]*\))?[^,:]*?)\s*[,:]\s*(.*)$", t)
        if m:
            orth, resto = m.group(1).strip(), m.group(2)
        else:
            orth, resto = t.split(" ")[0], " ".join(t.split(" ")[1:])
            self.problemas.append("sem vírgula após a entrada")
        if len(orth.split()) > 3 and "(" not in orth:
            self.problemas.append("entrada longa (vírgula perdida no OCR?)")
            orth, resto = orth.split()[0], " ".join(orth.split()[1:]) + ", " + resto
        flex = re.match(r"^((?:(?:a|o|os|as|es|ões|ã|ãs)\s*,\s*)+)", resto)
        flexao = None
        if flex and not resto.startswith(("a ", "o ")):
            flexao = flex.group(1).strip(" ,")
            resto = resto[flex.end():]
        return orth.rstrip(" .;"), flexao, resto.strip()

    def adicionar(self, tipo, texto, pagina, conf):
        self.confs.append(conf)
        if self.partes and self.partes[-1][0] == tipo and tipo in ("def", "nota", "ver", "abon") \
                and not (tipo == "abon" and self.partes[-1][3]):
            ant = self.partes[-1]
            self.partes[-1] = (tipo, juntar(ant[1], texto), ant[2], fecha_citacao(texto) if tipo == "abon" else False)
        else:
            self.partes.append((tipo, texto, pagina, fecha_citacao(texto) if tipo == "abon" else False))

    @property
    def conf(self):
        return round(statistics.mean(self.confs))


def fecha_citacao(t):
    t = t.rstrip(" .;:,|")
    return bool(re.search(r"(\)|\d)$", t))


def referencias(texto, canto_atual):
    """Extrai (canto, estrofe) de um texto, resolvendo 'Ib.' e números soltos."""
    refs, ruins = [], []
    pos = 0
    toks = re.finditer(r"\(?\s*(\d{1,2})\s*[.,:;]\s*(\d{1,3})\s*\)?|\(\s*[IlTt1][bd]\.?\s*,?\s*(\d{1,3})?\s*\)|\(\s*(\d{1,3})\s*\)", texto)
    for m in toks:
        if m.group(1):
            c, e = int(m.group(1)), int(m.group(2))
        elif not (m.group(3) or m.group(4)):  # (Ib.) = mesma estrofe
            if refs:
                refs.append(refs[-1][:2] + (m.group(0).strip(),))
            elif ULTIMA_REF[0]:
                refs.append(ULTIMA_REF[0] + (m.group(0).strip(),))
            continue
        else:
            c, e = canto_atual, int(m.group(3) or m.group(4))
        if c and c in ESTROFES and 1 <= e <= ESTROFES[c]:
            refs.append((c, e, m.group(0).strip()))
            canto_atual = c
        else:
            ruins.append(m.group(0).strip())
        pos = m.end()
    if refs:
        ULTIMA_REF[0] = refs[-1][:2]
    return refs, ruins, canto_atual


ULTIMA_REF = [None]


def montar_entry(v, xml_id):
    ULTIMA_REF[0] = None
    entry = E("entry")
    entry.set(f"{{{XML}}}id", xml_id)
    entry.set("cert", "high" if v.conf >= 88 else "medium" if v.conf >= 75 else "low")
    form = E("form", type="lemma")
    form.append(E("orth", v.orth))
    if v.flexao:
        form.append(E("gram", v.flexao, type="flexao"))
    entry.append(form)
    sense = E("sense")
    entry.append(sense)
    if v.definicao:
        sense.append(E("def", v.definicao))

    canto, ocorrencias = None, []
    pagina_atual = v.pagina
    for tipo, texto, pagina, _ in v.partes:
        if pagina != pagina_atual:
            alvo = sense if len(sense) else entry
            alvo.append(E("pb", n=str(pagina), facs=facs(PAGINAS[pagina])))
            pagina_atual = pagina
        if tipo == "def":
            if len(sense) and sense[-1].tag == f"{{{TEI}}}def" and not any(
                    p.tag == f"{{{TEI}}}cit" for p in sense):
                sense[-1].text = juntar(sense[-1].text or "", texto)
            elif not len(sense):
                sense.append(E("def", texto))
            else:  # nova acepção depois de abonações ("Outras, elidido:")
                sense = E("sense")
                entry.append(sense)
                sense.append(E("def", texto))
        elif tipo == "abon":
            refs_m = sorted(list(CITACAO.finditer(texto)) + list(IBIDEM.finditer(texto)),
                            key=lambda m: m.start())
            pedacos = [(texto[m_ini:m.start()], m) for m_ini, m in
                       zip([0] + [m.end() for m in refs_m], refs_m)]
            resto = texto[refs_m[-1].end():] if refs_m else texto
            if resto.strip(" .,;:|" + ASPAS):
                pedacos.append((resto, None))
            for trecho, m in pedacos:
                quote = trecho.strip().strip(ASPAS + " ").rstrip(" ,;:").strip(ASPAS + " .")
                if not quote and m is None:
                    continue
                cit = E("cit", type="abonacao")
                cit.append(E("quote", quote))
                if m is not None:
                    refs, ruins, canto = referencias(m.group(0), canto)
                    for c, e, bruto in refs:
                        cit.append(E("ref", f"({c}.{e})", type="estrofe", cRef=f"{c}.{e}"))
                        ocorrencias.append((c, e))
                    if ruins:
                        v.problemas.append("referência inválida: " + " ".join(ruins))
                        cit.append(E("note", m.group(0).strip(), type="ocr"))
                else:
                    v.problemas.append(f"abonação sem referência: “{quote[:40]}”")
                sense.append(cit)
        elif tipo == "ver":
            refs, ruins, canto = referencias(texto, canto)
            xr = E("xr", type="ocorrencias")
            xr.text = "V. cantos "
            for i, (c, e, _) in enumerate(refs):
                r = E("ref", f"({c}.{e})", type="estrofe", cRef=f"{c}.{e}")
                r.tail = "; " if i < len(refs) - 1 else ""
                xr.append(r)
                ocorrencias.append((c, e))
            if ruins or not refs:
                v.problemas.append("lista de ocorrências com OCR duvidoso: " + texto[:80])
                xr.append(E("note", texto, type="ocr"))
            sense.append(xr)
        elif tipo == "nota":
            if texto.rstrip(" .|").endswith(":") and len(texto) < 80 and len(sense):
                sense = E("sense")
                entry.append(sense)
                sense.append(E("def", texto))
            else:
                sense.append(E("note", texto))
    return entry, ocorrencias


PAGINAS = {}
MODELO = ('<?xml-model href="http://www.tei-c.org/release/xml/tei/custom/schema/relaxng/tei_all.rng" '
          'schematypens="http://relaxng.org/ns/structure/1.0" type="application/xml"?>\n')


def processar(hocr):
    PAGINAS.update(mapa_paginas())
    folhas = extrair(str(hocr))
    verbetes, letras = [], []
    atual = None
    ajuste_anterior = {0: None, 1: None}
    for pagina in range(PRIMEIRA, ULTIMA + 1):
        folha_n = PAGINAS[pagina]
        linhas = linhas_do_corpo(folhas[folha_n])
        aj = ajuste_abonacoes(linhas) or ajuste_anterior[folha_n % 2]
        if aj is None:
            continue
        ajuste_anterior[folha_n % 2] = aj
        a, b = aj
        nota_aberta = False
        for l in linhas:
            x0, y0 = l["bbox"][:2]
            t = l["texto"].strip()
            if (l["fsize"] or 0) > 85 and re.fullmatch(r"[A-ZÇ]\.?", t):
                letras.append((len(verbetes), t[0]))
                continue
            if (l["fsize"] or 0) > 120:
                continue  # título "DICIONARIO D'OS LUSIADAS"
            dx = x_texto(l) - (a + b * y0)
            limpo = limpar_inicio(t)
            if dx < -90 and INICIAL.match(limpo) and not VER.match(limpo):
                atual = Verbete(t, pagina, folha_n, l["conf"])
                atual.altura = round(y0 / folhas[folha_n]["bbox"][3], 4)
                verbetes.append(atual)
                nota_aberta = False
                continue
            if atual is None:
                continue
            if VER.match(limpo) or (atual.partes and atual.partes[-1][0] == "ver" and re.match(r"^[\s(\d.,;:)]+", t) and dx > -30):
                atual.adicionar("ver", t, pagina, l["conf"])
                nota_aberta = False
            elif dx < -30 and not (t[:1] in ASPAS and dx > -90):
                if atual.partes and atual.partes[-1][0] in ("def",) or not atual.partes:
                    atual.adicionar("def", t, pagina, l["conf"])
                elif t[:1].islower() and atual.partes and atual.partes[-1][1].endswith("-"):
                    tipo = atual.partes[-1][0]
                    atual.adicionar(tipo, t, pagina, l["conf"])
                else:
                    atual.adicionar("def", t, pagina, l["conf"])  # nova acepção
                nota_aberta = False
            elif (dx >= 35 and t[:1] not in ASPAS) or (nota_aberta and dx >= 90):
                if nota_aberta and dx >= 90:
                    atual.adicionar("nota", t, pagina, l["conf"])
                else:  # começo de nota ou de rótulo de acepção: parte nova
                    atual.partes.append(("nota", t, pagina, True))
                    atual.confs.append(l["conf"])
                nota_aberta = True
            else:
                nota_aberta = False
                atual.adicionar("abon", t, pagina, l["conf"])
    return verbetes, letras


def chave(orth):
    return re.sub(r"[^a-z]", "", sem_acento(orth).lower())


def em_ordem(verbetes):
    """Índices da maior subsequência alfabeticamente não decrescente (O(n log n))."""
    import bisect
    chaves = [chave(v.orth) for v in verbetes]
    caudas, idx_caudas, pai = [], [], [-1] * len(chaves)
    for i, k in enumerate(chaves):
        j = bisect.bisect_right(caudas, k)
        if j == len(caudas):
            caudas.append(k)
            idx_caudas.append(i)
        else:
            caudas[j] = k
            idx_caudas[j] = i
        pai[i] = idx_caudas[j - 1] if j else -1
    bons, i = set(), idx_caudas[-1] if idx_caudas else -1
    while i >= 0:
        bons.add(i)
        i = pai[i]
    return bons


def reincorporar_falsos(verbetes):
    """Uma "entrada" fora da ordem alfabética cuja inicial nem é a da seção é,
    quase sempre, uma linha de abonação ou de nota que o OCR deslocou para a
    margem: ela volta para o verbete anterior, como texto."""
    bons = em_ordem(verbetes)
    resultado = []
    for i, v in enumerate(verbetes):
        v.fora_de_ordem = i not in bons
        if v.fora_de_ordem and resultado:
            ant = max((j for j in bons if j < i), default=None)
            prox = min((j for j in bons if j > i), default=None)
            iniciais = {chave(verbetes[j].orth)[:1] for j in (ant, prox) if j is not None}
            if chave(v.orth)[:1] not in iniciais:
                dono = resultado[-1]
                dono.partes.append(("abon", v.cabeca, v.pagina, fecha_citacao(v.cabeca)))
                dono.partes.extend(v.partes)
                dono.confs.extend(v.confs)
                dono.problemas.append(f"linha “{v.cabeca[:40]}” reincorporada (era tida como entrada)")
                continue
        resultado.append(v)
    return resultado


def base_homografo(orth):
    """'Mar (1)' e 'Mar (2)' -> 'mar'; locuções ('Onde (por —') não se agrupam."""
    if re.search(r"\((?!\s*\d+\s*\))", orth):
        return None
    return chave(re.sub(r"\(\s*\d+\s*\)", "", orth))


def agrupar_homografos(body):
    """Verbetes seguidos com a mesma entrada ("Que", "Que", ...; "Mar (1)",
    "Mar (2)") vão para um <superEntry xml:id="hom-que">. Uma palavra do poema
    cujo sentido ainda não foi escolhido aponta para o superEntry."""
    for div in body.iterfind(f"{{{TEI}}}div"):
        filhos = list(div)
        i = 0
        while i < len(filhos):
            el = filhos[i]
            if el.tag != f"{{{TEI}}}entry":
                i += 1
                continue
            base = base_homografo(el.findtext(f"{{{TEI}}}form/{{{TEI}}}orth") or "")
            grupo, j = [el], i + 1
            while base and j < len(filhos):
                prox = filhos[j]
                if prox.tag == f"{{{TEI}}}pb":
                    j += 1
                    continue
                if prox.tag == f"{{{TEI}}}entry" and base_homografo(
                        prox.findtext(f"{{{TEI}}}form/{{{TEI}}}orth") or "") == base:
                    grupo.append(prox)
                    j += 1
                    continue
                break
            if len(grupo) > 1:
                sup = E("superEntry")
                sup.set(f"{{{XML}}}id", "hom-" + (ident(base) if base else "x"))
                el.addprevious(sup)
                for k in range(i, j):  # inclui os <pb> do meio
                    sup.append(filhos[k])
                # um <pb> no fim do grupo pertence ao que vem depois
                while sup[-1].tag == f"{{{TEI}}}pb":
                    sup.addnext(sup[-1])
                # superEntry não admite <pb>: ele entra no começo do verbete seguinte
                for pb in sup.findall(f"{{{TEI}}}pb"):
                    pb.getnext().insert(0, pb)
            i = j if len(grupo) > 1 else i + 1


def cabecalho():
    return etree.fromstring(f"""<teiHeader xmlns="{TEI}">
  <fileDesc>
    <titleStmt>
      <title>Dicionario d'Os Lusiadas de Luis de Camões</title>
      <author>Afrânio Peixoto</author>
      <author>Pedro A. Pinto</author>
      <respStmt>
        <resp>Transcrição automática (OCR do Internet Archive) e codificação TEI, a revisar</resp>
        <name>Projeto Lusíadas Digital</name>
      </respStmt>
    </titleStmt>
    <publicationStmt>
      <publisher>Projeto Lusíadas Digital</publisher>
      <availability><p>Transcrição de obra de 1924; ver o estado de direitos antes de publicar.</p></availability>
    </publicationStmt>
    <sourceDesc>
      <bibl>
        <author>Afrânio Peixoto</author> e <author>Pedro A. Pinto</author>.
        <title>Dicionario d'Os Lusiadas de Luis de Camões</title>.
        <pubPlace>Rio de Janeiro</pubPlace>: <publisher>Livraria Francisco Alves</publisher>,
        <date when="1924">1924</date>. Digitalização:
        <ref target="https://archive.org/details/{ITEM}">Internet Archive, {ITEM}</ref>.
      </bibl>
    </sourceDesc>
  </fileDesc>
  <encodingDesc>
    <editorialDecl>
      <p>Texto do dicionário (pp. {PRIMEIRA}-{ULTIMA}) gerado por
      LusiadasTextos/dicionario/extrair_verbetes.py a partir do hOCR do Internet
      Archive. A ortografia de 1924 é mantida. O atributo cert de cada entry
      reflete a confiança média do OCR (high, medium, low); os verbetes com
      problemas detectados estão listados em revisao_verbetes.csv.</p>
      <p>Os pb/@facs apontam para a página no Internet Archive. Em ref/@cRef,
      "4.37" é o canto 4, estrofe 37 d'Os Lusíadas (ver refsDecl). Verbetes
      homógrafos seguidos estão agrupados em superEntry.</p>
    </editorialDecl>
    <refsDecl xml:id="estrofes">
      <citeStructure match="//div[@type='canto']" use="@n" unit="canto">
        <citeStructure match="lg" use="@n" delim="." unit="estrofe"/>
      </citeStructure>
    </refsDecl>
  </encodingDesc>
</teiHeader>""")


def main():
    hocr = AQUI / "fonte" / f"{ITEM}_hocr.html"
    if not hocr.exists():  # 24 MB, fora do git: baixa do Internet Archive
        import urllib.request
        print("baixando", hocr.name, "do Internet Archive...")
        urllib.request.urlretrieve(f"https://archive.org/download/{ITEM}/{hocr.name}", hocr)
    verbetes, letras = processar(hocr)

    raiz = etree.Element(f"{{{TEI}}}TEI", nsmap={None: TEI})
    raiz.append(cabecalho())
    texto = E("text")
    body = E("body")
    texto.append(body)
    raiz.append(texto)

    verbetes = reincorporar_falsos(verbetes)
    usados = {}
    posicoes = {}  # xml_id -> [página, folha, altura na página (0 = topo)]
    inicio_letra = dict(letras)
    div = None
    linhas_csv = []
    pagina_div = None
    anterior = ""
    for i, v in enumerate(verbetes):
        inicial = sem_acento(v.orth[:1]).upper()
        # o OCR da letra capitular é pouco confiável: vale a inicial dos verbetes seguintes
        letra = None
        if i in inicio_letra:
            letra = statistics.mode(sem_acento(w.orth[:1]).upper() for w in verbetes[i:i + 3])
            if div is not None and letra == div.get("n"):
                letra = None
        if div is None or letra or (inicial.isalpha() and inicial > div.get("n") and
                                    all(sem_acento(w.orth[:1]).upper() == inicial
                                        for w in verbetes[i + 1:i + 3])):
            div = E("div", type="letra", n=letra or inicial)
            body.append(div)
        if v.pagina != pagina_div:
            div.append(E("pb", n=str(v.pagina), facs=facs(v.folha)))
            pagina_div = v.pagina
        base = ident(v.orth)
        xml_id, k = base, 1
        while xml_id in usados:
            k += 1
            xml_id = f"{base}-{k}"
        usados[xml_id] = True
        posicoes[xml_id] = [v.pagina, v.folha, getattr(v, "altura", 0.5)]
        entry, ocorr = montar_entry(v, xml_id)
        div.append(entry)
        # última página em que o verbete termina
        ultima = max([v.pagina] + [p for _, _, p, _ in v.partes])
        pagina_div = ultima

        if v.fora_de_ordem:
            v.problemas.append("fora da ordem alfabética (entrada falsa ou lida errado?)")
        if re.search(r"[^\wÀ-ÿ\s()'—–-]", v.orth) or re.search(r"\d", v.orth):
            v.problemas.append("caracteres estranhos na entrada")
        if not ocorr:
            v.problemas.append("sem nenhuma referência ao poema")
        if v.problemas or entry.get("cert") == "low":
            linhas_csv.append([xml_id, v.orth, v.pagina, facs(v.folha), v.conf, entry.get("cert"),
                               " | ".join(v.problemas)])

    agrupar_homografos(body)
    from correcoes import aplicar_citacoes, aplicar_separacoes  # decisões da revisão humana
    separadas, nao_separadas = aplicar_separacoes(raiz)
    if separadas or nao_separadas:
        print(f"verbetes separados: {separadas}; {len(nao_separadas)} não encontrados")
        for r in nao_separadas:
            print("   não separado:", r["verbete"], "/", r["entrada_fundida"])
    aplicadas, perdidas = aplicar_citacoes(raiz)
    if aplicadas or perdidas:
        print(f"correções de citações: {aplicadas} aplicadas; {len(perdidas)} não encontradas no XML")
        for r in perdidas[:20]:
            print("   não aplicada:", r["verbete"], r["estrofe_citada"], r["decisao"], r["estrofe_correta"])
    etree.indent(raiz, space="  ")
    saida = AQUI.parent / "dicionarioPeixotoPinto.xml"
    corpo = etree.tostring(raiz, encoding="unicode")
    saida.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + corpo + "\n", encoding="utf-8")

    import json
    (AQUI / "posicoes_verbetes.json").write_text(
        json.dumps(posicoes, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    with open(AQUI / "revisao_verbetes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["xml_id", "entrada", "pagina", "facsimile", "conf_ocr", "cert", "problemas"])
        w.writerows(linhas_csv)

    print(f"{len(verbetes)} verbetes; {len(linhas_csv)} para revisar; letras: {''.join(l for _, l in letras)}")


if __name__ == "__main__":
    main()
