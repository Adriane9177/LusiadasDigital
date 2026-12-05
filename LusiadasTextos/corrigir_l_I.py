# Aplica aos XMLs as correções l <-> I listadas em confusoes_l_I.csv
# (gerada por detectar_l_I.py e conferida à mão).
#
# A troca é feita só dentro dos versos indicados, com a mesma rotina que o site
# de revisão usa (revisao.versos.substituir), que confere que nada mais no
# arquivo foi alterado. Uso, a partir da raiz do projeto:
#     python LusiadasTextos/corrigir_l_I.py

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
ARQUIVOS = {"v1": "LusiadasEsquerda.xml", "v2": "LusiadasDireita.xml"}
PLANILHA = PASTA / "confusoes_l_I.csv"
RE_LOCAL = re.compile(r"Canto (\d+), estrofe (\d+), verso (\d+)")
LETRA = r"[^\W\d_]"


def correta(palavra):
    if palavra == "lbe":                       # erro de OCR b/h: "lhe"
        return "lhe"
    if palavra.startswith("l"):
        return "I" + palavra[1:]
    return re.sub(r"(?<=[a-zà-ÿ])I", "i", palavra)   # OuuIndo -> Ouuindo


def errada(p1, p2):
    """Qual das duas palavras da linha está errada, e em qual arquivo."""
    if p1 and p2:   # divergência: a errada é a que começa com "l"
        return ("v1", p1) if p1.startswith("l") else ("v2", p2)
    return ("v1", p1) if p1 else ("v2", p2)


def main():
    pedidos = {}   # (arquivo, chave) -> {palavra errada}
    with open(PLANILHA, encoding="utf-8-sig", newline="") as f:
        for linha in csv.DictReader(f, delimiter=";"):
            c, e, v = map(int, RE_LOCAL.fullmatch(linha["Local"]).groups())
            lado, palavra = errada(linha["Palavra (v1)"], linha["Palavra (v2)"])
            pedidos.setdefault((lado, ("verso", c, e, v, 0, 0)), set()).add(palavra)

    total = 0
    for lado, nome in ARQUIVOS.items():
        caminho = PASTA / nome
        bruto = caminho.read_bytes()
        trechos = ler_trechos_de(bruto, nome)
        trocas = {}
        for (l, chave), palavras in sorted(pedidos.items()):
            if l != lado:
                continue
            xml = trechos[chave].xml
            for p in sorted(palavras):
                # "la" só é erro quando abre o verso; as demais, onde estiverem
                inicio = r"^(\s*)" if p == "la" else rf"(?<!{LETRA})()"
                padrao = re.compile(inicio + re.escape(p) + rf"(?!{LETRA})")
                xml, n = padrao.subn(lambda m: m.group(1) + correta(p), xml)
                if n == 0:
                    raise SystemExit(f"{nome}, {chave[1:4]}: '{p}' não encontrada em {xml!r}")
                total += n
            trocas[chave] = xml
            print(f"{nome} {chave[1]}.{chave[2]}.{chave[3]}: {texto_plano(trechos[chave].xml)}"
                  f"  ->  {texto_plano(xml)}")
        if trocas:
            caminho.write_bytes(substituir(bruto, nome, trocas))
    print(f"{total} palavra(s) corrigida(s).")


if __name__ == "__main__":
    main()
