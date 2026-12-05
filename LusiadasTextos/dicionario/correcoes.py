"""Correções humanas do dicionário, guardadas fora do XML gerado.

extrair_verbetes.py reescreve dicionarioPeixotoPinto.xml a partir do OCR a
cada execução; por isso as decisões da revisão ficam em CSV (versionados no
git) e são reaplicadas ao final de cada extração.

correcoes_citacoes.csv — uma linha por citação revisada:
    verbete, estrofe_citada, abonacao, decisao, estrofe_correta, comentario, revisor

Como cada decisão aparece no TEI (o texto do ref continua como impresso/lido):
    aceitar sugestão / corrigir estrofe -> ref/@cRef corrigido, @subtype="corrigida"
    referência certa                    -> @subtype="conferida"
    variante textual                    -> @subtype="variante"
    palavra omitida                     -> @subtype="sem-palavra"
    remover (erro de OCR)               -> sem @cRef, @subtype="removida"
    dúvida                              -> nada muda
"""
import csv
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CITACOES = AQUI / "correcoes_citacoes.csv"
CAMPOS = ["verbete", "estrofe_citada", "abonacao", "decisao", "estrofe_correta", "comentario", "revisor"]

DECISOES = ["aceitar sugestão", "corrigir estrofe", "referência certa", "variante textual",
            "palavra omitida", "remover (erro de OCR)", "dúvida"]
SUBTIPO = {"aceitar sugestão": "corrigida", "corrigir estrofe": "corrigida",
           "referência certa": "conferida", "variante textual": "variante",
           "palavra omitida": "sem-palavra", "remover (erro de OCR)": "removida"}

TEI = "http://www.tei-c.org/ns/1.0"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def chave(verbete, estrofe, abonacao):
    """Identifica uma citação: verbete + estrofe citada + começo da abonação."""
    return (verbete, estrofe, re.sub(r"\W", "", (abonacao or "").lower())[:40])


def ler_citacoes():
    if not CITACOES.exists():
        return {}
    with open(CITACOES, encoding="utf-8", newline="") as f:
        return {chave(r["verbete"], r["estrofe_citada"], r["abonacao"]): r for r in csv.DictReader(f)}


def gravar_citacoes(registros):
    with open(CITACOES, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        w.writeheader()
        for r in sorted(registros.values(), key=lambda r: (r["verbete"], r["estrofe_citada"])):
            w.writerow({k: r.get(k, "") for k in CAMPOS})


def valida_estrofe(s):
    m = re.fullmatch(r"\s*(\d{1,2})\s*[.,:]\s*(\d{1,3})\s*", s or "")
    return f"{int(m.group(1))}.{int(m.group(2))}" if m else None


def aplicar_citacoes(raiz):
    """Aplica correcoes_citacoes.csv ao TEI do dicionário. Devolve (aplicadas, não achadas)."""
    registros = ler_citacoes()
    if not registros:
        return 0, []
    t = lambda n: f"{{{TEI}}}{n}"  # noqa: E731
    indice = {}
    for entry in raiz.iter(t("entry")):
        eid = entry.get(XML_ID)
        for cit in entry.iter(t("cit")):
            q = cit.findtext(t("quote")) or ""
            for ref in cit.iterfind(t("ref")):
                indice.setdefault(chave(eid, ref.get("cRef"), q), ref)
        for ref in entry.iterfind(f".//{t('xr')}/{t('ref')}"):
            indice.setdefault(chave(eid, ref.get("cRef"), ""), ref)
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
        ref.set("subtype", subtipo)
        aplicadas += 1
    return aplicadas, perdidas
