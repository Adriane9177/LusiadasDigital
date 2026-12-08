# Aplica aos XMLs as correções listadas em confusoes_v_u.csv
# (gerada por detectar_v_u.py e conferida à mão): "v" no meio da palavra
# trocado por "u", ou separado por espaço quando é início de palavra.
#
# A troca é feita só dentro dos versos indicados, com a mesma rotina que o site
# de revisão usa (revisao.versos.substituir), que confere que nada mais no
# arquivo foi alterado. Uso, a partir da raiz do projeto:
#     python LusiadasTextos/corrigir_v_u.py

import csv
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "lusiadas.settings")
import django  # noqa: E402

django.setup()
from revisao.versos import ler_trechos_de, substituir, texto_plano  # noqa: E402

PASTA = RAIZ / "LusiadasTextos"
ARQUIVOS = {"Esquerda": "LusiadasEsquerda.xml", "Direita": "LusiadasDireita.xml"}
PLANILHA = PASTA / "confusoes_v_u.csv"
RE_LOCAL = re.compile(r"Canto (\d+), estrofe (\d+), verso (\d+)")
LETRA = r"[^\W\d_]"
# conferidos na imagem: a grafia está certa assim
MANTER = {"porventura"}


def main():
    pedidos = {}   # (versão, chave) -> {palavra: correção}
    with open(PLANILHA, encoding="utf-8-sig", newline="") as f:
        for linha in csv.DictReader(f, delimiter=";"):
            palavra, correcao = linha["Palavra"], linha["Correção sugerida"]
            if palavra in MANTER or not correcao:
                continue
            c, e, v = map(int, RE_LOCAL.fullmatch(linha["Local"]).groups())
            pedidos.setdefault((linha["Versão"], ("verso", c, e, v, 0, 0)), {})[palavra] = correcao

    total = 0
    for versao, nome in ARQUIVOS.items():
        caminho = PASTA / nome
        bruto = caminho.read_bytes()
        trechos = ler_trechos_de(bruto, nome)
        trocas = {}
        for (lado, chave), palavras in sorted(pedidos.items()):
            if lado != versao:
                continue
            xml = trechos[chave].xml
            for palavra, correcao in palavras.items():
                padrao = re.compile(rf"(?<!{LETRA}){re.escape(palavra)}(?!{LETRA})")
                xml, n = padrao.subn(correcao, xml)
                if n == 0:
                    raise SystemExit(f"{nome}, {chave[1:4]}: '{palavra}' não encontrada em {xml!r}")
                total += n
            trocas[chave] = xml
            print(f"{nome} {chave[1]}.{chave[2]}.{chave[3]}: {texto_plano(trechos[chave].xml)}"
                  f"  ->  {texto_plano(xml)}")
        if trocas:
            caminho.write_bytes(substituir(bruto, nome, trocas))
    print(f"{total} palavra(s) corrigida(s).")


if __name__ == "__main__":
    main()
