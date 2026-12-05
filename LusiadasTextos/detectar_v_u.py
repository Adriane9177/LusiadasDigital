# Detecta "v" minúsculo no meio de palavra nas duas versões dos Lusíadas.
#
# Na grafia da edição de 1572, "v" só ocorre no início da palavra ("vsado",
# "vida"); no meio usa-se "u" ("leuaua", "nauegados"). Um "v" no meio da
# palavra é, portanto, erro de transcrição, de um de dois tipos:
#   - "v -> u": a letra deveria ser "u" (levaua -> leuaua);
#   - "espaço": faltou um espaço e o "v" é, na verdade, início de palavra
#     (avista -> a vista). Estes pedem conferência na imagem.
# A outra versão do mesmo verso serve de referência para classificar; o que
# ela não esclarece fica como "conferir".

import csv
import difflib
import re
import unicodedata

from comparacao import extrair_versos

ARQUIVOS = {"Esquerda": "LusiadasEsquerda.xml", "Direita": "LusiadasDireita.xml"}
SAIDA = "confusoes_v_u.csv"
RE_PALAVRA = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")


def correspondente(palavra, verso, outro):
    """Trecho da outra versão alinhado com `palavra` (pode ter mais de uma palavra)."""
    p1, p2 = RE_PALAVRA.findall(verso), RE_PALAVRA.findall(outro)
    sm = difflib.SequenceMatcher(a=[p.lower() for p in p1], b=[p.lower() for p in p2], autojunk=False)
    i = p1.index(palavra)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if i1 <= i < i2:
            return p2[j1 + i - i1] if op == "equal" else " ".join(p2[j1:j2])
    return ""


def base(texto):
    """Minúsculas, sem acentos nem til."""
    decomposto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def classificar(palavra, outro_verso):
    """(tipo, correção sugerida), olhando o verso da outra versão."""
    outras = [base(p) for p in RE_PALAVRA.findall(outro_verso)]
    # a outra versão separa a palavra logo antes de um dos "v"?
    for i, c in enumerate(palavra):
        if i and c == "v":
            partes = [base(palavra[:i]), base(palavra[i:])]
            if any(outras[j:j + 2] == partes for j in range(len(outras))):
                return "espaço", palavra[:i] + " " + palavra[i:]
    sugestao = palavra[0] + palavra[1:].replace("v", "u")
    alvo = base(sugestao)
    if any(difflib.SequenceMatcher(a=alvo, b=o).ratio() >= 0.75 for o in outras):
        return "v -> u", sugestao
    return "conferir", ""


def main():
    versos = {lado: extrair_versos(arq) for lado, arq in ARQUIVOS.items()}
    linhas = []
    for lado, outro_lado in (("Esquerda", "Direita"), ("Direita", "Esquerda")):
        for chave, texto in sorted(versos[lado].items(), key=lambda c: tuple((isinstance(x, str), x) for x in c[0])):
            for p in RE_PALAVRA.findall(texto):
                if "v" not in p[1:]:
                    continue
                outro = versos[outro_lado].get(chave, "")
                outra = correspondente(p, texto, outro)
                tipo, sugestao = classificar(p, outro)
                linhas.append([tipo, lado, f"Canto {chave[0]}, estrofe {chave[1]}, verso {chave[2]}",
                               p, sugestao, outra, texto, outro])

    ordem = {"v -> u": 0, "espaço": 1, "conferir": 2}
    linhas.sort(key=lambda l: (ordem[l[0]], l[1] != "Esquerda"))
    with open(SAIDA, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Tipo", "Versão", "Local", "Palavra", "Correção sugerida", "Na outra versão",
                    "Verso", "Verso na outra versão"])
        w.writerows(linhas)
    for tipo in ordem:
        print(f"{tipo}: {sum(l[0] == tipo for l in linhas)}")
    print(f"Resultado salvo em {SAIDA}")


if __name__ == "__main__":
    main()
