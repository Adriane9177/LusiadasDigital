"""Tokeniza a edição modernizada em <w>/<pc> e acrescenta @lemma e @pos.

Cada palavra de cada <l> vira <w xml:id="w{canto}.{estrofe}.{verso}.{n}">,
e cada sinal de pontuação vira <pc>. A marcação existente (persName,
placeName, rs) é preservada: as palavras ficam dentro dela. Os espaços entre
as palavras são mantidos como texto, de modo que o texto do verso não muda.

Os lemas e as classes de palavra vêm de LusiadasModernizadoLematizado.xml
(spaCy, pt_core_news, gerado por etiquetador.py sobre uma versão anterior do
texto). O alinhamento é feito por conteúdo, verso a verso e palavra a palavra.
Palavras que não se alinham (texto revisado depois da lematização) ficam sem
@lemma e são listadas em revisao_lemas.csv.

Uso (na raiz do repositório):
    python -I LusiadasTextos/dicionario/lematizar.py

O arquivo é reescrito no lugar. Se ele já estiver tokenizado, o script avisa
e não faz nada (use vincular.py para refazer os vínculos com o dicionário).
"""
import csv
import difflib
import re
import sys
from pathlib import Path

from lxml import etree

AQUI = Path(__file__).resolve().parent
TEXTOS = AQUI.parent
ALVO = TEXTOS / "LusiadasModernizado.xml"
LEMATIZADO = TEXTOS / "LusiadasModernizadoLematizado.xml"

TEI = "http://www.tei-c.org/ns/1.0"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
N = {"t": TEI}
TOKEN = re.compile(r"\w+(?:['’-]\w+)*|[^\w\s]|\s+")
ENTIDADES = {f"{{{TEI}}}{t}" for t in ("persName", "placeName", "rs", "name", "geogName", "orgName")}


def norm(s):
    return re.sub(r"\W", "", s.lower())


def tokenizar(el, novo_w, novo_pc):
    """Substitui o texto de `el` (e, recursivamente, das entidades) por <w>/<pc>."""
    nos = []          # elementos na nova ordem
    inicio = []       # texto antes do primeiro elemento

    def emitir(texto):
        for m in TOKEN.finditer(texto or ""):
            t = m.group()
            if t.isspace():
                if nos:
                    nos[-1].tail = (nos[-1].tail or "") + t
                else:
                    inicio.append(t)
            elif re.match(r"\w", t):
                nos.append(novo_w(t))
            else:
                nos.append(novo_pc(t))

    emitir(el.text)
    for filho in list(el):
        cauda = filho.tail
        filho.tail = None
        if filho.tag in ENTIDADES:
            tokenizar(filho, novo_w, novo_pc)
        nos.append(filho)
        emitir(cauda)
    for filho in list(el):
        el.remove(filho)
    el.text = "".join(inicio) or None
    for no in nos:
        el.append(no)


def versos(raiz):
    for div in raiz.iterfind(".//t:div[@type='canto']", N):
        for lg in div.iterfind("t:lg", N):
            for i, l in enumerate(lg.iterfind("t:l", N), start=1):
                yield div.get("n"), lg.get("n"), i, l


def lemas_antigos():
    """[(texto normalizado do verso, [(forma, lema, pos)])] do arquivo do spaCy."""
    raiz = etree.parse(str(LEMATIZADO)).getroot()
    saida = []
    for _, _, _, l in versos(raiz):
        ws = [(w.text or "", w.get("lemma"), w.get("pos")) for w in l.iter(f"{{{TEI}}}w")]
        saida.append((norm("".join(l.itertext())), ws))
    return saida


def main():
    arvore = etree.parse(str(ALVO))
    raiz = arvore.getroot()
    if raiz.find(".//t:w", N) is not None:
        sys.exit("LusiadasModernizado.xml já está tokenizado; nada a fazer.")

    antigos = lemas_antigos()
    lista = list(versos(raiz))
    novos_norm = [norm("".join(l.itertext())) for *_, l in lista]
    sm = difflib.SequenceMatcher(None, [a for a, _ in antigos], novos_norm, autojunk=False)
    par = {}
    for a0, b0, tam in sm.get_matching_blocks():
        for k in range(tam):
            par[b0 + k] = a0 + k
    # versos revisados (texto mudou um pouco): casa pelo vizinho, se parecido
    for b in range(len(lista)):
        if b in par:
            continue
        ant = par.get(b - 1)
        if ant is not None and ant + 1 < len(antigos):
            if difflib.SequenceMatcher(None, antigos[ant + 1][0], novos_norm[b]).ratio() > 0.6:
                par[b] = ant + 1

    sem_lema = []
    total = com_lema = 0
    for b, (canto, estrofe, verso, l) in enumerate(lista):
        cont = [0]

        def novo_w(t, canto=canto, estrofe=estrofe, verso=verso, cont=cont):
            cont[0] += 1
            w = etree.Element(f"{{{TEI}}}w")
            w.set(XML_ID, f"w{canto}.{estrofe}.{verso}.{cont[0]}")
            w.text = t
            return w

        def novo_pc(t):
            pc = etree.Element(f"{{{TEI}}}pc")
            pc.text = t
            return pc

        tokenizar(l, novo_w, novo_pc)

        ws = list(l.iter(f"{{{TEI}}}w"))
        total += len(ws)
        velhos = antigos[par[b]][1] if b in par else []
        formas_v = [f.lower() for f, _, _ in velhos]
        formas_n = [w.text.lower() for w in ws]
        sm2 = difflib.SequenceMatcher(None, formas_v, formas_n, autojunk=False)
        for op, i1, i2, j1, j2 in sm2.get_opcodes():
            for k in range(j2 - j1):
                w = ws[j1 + k]
                origem = None
                if op == "equal":
                    origem = velhos[i1 + k]
                elif op == "replace":
                    # spaCy separou "Dai-me" em "Dai" "-me": casa pela primeira parte
                    primeira = w.text.lower().split("-")[0]
                    for f, le, po in velhos[i1:i2]:
                        if f.lower() in (primeira, w.text.lower()):
                            origem = (f, le, po)
                            break
                if origem and origem[1]:
                    w.set("lemma", origem[1])
                    if origem[2]:
                        w.set("pos", origem[2])
                    com_lema += 1
                else:
                    sem_lema.append((w.get(XML_ID), w.text, " ".join("".join(l.itertext()).split())))

    # registra o processamento no cabeçalho
    sd = raiz.find(".//t:sourceDesc", N)
    p = etree.SubElement(sd, f"{{{TEI}}}p")
    p.text = ("Tokenizado (w/pc) por dicionario/lematizar.py; @lemma e @pos vêm da "
              "lematização automática com spaCy (LusiadasModernizadoLematizado.xml) e "
              "@lemmaRef aponta para o verbete do Dicionário de Peixoto e Pinto "
              "(dicionarioPeixotoPinto.xml), atribuído por dicionario/vincular.py.")

    corpo = etree.tostring(raiz, encoding="unicode")
    cabeca = ALVO.read_text(encoding="utf-8").split("<TEI", 1)[0]
    ALVO.write_text(cabeca + corpo + "\n", encoding="utf-8")

    with open(AQUI / "revisao_lemas.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["w_id", "forma", "verso"])
        w.writerows(sem_lema)
    print(f"{total} palavras; {com_lema} com lema ({100 * com_lema / total:.1f}%); "
          f"{len(sem_lema)} sem lema (revisao_lemas.csv)")


if __name__ == "__main__":
    main()
