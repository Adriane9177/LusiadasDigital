"""Planilha de revisão das citações do Dicionário de Peixoto e Pinto.

    python -I LusiadasTextos/dicionario/planilha_citacoes.py gerar
        Cria (ou atualiza) revisao_citacoes.xlsx a partir de revisao_citacoes.csv
        (produzido por vincular.py). Decisões já preenchidas numa planilha
        anterior são mantidas.

    python -I LusiadasTextos/dicionario/planilha_citacoes.py registrar
        Lê as decisões preenchidas na planilha, grava-as em
        correcoes_citacoes.csv (versionado), refaz o dicionário
        (extrair_verbetes.py), os vínculos (vincular.py) e a planilha, que
        passa a ter só o que falta decidir. O nome do revisor fica só na
        planilha: o CSV vai para o repositório público.

    python -I LusiadasTextos/dicionario/planilha_citacoes.py aceitar-sugestoes
        Aceita em bloco todas as estrofes sugeridas (grupo 1).

Cada linha é uma citação "(canto.estrofe)" do dicionário em que a palavra
do verbete não foi encontrada na estrofe citada da edição modernizada.
"""
import csv
import difflib
import re
import subprocess
import sys
from pathlib import Path

from lxml import etree

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import xlsx_simples  # noqa: E402
from correcoes import (DECISOES, chave, gravar_citacoes, ler_citacoes,  # noqa: E402
                       valida_estrofe)

TEXTOS = AQUI.parent
RAIZ = TEXTOS.parent
PLANILHA = AQUI / "revisao_citacoes.xlsx"
TEI = "http://www.tei-c.org/ns/1.0"
N = {"t": TEI}
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
ITEM = "dicionariodoslus00peix"

CABECALHO = ["nº", "grupo", "verbete", "entrada", "página", "imagem local", "estrofe citada",
             "abonação (no dicionário)", "estrofe citada (edição modernizada)", "estrofe sugerida",
             "verso sugerido", "decisão", "estrofe correta", "comentário", "revisor"]
EDITAVEIS = {11, 12, 13, 14}
GRUPOS = {1: "1 · há sugestão", 2: "2 · abonação sem sugestão", 3: "3 · lista “V. cantos”"}


def norm(s):
    return re.sub(r"\W", "", (s or "").lower())


def paginas_das_citacoes():
    """{(verbete, estrofe): (página, folha)} na ordem do dicionário."""
    paginas = {}
    folha_de = {}
    for p in etree.parse(str(AQUI / "fonte" / f"{ITEM}_scandata.xml")).iter("page"):
        if (p.findtext("pageNumber") or "").isdigit():
            folha_de[int(p.findtext("pageNumber"))] = int(p.get("leafNum"))
    atual, entrada = None, None
    for el in etree.parse(str(TEXTOS / "dicionarioPeixotoPinto.xml")).iter():
        tag = etree.QName(el).localname if isinstance(el.tag, str) else ""
        if tag == "pb":
            atual = int(el.get("n"))
        elif tag == "entry":
            entrada = el.get(XML_ID)
        elif tag == "ref" and el.get("cRef") and entrada:
            paginas.setdefault((entrada, el.get("cRef")), (atual, folha_de.get(atual)))
    return paginas


def estrofes_do_poema():
    raiz = etree.parse(str(TEXTOS / "LusiadasModernizado.xml")).getroot()
    out = {}
    for div in raiz.iterfind(".//t:div[@type='canto']", N):
        for lg in div.iterfind("t:lg", N):
            out[f"{div.get('n')}.{lg.get('n')}"] = [" ".join("".join(l.itertext()).split())
                                                    for l in lg.iterfind("t:l", N)]
    return out


def verso_parecido(quote, versos):
    if not quote or not versos:
        return ""
    q = norm(quote)[:60]
    return max(versos, key=lambda v: difflib.SequenceMatcher(None, q, norm(v)).ratio())


def decisoes_da_planilha():
    """{chave: linha} com o que já foi preenchido na planilha atual."""
    if not PLANILHA.exists():
        return {}
    feitas = {}
    for r in xlsx_simples.ler(PLANILHA):
        if r.get("decisão") or r.get("estrofe correta") or r.get("comentário"):
            feitas[chave(r["verbete"], r["estrofe citada"], r["abonação (no dicionário)"])] = r
    return feitas


