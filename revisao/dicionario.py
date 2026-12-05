"""Filas de revisão do Dicionário de Peixoto e Pinto: carga e exportação.

- Homógrafos: palavras do poema cujo @lemmaRef ainda aponta para um grupo de
  homógrafos (superEntry) com vínculo automático (@cert). A pessoa escolhe a
  acepção.
- Citações: referências "(canto.estrofe)" do dicionário em que a palavra não
  foi achada na estrofe citada (LusiadasTextos/dicionario/revisao_citacoes.csv).

As regras (formas ignoradas, decisões, formato dos CSVs) vêm de
LusiadasTextos/dicionario/correcoes.py, o mesmo módulo usado pelos scripts e
pela planilha, para que planilha e site produzam os mesmos registros.
"""
import csv
import importlib.util
import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.db import transaction
from lxml import etree

from homepage.utils.importacao import ESTROFES_ESPERADAS

from .models import Tarefa

TEI = "http://www.tei-c.org/ns/1.0"
N = {"t": TEI}
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
ITEM = "dicionariodoslus00peix"
# formas muito frequentes vão para o fim da fila (decidir primeiro o resto)
FIM_DA_FILA = {"e", "se"}
T = Tarefa.Tipo
S = Tarefa.Situacao


@lru_cache(maxsize=None)
def regras(pasta_dicionario):
    """O módulo correcoes.py da pasta indicada (sem mexer no sys.path)."""
    caminho = Path(pasta_dicionario) / "correcoes.py"
    spec = importlib.util.spec_from_file_location(f"correcoes_{abs(hash(str(caminho)))}", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _texto(el):
    return " ".join("".join(el.itertext()).split())


def _verso_com_destaque(l, w_id):
    """(antes, palavra, depois) do verso, sem perder os espaços."""
    copia = deepcopy(l)
    alvo = next(w for w in copia.iter(f"{{{TEI}}}w") if w.get(XML_ID) == w_id)
    alvo.text = "\ue000" + (alvo.text or "") + "\ue001"
    texto = "".join(copia.itertext())
    antes, resto = texto.split("\ue000", 1)
    palavra, depois = resto.split("\ue001", 1)
    return antes, palavra, depois


def _verbetes(dicionario):
    """Dados de cada verbete para a tela e os grupos de homógrafos."""
    raiz = etree.parse(str(dicionario)).getroot()
    verbetes = {}
    for e in raiz.iter(f"{{{TEI}}}entry"):
        cit = e.find(".//t:cit", N)
        exemplo = ""
        if cit is not None:
            ref = cit.find("t:ref", N)
            exemplo = (cit.findtext("t:quote", namespaces=N) or "") + (
                f" ({ref.get('cRef')})" if ref is not None and ref.get("cRef") else "")
        verbetes[e.get(XML_ID)] = {
            "id": e.get(XML_ID),
            "entrada": e.findtext("t:form/t:orth", namespaces=N) or "",
            "definicao": " ".join(_texto(d) for d in e.iterfind(".//t:def", N))[:400],
            "exemplo": exemplo[:300],
            "estrofes": sorted({r.get("cRef") for r in e.iterfind(".//t:ref[@cRef]", N)}),
        }
    grupos = {s.get(XML_ID): [e.get(XML_ID) for e in s.iterfind("t:entry", N)]
              for s in raiz.iter(f"{{{TEI}}}superEntry")}
    return verbetes, grupos, raiz


def _paginas_das_citacoes(raiz):
    """{(verbete, estrofe impressa): página} na ordem do dicionário."""
    paginas, atual, entrada = {}, None, None
    for el in raiz.iter():
        if not isinstance(el.tag, str):
            continue
        tag = etree.QName(el).localname
        if tag == "pb":
            atual = int(el.get("n"))
        elif tag == "entry":
            entrada = el.get(XML_ID)
        elif tag == "ref" and entrada and el.get("type") == "estrofe":
            impressa = (el.text or "").strip("() ")
            paginas.setdefault((entrada, impressa), atual)
    return paginas


def tarefas_de_homografos(pasta_textos, verbetes, grupos):
    c = regras(Path(pasta_textos) / "dicionario")
    poema = etree.parse(str(Path(pasta_textos) / "LusiadasModernizado.xml")).getroot()
    saida = []
    for div in poema.iterfind(".//t:div[@type='canto']", N):
        canto = int(div.get("n"))
        for lg in div.iterfind("t:lg", N):
            versos = list(lg.iterfind("t:l", N))
            for i, l in enumerate(versos):
                for w in l.iter(f"{{{TEI}}}w"):
                    alvo = (w.get("lemmaRef") or "").split("#")[-1]
                    if not (alvo in grupos and w.get("cert")) or w.text.lower() in c.IGNORAR_HOMOGRAFOS:
                        continue
                    cref = f"{canto}.{lg.get('n')}"
                    opcoes = []
                    for eid in grupos[alvo]:
                        v = dict(verbetes[eid])
                        v["cita_esta_estrofe"] = cref in v.pop("estrofes")
                        opcoes.append(v)
                    antes, palavra, depois = _verso_com_destaque(l, w.get(XML_ID))
                    saida.append({
                        "chave": w.get(XML_ID), "canto": canto, "grupo": w.text.lower(),
                        "dados": {
                            "w_id": w.get(XML_ID), "forma": w.text, "estrofe": cref,
                            "local": f"{canto}.{lg.get('n')}.{i + 1}",
                            "antes": antes, "palavra": palavra, "depois": depois,
                            "estrofe_texto": [_texto(x) for x in versos], "verso_n": i,
                            "lema": w.get("lemma", ""), "pos": w.get("pos", ""),
                            "superentry": alvo, "opcoes": opcoes,
                        },
                    })
    # mesma forma em sequência (decisões parecidas); as muito frequentes no fim
    saida.sort(key=lambda t: (t["grupo"] in FIM_DA_FILA, t["grupo"]))
    return saida


def tarefas_de_citacoes(pasta_textos, verbetes, raiz_dicionario):
    pasta = Path(pasta_textos) / "dicionario"
    c = regras(pasta)
    posicoes = json.loads((pasta / "posicoes_verbetes.json").read_text(encoding="utf-8"))
    paginas = _paginas_das_citacoes(raiz_dicionario)
    poema = etree.parse(str(Path(pasta_textos) / "LusiadasModernizado.xml")).getroot()
    estrofes = {f"{d.get('n')}.{lg.get('n')}": [_texto(l) for l in lg.iterfind("t:l", N)]
                for d in poema.iterfind(".//t:div[@type='canto']", N) for lg in d.iterfind("t:lg", N)}
    with open(pasta / "revisao_citacoes.csv", encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    folha_de = {}
    scandata = pasta / "fonte" / f"{ITEM}_scandata.xml"
    for p in etree.parse(str(scandata)).iter("page"):
        if (p.findtext("pageNumber") or "").isdigit():
            folha_de[int(p.findtext("pageNumber"))] = int(p.get("leafNum"))
    saida, vistas = [], set()
    for r in linhas:
        if r.get("estrofe_sugerida"):
            continue  # sugestões são aceitas em bloco (planilha_citacoes.py aceitar-sugestoes)
        eid = r["verbete"]
        pagina = paginas.get((eid, r["estrofe_citada"]))
        inicio = posicoes.get(eid, [pagina, None, 0.5])
        # a citação está na página em que o verbete começa? então centra nele
        altura = inicio[2] if inicio[0] == pagina else 0.15
        folha = folha_de.get(pagina)
        k = c.chave(eid, r["estrofe_citada"], r["abonacao"])
        if k in vistas:
            continue  # a mesma citação repetida no verbete: uma decisão serve às duas
        vistas.add(k)
        saida.append({
            "chave": "|".join(k)[:200],
            "canto": int(r["estrofe_citada"].split(".")[0]) if "." in r["estrofe_citada"] else 0,
            "grupo": "abonação" if r["abonacao"] else "V. cantos",
            "dados": {
                "verbete": eid, "entrada": r["entrada"], "estrofe_citada": r["estrofe_citada"],
                "abonacao": r["abonacao"], "estrofe_texto": estrofes.get(r["estrofe_citada"], []),
                "definicao": verbetes.get(eid, {}).get("definicao", ""),
                "pagina": pagina, "altura": altura,
                "imagem": f"https://archive.org/download/{ITEM}/page/n{folha - 1}.jpg" if folha else "",
                "ia": f"https://archive.org/details/{ITEM}/page/n{folha - 1}/mode/1up" if folha else "",
            },
        })
    saida.sort(key=lambda t: (t["grupo"] != "abonação", t["dados"]["pagina"] or 0))
    return saida


@transaction.atomic
def carregar(pasta_textos):
    """Põe as filas em dia com os arquivos, preservando as decisões. Devolve contagens."""
    pasta_textos = Path(pasta_textos)
    verbetes, grupos, raiz = _verbetes(pasta_textos / "dicionarioPeixotoPinto.xml")
    novas = {
        T.HOMOGRAFO: tarefas_de_homografos(pasta_textos, verbetes, grupos),
        T.CITACAO: tarefas_de_citacoes(pasta_textos, verbetes, raiz),
    }
    conta = {}
    for tipo, lista in novas.items():
        existentes = {t.chave: t for t in Tarefa.objects.filter(tipo=tipo)}
        criar, mudar = [], []
        vistas = set()
        for ordem, item in enumerate(lista):
            vistas.add(item["chave"])
            t = existentes.get(item["chave"])
            if t is None:
                criar.append(Tarefa(tipo=tipo, chave=item["chave"], canto=item["canto"],
                                    grupo=item["grupo"], ordem=ordem, dados=item["dados"]))
                continue
            if (t.dados, t.ordem, t.ativa, t.grupo) != (item["dados"], ordem, True, item["grupo"]):
                if t.dados != item["dados"]:
                    t.edicao += 1  # invalida telas abertas com dados antigos
                t.dados, t.ordem, t.ativa, t.grupo, t.canto = item["dados"], ordem, True, item["grupo"], item["canto"]
                mudar.append(t)
        # sumiu dos arquivos: decidida e já incorporada, ou resolvida por outro meio
        sumidas = [t for k, t in existentes.items() if k not in vistas and t.ativa]
        for t in sumidas:
            t.ativa = False
            t.edicao += 1
        Tarefa.objects.bulk_create(criar, batch_size=500)
        Tarefa.objects.bulk_update(mudar + sumidas, ["dados", "ordem", "ativa", "grupo", "canto", "edicao"],
                                   batch_size=500)
        conta[tipo] = {"novas": len(criar), "atualizadas": len(mudar), "encerradas": len(sumidas),
                       "pendentes": Tarefa.objects.filter(tipo=tipo, ativa=True, situacao=S.PENDENTE).count()}
    return conta


def exportar(pasta_dicionario):
    """Grava as decisões tomadas no site nos CSVs de correções (mesclando com
    as que já estão lá, vindas da planilha ou de envios anteriores).
    Devolve o número de tarefas exportadas por tipo."""
    pasta = Path(pasta_dicionario)
    c = regras(pasta)
    feitas = Tarefa.objects.filter(situacao=S.FEITA)

    citacoes = c.ler_citacoes(pasta / "correcoes_citacoes.csv")
    fundidos = getattr(c, "VERBETES_FUNDIDOS", None)
    separacoes = c.ler_separacoes(pasta / "correcoes_verbetes.csv") if fundidos else {}
    n_cit = 0
    for t in feitas.filter(tipo=T.CITACAO):
        d = t.dados
        if t.decisao == fundidos:
            # a citação fica certa quando o verbete é separado
            separacoes[(d["verbete"], c._normal(t.valor).strip())] = {
                "verbete": d["verbete"], "entrada_fundida": t.valor, "comentario": t.comentario}
            n_cit += 1
            continue
        if fundidos is None and t.decisao == "verbetes fundidos":
            continue  # a base ainda não sabe separar verbetes: fica para o próximo envio
        k = c.chave(d["verbete"], d["estrofe_citada"], d["abonacao"])
        citacoes[k] = {"verbete": d["verbete"], "estrofe_citada": d["estrofe_citada"],
                       "abonacao": d["abonacao"], "decisao": t.decisao,
                       "estrofe_correta": t.valor, "comentario": t.comentario}
        n_cit += 1
    c.gravar_citacoes(citacoes, pasta / "correcoes_citacoes.csv")
    if fundidos:
        c.gravar_separacoes(separacoes, pasta / "correcoes_verbetes.csv")

    homografos = c.ler_homografos(pasta / "correcoes_homografos.csv")
    n_hom = 0
    for t in feitas.filter(tipo=T.HOMOGRAFO):
        homografos[t.chave] = {"w_id": t.chave, "forma": t.dados["forma"], "decisao": t.decisao,
                               "verbete": t.valor, "comentario": t.comentario}
        n_hom += 1
    c.gravar_homografos(homografos, pasta / "correcoes_homografos.csv")
    return {T.CITACAO: n_cit, T.HOMOGRAFO: n_hom}


def validar_decisao(tarefa, decisao, valor, comentario):
    """Normaliza e confere a decisão enviada pela tela. Devolve (decisao, valor, erro)."""
    c = regras(Path(settings.BASE_DIR) / "LusiadasTextos" / "dicionario")
    if decisao == "dúvida":
        if not comentario:
            return decisao, "", "Escreva no comentário qual é a dúvida."
        return decisao, "", ""
    if tarefa.tipo == T.HOMOGRAFO:
        ids = {o["id"] for o in tarefa.dados.get("opcoes", [])}
        if decisao == "escolhido":
            if valor not in ids:
                return decisao, valor, "Escolha uma das acepções."
            return decisao, valor, ""
        if decisao == "nenhum destes":
            if not comentario:
                return decisao, "", "Diga no comentário por que nenhuma acepção serve (e qual seria, se souber)."
            return decisao, "", ""
        return decisao, valor, "Escolha uma das opções."
    if decisao == c.VERBETES_FUNDIDOS:
        entrada = " ".join(valor.split())
        if not entrada or not any(ch.isalpha() for ch in entrada) or len(entrada) > 60:
            return decisao, valor, "Escreva a entrada do verbete que ficou junto com este (ex.: Acusar)."
        definicao = tarefa.dados.get("definicao", "")
        # a definição guardada na tarefa é cortada em 400 caracteres: só confere se estiver inteira
        if len(definicao) < 400 and not c.acha_entrada(definicao, entrada):
            return decisao, valor, (f"Não achei “{entrada}” na definição do verbete. Escreva a palavra "
                                    "como ela aparece no texto do OCR acima (ex.: Acusar).")
        return decisao, entrada, ""
    if decisao not in c.DECISOES or decisao == "aceitar sugestão":
        return decisao, valor, "Escolha uma das opções."
    if decisao == "corrigir estrofe":
        certa = c.valida_estrofe(valor)
        if not certa:
            return decisao, valor, "Informe a estrofe correta no formato 7.62 (canto.estrofe)."
        canto, estrofe = (int(n) for n in certa.split("."))
        if canto not in ESTROFES_ESPERADAS or not 1 <= estrofe <= ESTROFES_ESPERADAS[canto]:
            return decisao, valor, f"Não existe a estrofe {certa} n'Os Lusíadas."
        return decisao, certa, ""
    return decisao, "", ""

