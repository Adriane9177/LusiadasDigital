"""Correções humanas do dicionário e dos vínculos, guardadas fora dos XMLs gerados.

extrair_verbetes.py reescreve dicionarioPeixotoPinto.xml a partir do OCR, e
vincular.py refaz os vínculos automáticos; por isso as decisões da revisão
(planilha ou site de revisão) ficam em CSV versionados e são reaplicadas a
cada execução. Sem nomes de revisores: o repositório é público (a autoria
fica no histórico do site de revisão).

correcoes_citacoes.csv — uma linha por citação "(canto.estrofe)" revisada:
    verbete, estrofe_citada, abonacao, decisao, estrofe_correta, comentario

    No TEI, o texto do <ref> continua como impresso/lido; muda o ponteiro:
    aceitar sugestão / corrigir estrofe -> @cRef corrigido, @subtype="corrigida"
    referência certa                    -> @subtype="conferida"
    variante textual                    -> @subtype="variante"
    palavra omitida                     -> @subtype="sem-palavra"
    remover (erro de OCR)               -> sem @cRef, @subtype="removida"
    dúvida                              -> nada muda

correcoes_verbetes.csv — verbetes que o OCR juntou num só (o seguinte foi lido
    como continuação do anterior):
    verbete, entrada_fundida, comentario

    O verbete é dividido onde a entrada fundida aparece na definição (ex.: em
    "acumular", a acepção "— Acusar, imputar;" e o que vem depois viram o
    verbete "Acusar"). Aplicado antes das citações.

correcoes_homografos.csv — uma linha por palavra do poema revisada:
    w_id, forma, decisao, verbete, comentario

    escolhido     -> w/@lemmaRef = verbete, sem @cert (vínculo revisado)
    nenhum destes -> w sem @lemmaRef, e vincular.py não volta a ligá-la
    dúvida        -> nada muda
"""
import csv
import re
import unicodedata
from pathlib import Path

from lxml import etree

AQUI = Path(__file__).resolve().parent
CITACOES = AQUI / "correcoes_citacoes.csv"
HOMOGRAFOS = AQUI / "correcoes_homografos.csv"
CAMPOS = ["verbete", "estrofe_citada", "abonacao", "decisao", "estrofe_correta", "comentario"]
CAMPOS_HOM = ["w_id", "forma", "decisao", "verbete", "comentario"]
SEPARACOES = AQUI / "correcoes_verbetes.csv"
CAMPOS_SEP = ["verbete", "entrada_fundida", "comentario"]
# decisão do site que não vai para correcoes_citacoes.csv, e sim para
# correcoes_verbetes.csv (a citação fica certa ao separar os verbetes)
VERBETES_FUNDIDOS = "verbetes fundidos"

DECISOES = ["aceitar sugestão", "corrigir estrofe", "referência certa", "variante textual",
            "palavra omitida", "remover (erro de OCR)", "dúvida"]
SUBTIPO = {"aceitar sugestão": "corrigida", "corrigir estrofe": "corrigida",
           "referência certa": "conferida", "variante textual": "variante",
           "palavra omitida": "sem-palavra", "remover (erro de OCR)": "removida"}
DECISOES_HOM = ["escolhido", "nenhum destes", "dúvida"]

# Palavras gramaticais cujos homógrafos não vão para revisão (decisão da
# coordenação): continuam ligadas ao grupo de homógrafos (superEntry).
IGNORAR_HOMOGRAFOS = {"o", "os", "a", "as", "em", "que"}

TEI = "http://www.tei-c.org/ns/1.0"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def chave(verbete, estrofe, abonacao):
    """Identifica uma citação: verbete + estrofe citada + começo da abonação."""
    return (verbete, estrofe, re.sub(r"\W", "", (abonacao or "").lower())[:40])


def _ler(caminho, campos, chave_de):
    if not caminho.exists():
        return {}
    with open(caminho, encoding="utf-8", newline="") as f:
        return {chave_de(r): {k: r.get(k, "") for k in campos} for r in csv.DictReader(f)}


def _gravar(caminho, campos, registros, ordem):
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, lineterminator="\n")
        w.writeheader()
        for r in sorted(registros.values(), key=ordem):
            w.writerow({k: r.get(k, "") for k in campos})