def gerar():
    with open(AQUI / "revisao_citacoes.csv", encoding="utf-8", newline="") as f:
        problemas = list(csv.DictReader(f))
    paginas = paginas_das_citacoes()
    poema = estrofes_do_poema()
    anteriores = decisoes_da_planilha()
    registradas = ler_citacoes()

    def grupo(r):
        return 1 if r["estrofe_sugerida"] else 2 if r["abonacao"] else 3

    problemas.sort(key=lambda r: (grupo(r), paginas.get((r["verbete"], r["estrofe_citada"]), (9999,))[0] or 9999))
    linhas, links = [], {}
    for i, r in enumerate(problemas):
        pag, folha = paginas.get((r["verbete"], r["estrofe_citada"]), (None, None))
        k = chave(r["verbete"], r["estrofe_citada"], r["abonacao"])
        antes = anteriores.get(k, {})
        reg = registradas.get(k, {})
        linha = [
            i + 1, GRUPOS[grupo(r)], r["verbete"], r["entrada"], pag,
            f"p{pag:04d}.jpg" if pag else "", r["estrofe_citada"], r["abonacao"],
            " / ".join(poema.get(r["estrofe_citada"], [])),
            r["estrofe_sugerida"], verso_parecido(r["abonacao"], poema.get(r["estrofe_sugerida"], [])),
            antes.get("decisão") or reg.get("decisao", ""),
            antes.get("estrofe correta") or reg.get("estrofe_correta", ""),
            antes.get("comentário") or reg.get("comentario", ""),
            antes.get("revisor") or reg.get("revisor", ""),
        ]
        linhas.append(linha)
        if folha:
            links[(i, 4)] = f"https://archive.org/details/{ITEM}/page/n{folha - 1}/mode/1up"
            # relativo à planilha: LusiadasTextos/dicionario -> imagens/
            links[(i, 5)] = f"../../imagens/dicionarioPeixotoPinto/p{pag:04d}.jpg"
    xlsx_simples.escrever(
        PLANILHA, CABECALHO, linhas,
        larguras={0: 6, 1: 14, 2: 14, 3: 14, 4: 8, 5: 12, 6: 9, 7: 40, 8: 60, 9: 9, 10: 40,
                  11: 20, 12: 10, 13: 30, 14: 12},
        links=links, listas={11: DECISOES}, editaveis=EDITAVEIS, nome_aba="Citações")
    contagem = {g: sum(1 for r in problemas if grupo(r) == g) for g in GRUPOS}
    print(f"{PLANILHA.name}: {len(linhas)} citações "
          f"(grupo 1: {contagem[1]}, grupo 2: {contagem[2]}, grupo 3: {contagem[3]}); "
          f"{sum(1 for l in linhas if l[11])} já com decisão")


def registrar():
    if not PLANILHA.exists():
        sys.exit("Não há planilha para registrar: rode antes o comando gerar.")
    registros = ler_citacoes()
    novas, erros = 0, []
    for r in xlsx_simples.ler(PLANILHA):
        decisao = (r.get("decisão") or "").strip()
        if not decisao:
            continue
        if decisao not in DECISOES:
            erros.append(f"linha {r['nº']}: decisão desconhecida “{decisao}”")
            continue
        correta = r.get("estrofe correta", "")
        if decisao == "aceitar sugestão":
            correta = correta or r.get("estrofe sugerida", "")
        if decisao in ("aceitar sugestão", "corrigir estrofe"):
            if not valida_estrofe(correta):
                erros.append(f"linha {r['nº']}: “{decisao}” pede a estrofe correta no formato 7.62")
                continue
            correta = valida_estrofe(correta)
        k = chave(r["verbete"], r["estrofe citada"], r["abonação (no dicionário)"])
        registros[k] = {
            "verbete": r["verbete"], "estrofe_citada": r["estrofe citada"],
            "abonacao": r["abonação (no dicionário)"], "decisao": decisao, "estrofe_correta": correta,
            "comentario": r.get("comentário", ""),
        }
        novas += 1
    for e in erros:
        print("ATENÇÃO:", e)
    gravar_citacoes(registros)
    print(f"{novas} decisões lidas; {len(registros)} no total em correcoes_citacoes.csv")
    refazer()


def refazer():
    for script in ("extrair_verbetes.py", "vincular.py"):
        subprocess.run([sys.executable, "-I", str(AQUI / script)], check=True, cwd=RAIZ)
    gerar()


def aceitar_sugestoes():
    """Aceita em bloco todas as estrofes sugeridas (grupo 1), conferidas por amostragem."""
    with open(AQUI / "revisao_citacoes.csv", encoding="utf-8", newline="") as f:
        sugeridas = [r for r in csv.DictReader(f) if r["estrofe_sugerida"]]
    registros = ler_citacoes()
    for r in sugeridas:
        k = chave(r["verbete"], r["estrofe_citada"], r["abonacao"])
        registros.setdefault(k, {
            "verbete": r["verbete"], "estrofe_citada": r["estrofe_citada"], "abonacao": r["abonacao"],
            "decisao": "aceitar sugestão", "estrofe_correta": r["estrofe_sugerida"],
            "comentario": "sugestão automática aceita em bloco (conferida por amostragem)",
        })
    gravar_citacoes(registros)
    print(f"{len(sugeridas)} sugestões aceitas; {len(registros)} decisões em correcoes_citacoes.csv")
    refazer()


def principal():
    sys.stdout.reconfigure(encoding="utf-8")
    comando = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        executar(comando)
    except PermissionError:
        sys.exit(f"Não foi possível abrir {PLANILHA.name}: feche-a no Excel e rode o comando de novo.")


def executar(comando):
    if comando == "gerar":
        gerar()
    elif comando == "registrar":
        registrar()
    elif comando == "aceitar-sugestoes":
        aceitar_sugestoes()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    principal()
