"""Liga cada <w> da edição modernizada ao verbete do Dicionário de Peixoto e
Pinto, em w/@lemmaRef ("dicionarioPeixotoPinto.xml#abalar").

Três passos, do mais ao menos seguro:

1. Citações (cert="high" ou "medium"). Cada verbete cita as estrofes em que a
   palavra ocorre (abonações e listas "V. cantos"). Para cada citação,
   procura-se na estrofe a palavra que corresponde à entrada (forma ou lema
   do spaCy, com tolerância a flexão e à ortografia de 1924); havendo
   abonação, prefere-se o verso que ela transcreve.
2. Propagação (cert="medium" ou "low"). Uma palavra não citada recebe o
   verbete que a mesma forma recebeu nas citações, se ele for (quase)
   unânime.
3. Lema (cert="low"). Sobrando palavra sem vínculo, compara-se o @lemma
   (spaCy) com as entradas; só se liga quando há uma única entrada possível.

Revisão humana: um vínculo conferido deve perder o @cert (ou receber
@resp). O script só refaz vínculos que ainda têm @cert, de modo que pode ser
rodado de novo depois de corrigir o dicionário, sem desfazer a revisão.

Uso (na raiz do repositório):
    python -I LusiadasTextos/dicionario/vincular.py

Relatórios: revisao_citacoes.csv (citações do dicionário que não se acharam
no poema) e revisao_vinculos.csv (formas sem vínculo ou ambíguas).
"""
import csv
import difflib
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from lxml import etree

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
TEXTOS = AQUI.parent
POEMA = TEXTOS / "LusiadasModernizado.xml"
DICIONARIO = TEXTOS / "dicionarioPeixotoPinto.xml"
PREFIXO = "dicionarioPeixotoPinto.xml#"

TEI = "http://www.tei-c.org/ns/1.0"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
N = {"t": TEI}
FINAIS = ("mente", "ões", "oes", "ão", "ao", "ar", "er", "ir", "or", "os", "as", "es", "o", "a", "e", "s")


def norm(s):
    """Minúsculas, sem acento, com as grafias antigas mais comuns igualadas."""
    s = "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z]", "", s)
    s = s.replace("ph", "f").replace("th", "t").replace("y", "i")
    s = re.sub(r"([a-z])\1", r"\1", s)   # consoantes dobradas
    s = re.sub(r"^h", "", s)
    s = s.replace("z", "s").replace("aix", "ax").replace("eix", "ex")
    return s


def base_da_entrada(orth):
    """'Ar (2)' -> 'Ar'; 'Vingar-se' -> 'Vingar'; locuções ('Onde (por —') -> ''."""
    if re.search(r"\((?!\s*\d+\s*\))", orth) or ". V." in orth:
        return ""  # locução ou remissão: fica para a revisão
    o = re.sub(r"\(\s*\d+\s*\)", "", orth).strip(" .-—")
    o = re.sub(r"-(se|me|te|lhe|nos|vos)$", "", o)
    return o


def raiz(n):
    if len(n) <= 4:
        return n
    for f in FINAIS:
        if n.endswith(f) and len(n) - len(f) >= 3:
            return n[: -len(f)]
    return n


def pontuar(w, entrada_n, entrada_raiz):
    """Grau de correspondência entre uma palavra do poema e uma entrada."""
    forma = norm(w.text.split("-")[0]) if "-" in w.text and not w.text.startswith("-") else norm(w.text)
    lema = norm((w.get("lemma") or "").split(" ")[0])
    if entrada_n in (forma, lema):
        return 1.0
    if len(entrada_n) <= 3:
        return 0.0  # "a", "ar", "de": só a forma exata
    if len(entrada_raiz) >= 3 and forma.startswith(entrada_raiz):
        return 0.9
    if len(entrada_raiz) >= 3 and lema.startswith(entrada_raiz):
        return 0.85
    r = difflib.SequenceMatcher(None, forma, entrada_n).ratio()
    return round(r * 0.9, 3) if r >= 0.8 else 0.0


def achar_verso(quote, en, er, indice, estrofes):
    """Estrofe cujo verso mais se parece com a abonação (referência errada no OCR)."""
    qn = norm(quote)[:60]
    melhor, onde = 0.0, None
    for cref in indice.get((er or en)[:4], ()):
        for l, ws in estrofes[cref]:
            r = difflib.SequenceMatcher(None, qn, norm("".join(l.itertext()))).ratio()
            if r > melhor:
                melhor, onde = r, cref
    return onde if melhor >= 0.75 else None