def ler_citacoes(caminho=CITACOES):
    return _ler(caminho, CAMPOS, lambda r: chave(r["verbete"], r["estrofe_citada"], r["abonacao"]))


def gravar_citacoes(registros, caminho=CITACOES):
    _gravar(caminho, CAMPOS, registros, lambda r: (r["verbete"], r["estrofe_citada"], r["abonacao"]))


def _ordem_w(w_id):
    return tuple(int(n) for n in re.findall(r"\d+", w_id))


def ler_homografos(caminho=HOMOGRAFOS):
    return _ler(caminho, CAMPOS_HOM, lambda r: r["w_id"])


def gravar_homografos(registros, caminho=HOMOGRAFOS):
    _gravar(caminho, CAMPOS_HOM, registros, lambda r: _ordem_w(r["w_id"]))


def ler_separacoes(caminho=SEPARACOES):
    return _ler(caminho, CAMPOS_SEP, lambda r: (r["verbete"], _normal(r["entrada_fundida"]).strip()))


def gravar_separacoes(registros, caminho=SEPARACOES):
    _gravar(caminho, CAMPOS_SEP, registros, lambda r: (r["verbete"], r["entrada_fundida"]))


def _normal(texto):
    """Minúsculas sem acentos, com o mesmo comprimento (posições valem no original)."""
    return "".join(unicodedata.normalize("NFD", c)[0].lower() for c in texto)


def ident(texto):
    return re.sub(r"[^a-z0-9]+", "-", _normal(texto)).strip("-") or "x"


def acha_entrada(texto, entrada, maiuscula=False):
    """(início, fim) da entrada fundida no texto, como palavra inteira, ou None.
    Com maiuscula=True, só a que começa com maiúscula, como as entradas impressas."""
    for m in re.finditer(r"(?<!\w)" + re.escape(_normal(entrada).strip()) + r"(?!\w)", _normal(texto)):
        if not maiuscula or texto[m.start()].isupper():
            return m.span()
    return None


def aplicar_separacoes(raiz, caminho=SEPARACOES):
    """Separa os verbetes que o OCR juntou (pode ser repetido).

    Devolve (aplicadas, [registros não aplicados])."""
    registros = ler_separacoes(caminho)
    if not registros:
        return 0, []
    t = lambda n: f"{{{TEI}}}{n}"  # noqa: E731
    entradas = {e.get(XML_ID): e for e in raiz.iter(t("entry"))}
    usados = {el.get(XML_ID) for el in raiz.iter(etree.Element) if el.get(XML_ID)}
    aplicadas, perdidas, pendentes = 0, [], []
    for r in registros.values():
        entry, nome = entradas.get(r["verbete"]), r["entrada_fundida"].strip()
        if entry is None or not nome:
            perdidas.append(r)
            continue
        depois = entry.getparent() if entry.getparent().tag == t("superEntry") else entry
        if any(_normal(e.findtext(f"{t('form')}/{t('orth')}") or "") == _normal(nome)
               for e in list(depois.itersiblings(t("entry")))[:5]):
            aplicadas += 1  # já separado numa execução anterior
            continue
        # de preferência a ocorrência com maiúscula (a minúscula pode ser sinônimo)
        achado = next(((i, j, s, d, pos) for maiuscula in (True, False)
                       for i, s in enumerate(entry.iterfind(t("sense")))
                       for j, d in enumerate(s.iterfind(t("def")))
                       for pos in [acha_entrada(d.text or "", nome, maiuscula)] if pos), None)
        if achado is None:
            perdidas.append(r)
            continue
        pendentes.append((entry, depois, nome, achado))
    # de trás para a frente: com três verbetes fundidos (A, B, C), separa C e
    # depois B, que fica entre A e C
    pendentes.sort(key=lambda p: (p[3][0], p[3][1], p[3][4][0]), reverse=True)
    for entry, depois, nome, (_, _, sense, d, (ini, fim)) in pendentes:
        antes = (d.text or "")[:ini].rstrip(" “\"'—–-")
        resto = (d.text or "")[fim:].lstrip(" ,;:.”\"'—–-")
        novo_id, k = ident(nome), 1
        while novo_id in usados:
            k += 1
            novo_id = f"{ident(nome)}-{k}"
        usados.add(novo_id)
        nova = depois.makeelement(t("entry"))
        nova.set(XML_ID, novo_id)
        if entry.get("cert"):
            nova.set("cert", entry.get("cert"))
        form = etree.SubElement(nova, t("form"), type="lemma")
        etree.SubElement(form, t("orth")).text = nome
        if re.search(r"\w", antes):
            # a acepção começa no meio da definição: o que vem depois dela muda de verbete
            d.text = antes
            nova_sense = etree.SubElement(nova, t("sense"))
            if resto:
                etree.SubElement(nova_sense, t("def")).text = resto
            for el in list(d.itersiblings()):
                nova_sense.append(el)
            mover = list(sense.itersiblings())
        else:
            if resto:
                d.text = resto
            else:
                sense.remove(d)
            mover = [sense, *sense.itersiblings()]
        for el in mover:
            nova.append(el)
        depois.addnext(nova)
        aplicadas += 1
    return aplicadas, perdidas


