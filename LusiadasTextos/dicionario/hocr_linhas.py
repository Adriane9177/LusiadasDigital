"""Extrai as linhas do hOCR do Internet Archive (dicionário de Peixoto e Pinto).

Gera um JSON com, para cada folha (leaf) digitalizada, as linhas de OCR na
ordem de leitura do Tesseract, com caixa delimitadora (bbox), tamanho de fonte
e confiança média das palavras.

Uso:
    python -I hocr_linhas.py fonte/dicionariodoslus00peix_hocr.html linhas.json
"""
import json
import re
import sys

from lxml import html

BBOX = re.compile(r"bbox (\d+) (\d+) (\d+) (\d+)")
CONF = re.compile(r"x_wconf (\d+)")
FSIZE = re.compile(r"x_fsize (\d+)")


def bbox(title):
    return [int(n) for n in BBOX.search(title).groups()]


def extrair(caminho):
    arvore = html.parse(caminho)
    folhas = []
    for leaf, pagina in enumerate(arvore.iter("div")):
        if pagina.get("class") != "ocr_page":
            continue
        linhas = []
        for linha in pagina.iter("span"):
            if linha.get("class") not in ("ocr_line", "ocr_header", "ocr_caption", "ocr_textfloat"):
                continue
            palavras = [w for w in linha.iter("span") if w.get("class") == "ocrx_word"]
            if not palavras:
                continue
            confs = [int(CONF.search(w.get("title")).group(1)) for w in palavras]
            fs = FSIZE.search(palavras[0].get("title"))
            linhas.append({
                "bbox": bbox(linha.get("title")),
                "texto": " ".join((w.text_content() or "").strip() for w in palavras),
                "conf": round(sum(confs) / len(confs)),
                "fsize": int(fs.group(1)) if fs else None,
                # bbox e confiança de cada palavra, para conferência posterior
                "palavras": [[(w.text_content() or "").strip(), int(CONF.search(w.get("title")).group(1))]
                             for w in palavras],
            })
        folhas.append({"leaf": len(folhas), "bbox": bbox(pagina.get("title")), "linhas": linhas})
    return folhas


if __name__ == "__main__":
    folhas = extrair(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(folhas, f, ensure_ascii=False)
    print(len(folhas), "folhas")
