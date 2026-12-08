"""Baixa do Internet Archive as imagens das páginas do Dicionário de Peixoto e Pinto.

As imagens vão para imagens/dicionarioPeixotoPinto/ (pasta ignorada pelo git),
com o nome p0061.jpg ... p0616.jpg (número impresso da página). O mapa
folha -> página vem do scandata.xml do Internet Archive.

Uso (na raiz do repositório):
    python -I LusiadasTextos/dicionario/baixar_imagens.py [--de 61] [--ate 616]

Já baixadas são puladas, então o script pode ser interrompido e retomado.
"""
import argparse
import time
import urllib.request
from pathlib import Path

from lxml import etree

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
ITEM = "dicionariodoslus00peix"
URL = "https://archive.org/download/" + ITEM + "/page/n{n}.jpg"


def mapa_paginas():
    """{página impressa: folha} a partir do scandata."""
    arvore = etree.parse(str(AQUI / "fonte" / f"{ITEM}_scandata.xml"))
    mapa = {}
    for p in arvore.iter("page"):
        num = p.findtext("pageNumber")
        if num and num.isdigit():
            mapa[int(num)] = int(p.get("leafNum"))
    return mapa


def url_da_pagina(pagina, mapa):
    # o IA omite a folha 0 (cartela de cor) das imagens de acesso: n = folha - 1
    return URL.format(n=mapa[pagina] - 1)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--de", type=int, default=61)
    cli.add_argument("--ate", type=int, default=616)
    cli.add_argument("--destino", type=Path, default=RAIZ / "imagens" / "dicionarioPeixotoPinto")
    args = cli.parse_args()

    args.destino.mkdir(parents=True, exist_ok=True)
    mapa = mapa_paginas()
    for pagina in range(args.de, args.ate + 1):
        alvo = args.destino / f"p{pagina:04d}.jpg"
        if alvo.exists() or pagina not in mapa:
            continue
        for tentativa in range(3):
            try:
                with urllib.request.urlopen(url_da_pagina(pagina, mapa), timeout=60) as r:
                    alvo.write_bytes(r.read())
                break
            except OSError as erro:
                print("falhou", pagina, erro)
                time.sleep(5 * (tentativa + 1))
        time.sleep(0.5)  # gentileza com o servidor do IA
    print("pronto:", len(list(args.destino.glob("p*.jpg"))), "imagens em", args.destino)