def valida_estrofe(s):
    m = re.fullmatch(r"\s*(\d{1,2})\s*[.,:]\s*(\d{1,3})\s*", s or "")
    return f"{int(m.group(1))}.{int(m.group(2))}" if m else None


def _impressa(ref):
    """Estrofe como impressa no <ref> ("(8.62)" -> "8.62"), que não muda com a correção."""
    return valida_estrofe((ref.text or "").strip("() ")) or ref.get("cRef")


def aplicar_citacoes(raiz, caminho=CITACOES):
    """Aplica as correções de citação ao TEI do dicionário (pode ser repetido).

    Devolve (aplicadas, [registros não encontrados no XML]).
    """
    registros = ler_citacoes(caminho)
    if not registros:
        return 0, []
    t = lambda n: f"{{{TEI}}}{n}"  # noqa: E731
    indice = {}
    for entry in raiz.iter(t("entry")):
        eid = entry.get(XML_ID)
        for cit in entry.iter(t("cit")):
            q = cit.findtext(t("quote")) or ""
            for ref in cit.iterfind(t("ref")):
                indice.setdefault(chave(eid, _impressa(ref), q), ref)
        for ref in entry.iterfind(f".//{t('xr')}/{t('ref')}"):
            indice.setdefault(chave(eid, _impressa(ref), ""), ref)
    aplicadas, perdidas = 0, []
    for k, r in registros.items():
        subtipo = SUBTIPO.get(r["decisao"])
        if not subtipo:
            continue
        ref = indice.get(k)
        if ref is None:
            perdidas.append(r)
            continue
        if subtipo == "corrigida":
            nova = valida_estrofe(r["estrofe_correta"])
            if not nova:
                perdidas.append(r)
                continue
            ref.set("cRef", nova)
        elif subtipo == "removida":
            ref.attrib.pop("cRef", None)
        else:
            ref.set("cRef", _impressa(ref))
        ref.set("subtype", subtipo)
        aplicadas += 1
    return aplicadas, perdidas


def aplicar_citacoes_no_arquivo(dicionario, caminho=CITACOES):
    """Aplica as correções direto no XML do dicionário, sem refazer a extração
    (que exige o OCR). Usado pelo site de revisão ao enviar as decisões."""
    arvore = etree.parse(str(dicionario))
    separadas = aplicar_separacoes(arvore.getroot())
    resultado = aplicar_citacoes(arvore.getroot(), caminho)
    etree.indent(arvore.getroot(), space="  ")
    cabeca = Path(dicionario).read_text(encoding="utf-8").split("<TEI", 1)[0]
    corpo = etree.tostring(arvore.getroot(), encoding="unicode")
    Path(dicionario).write_text(cabeca + corpo + "\n", encoding="utf-8")
    return separadas, resultado


if __name__ == "__main__":
    # python -I LusiadasTextos/dicionario/correcoes.py
    # aplica correcoes_verbetes.csv e correcoes_citacoes.csv direto em dicionarioPeixotoPinto.xml
    (separadas, nao_separadas), (feitas, perdidas) = aplicar_citacoes_no_arquivo(
        AQUI.parent / "dicionarioPeixotoPinto.xml")
    print(f"verbetes separados: {separadas}; {len(nao_separadas)} não encontrados")
    for r in nao_separadas:
        print("   não separado:", r["verbete"], "/", r["entrada_fundida"])
    print(f"correções de citações: {feitas} aplicadas; {len(perdidas)} não encontradas no XML")