def ler_dicionario():
    raiz_d = etree.parse(str(DICIONARIO)).getroot()
    entradas = {}
    for e in raiz_d.iterfind(".//t:entry", N):
        orth = e.findtext("t:form/t:orth", namespaces=N) or ""
        citacoes = []
        for cit in e.iterfind(".//t:cit", N):
            q = cit.findtext("t:quote", namespaces=N)
            for r in cit.iterfind("t:ref", N):
                citacoes.append((r.get("cRef"), q, r.get("subtype")))
        for r in e.iterfind(".//t:xr/t:ref", N):
            citacoes.append((r.get("cRef"), None, r.get("subtype")))
        entradas[e.get(XML_ID)] = (orth, citacoes)
    grupo = {e.get(XML_ID): s.get(XML_ID)
             for s in raiz_d.iterfind(".//t:superEntry", N) for e in s.iterfind("t:entry", N)}
    return entradas, grupo


def alvo(ids, grupo):
    """Um só ponteiro (lemmaRef é um URI): o verbete, se for um; o superEntry
    dos homógrafos, se a escolha entre eles ainda não foi feita; senão, o
    primeiro (cert="low" e listado para revisão)."""
    if len(ids) == 1:
        return ids[0]
    sups = {grupo.get(i) for i in ids}
    if len(sups) == 1 and None not in sups:
        return sups.pop()
    return sorted(ids)[0]


def main():
    arvore = etree.parse(str(POEMA))
    poema = arvore.getroot()
    estrofes = {}
    for div in poema.iterfind(".//t:div[@type='canto']", N):
        for lg in div.iterfind("t:lg", N):
            estrofes[f"{div.get('n')}.{lg.get('n')}"] = [
                (l, list(l.iter(f"{{{TEI}}}w"))) for l in lg.iterfind("t:l", N)]

    todas = [w for v in estrofes.values() for _, ws in v for w in ws]
    revisadas = {w for w in todas if w.get("lemmaRef") and not w.get("cert")}
    for w in todas:
        if w not in revisadas:
            w.attrib.pop("lemmaRef", None)
            w.attrib.pop("cert", None)

    entradas, grupo = ler_dicionario()

    # decisões da revisão de homógrafos (planilha ou site): valem sobre tudo
    from correcoes import ler_homografos
    por_id = {w.get(XML_ID): w for w in todas}
    decisoes_perdidas = []
    for w_id, r in ler_homografos().items():
        w = por_id.get(w_id)
        if w is None or (r["forma"] and r["forma"] != w.text):
            decisoes_perdidas.append(w_id)  # o texto mudou desde a decisão
            continue
        if r["decisao"] == "escolhido" and r["verbete"] in entradas:
            w.set("lemmaRef", PREFIXO + r["verbete"])
            w.attrib.pop("cert", None)
            revisadas.add(w)
        elif r["decisao"] == "nenhum destes":
            w.attrib.pop("lemmaRef", None)
            w.attrib.pop("cert", None)
            revisadas.add(w)
        elif r["decisao"] == "escolhido":
            decisoes_perdidas.append(w_id)  # verbete não existe mais no dicionário
    if decisoes_perdidas:
        print(f"ATENÇÃO: {len(decisoes_perdidas)} decisões de homógrafos não aplicadas:",
              " ".join(decisoes_perdidas[:20]))

    indice = defaultdict(set)  # raiz de 4 letras -> estrofes
    for cref, versos in estrofes.items():
        for _, ws in versos:
            for w in ws:
                indice[norm(w.text)[:4]].add(cref)

    # ---- 1. citações ------------------------------------------------------
    votos = defaultdict(dict)  # w -> {entry_id: pontuação}
    nao_achadas = []
    for eid, (orth, citacoes) in entradas.items():
        base = base_da_entrada(orth)
        if not base or " " in base:
            continue  # locuções ("A custa de"): ficam para a revisão
        en, er = norm(base), raiz(norm(base))
        if not en:
            continue
        for cref, quote, subtipo in citacoes:
            versos = estrofes.get(cref)
            if not versos:
                continue
            # verso transcrito na abonação, quando houver
            preferidos = None
            if quote:
                qn = norm(quote)
                semelhanca = [(difflib.SequenceMatcher(None, qn[:60], norm("".join(l.itertext()))).ratio(), i)
                              for i, (l, _) in enumerate(versos)]
                melhor = max(semelhanca)
                if melhor[0] > 0.55:
                    preferidos = {i for r, i in semelhanca if r >= melhor[0] - 0.1}
            candidatos = []
            for i, (l, ws) in enumerate(versos):
                for w in ws:
                    p = pontuar(w, en, er)
                    if p > 0:
                        bonus = 0.05 if preferidos and i in preferidos else 0
                        candidatos.append((p + bonus, w))
            sugerida = ""
            if not candidatos and quote:
                cref2 = achar_verso(quote, en, er, indice, estrofes)
                if cref2:
                    sugerida = cref2
                    for l, ws in estrofes[cref2]:
                        if difflib.SequenceMatcher(None, norm(quote)[:60], norm("".join(l.itertext()))).ratio() > 0.6:
                            candidatos += [(pontuar(w, en, er) + 0.05, w) for w in ws if pontuar(w, en, er) > 0]
            if sugerida == cref:
                sugerida = ""
            if subtipo in ("conferida", "variante", "sem-palavra", "corrigida"):
                # já decidida na revisão: não volta para a lista (uma estrofe
                # corrigida em que a palavra ainda falta é problema do verbete,
                # p. ex. dois verbetes fundidos pelo OCR: revisao_verbetes.csv)
                pass
            elif not candidatos or sugerida:
                nao_achadas.append([eid, orth, cref, quote or "", sugerida])
            if not candidatos:
                continue
            topo = max(p for p, _ in candidatos)
            for p, w in candidatos:
                if p == topo:
                    votos[w][eid] = max(votos[w].get(eid, 0), p)

    ligadas = {}
    ambiguas = []
    for w, vs in votos.items():
        if w in revisadas:
            continue
        topo = max(vs.values())
        ganhadoras = sorted(e for e, p in vs.items() if p == topo)
        ligadas[w] = ganhadoras
        cert = "high" if topo >= 0.9 and len(ganhadoras) == 1 else "medium" if len(ganhadoras) == 1 else "low"
        w.set("lemmaRef", PREFIXO + alvo(ganhadoras, grupo))
        w.set("cert", cert)
        if len(ganhadoras) > 1:
            ambiguas.append(w)

    # ---- 2. propagação pela forma ------------------------------------------
    por_forma = defaultdict(Counter)
    for w, es in ligadas.items():
        if len(es) == 1:
            por_forma[w.text.lower()][es[0]] += 1
    propagadas = 0
    for w in todas:
        if w in revisadas or w in ligadas:
            continue
        c = por_forma.get(w.text.lower())
        if not c:
            continue
        eid, n = c.most_common(1)[0]
        parcela = n / sum(c.values())
        if parcela >= 0.8:
            w.set("lemmaRef", PREFIXO + eid)
            w.set("cert", "medium" if parcela == 1 and n >= 2 else "low")
            ligadas[w] = [eid]
            propagadas += 1

    # ---- 3. lema do spaCy ----------------------------------------------------
    por_entrada = defaultdict(list)
    for eid, (orth, _) in entradas.items():
        base = base_da_entrada(orth)
        if base and " " not in base:
            por_entrada[norm(base)].append(eid)
    por_lema = 0
    for w in todas:
        if w in revisadas or w in ligadas:
            continue
        lema = norm((w.get("lemma") or "").split(" ")[0])
        forma = norm(w.text)
        es = (por_entrada.get(lema, []) or por_entrada.get(forma, [])
              or por_entrada.get(re.sub(r"(e?s)$", "", forma), []))  # plural: "Reis" -> "Rei"
        if es:
            # homógrafos ("Que", "Mar (1)", "Mar (2)"): todos, para a revisão escolher
            w.set("lemmaRef", PREFIXO + alvo(es, grupo))
            w.set("cert", "low")
            ligadas[w] = es
            por_lema += 1

    corpo = etree.tostring(poema, encoding="unicode")
    cabeca = POEMA.read_text(encoding="utf-8").split("<TEI", 1)[0]
    POEMA.write_text(cabeca + corpo + "\n", encoding="utf-8")

    # ---- relatórios ------------------------------------------------------------
    with open(AQUI / "revisao_citacoes.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["verbete", "entrada", "estrofe_citada", "abonacao", "estrofe_sugerida"])
        wr.writerows(nao_achadas)
    sem = Counter(w.text.lower() for w in todas if w not in ligadas and w not in revisadas)
    amb = Counter(w.text.lower() for w in ambiguas)
    with open(AQUI / "revisao_vinculos.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["situacao", "forma", "ocorrencias"])
        wr.writerows(["sem verbete", k, n] for k, n in sem.most_common())
        wr.writerows(["ambigua", k, n] for k, n in amb.most_common())

    certs = Counter(w.get("cert") for w in todas if w.get("lemmaRef"))
    total = len(todas)
    lig = sum(1 for w in todas if w.get("lemmaRef"))
    print(f"{total} palavras; {lig} ligadas ({100 * lig / total:.1f}%): "
          f"{len(ligadas) - propagadas - por_lema} por citação, {propagadas} por propagação, "
          f"{por_lema} pelo lema; {len(revisadas)} revisadas preservadas")
    print("cert:", dict(certs), "| ambíguas:", len(ambiguas),
          "| citações não achadas:", len(nao_achadas), "| formas sem verbete:", len(sem))


if __name__ == "__main__":
    main()
