# Detecta possíveis confusões entre "l" minúsculo e "I" maiúsculo
# nas duas versões dos Lusíadas (ex.: "lndia" em vez de "India").
#
# 1) Compara as versões palavra a palavra e lista os pares que só diferem
#    pela troca l <-> I.
# 2) Procura em cada arquivo palavras com padrões suspeitos, mesmo quando
#    as duas versões concordam:
#    - "l" minúsculo seguido de consoante no início da palavra (lndia, lnfante);
#    - "I" maiúsculo depois de letra minúscula (fIor, aIma);
#    - palavra iniciada por "l" cuja forma com "I" ocorre em algum lugar do
#      texto (lupiter/Iupiter). "la" é palavra legítima, então só é marcada
#      quando abre o verso (todo verso começa com maiúscula: "la" ali é "Ia").

import collections
import csv
import difflib
import re

from comparacao import extrair_versos

ARQUIVO1 = "LusiadasEsquerda.xml"
ARQUIVO2 = "LusiadasDireita.xml"
SAIDA = "confusoes_l_I.csv"

RE_PALAVRA = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
# "l" inicial + consoante (exceto "lh", que existe em português)
RE_L_INICIAL = re.compile(r"^l[bcdfgjklmnpqrstvwxz]")
# "I" maiúsculo precedido de minúscula (fIor, aIma)
RE_I_MEIO = re.compile(r"(?<=[a-zà-ÿ])I")


def troca_l_I(p1, p2):
    """True se p1 e p2 só diferem por trocas l <-> I na mesma posição."""
    if len(p1) != len(p2) or p1 == p2:
        return False
    return all(a == b or {a, b} == {"l", "I"} for a, b in zip(p1, p2))


def suspeita(palavra, vocabulario=None, inicio_verso=False):
    if RE_L_INICIAL.match(palavra) or RE_I_MEIO.search(palavra):
        return True
    if vocabulario and palavra.startswith("l") and "I" + palavra[1:] in vocabulario:
        return palavra != "la" or inicio_verso
    return False


def local(chave):
    return f"Canto {chave[0]}, estrofe {chave[1]}, verso {chave[2]}"


def main():
    versos1 = extrair_versos(ARQUIVO1)
    versos2 = extrair_versos(ARQUIVO2)
    linhas = []

    # 1) Pares divergentes entre as versões
    for chave in sorted(set(versos1) & set(versos2), key=lambda c: tuple(map(str, c))):
        w1 = RE_PALAVRA.findall(versos1[chave])
        w2 = RE_PALAVRA.findall(versos2[chave])
        sm = difflib.SequenceMatcher(a=w1, b=w2, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op != "replace":
                continue
            for a, b in zip(w1[i1:i2], w2[j1:j2]):
                if troca_l_I(a, b):
                    linhas.append(["divergência", local(chave), a, b,
                                   versos1[chave], versos2[chave]])

    # 2) Palavras suspeitas em cada arquivo (inclusive onde concordam)
    vocabulario = collections.Counter(
        p for vs in (versos1, versos2) for t in vs.values() for p in RE_PALAVRA.findall(t))
    for nome, versos, col in ((ARQUIVO1, versos1, 0), (ARQUIVO2, versos2, 1)):
        for chave, texto in versos.items():
            for i, p in enumerate(RE_PALAVRA.findall(texto)):
                if suspeita(p, vocabulario, inicio_verso=(i == 0)):
                    par = [p, ""] if col == 0 else ["", p]
                    linhas.append([f"suspeita em {nome}", local(chave), *par,
                                   versos1.get(chave, ""), versos2.get(chave, "")])

    with open(SAIDA, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Tipo", "Local", "Palavra (v1)", "Palavra (v2)", "Verso v1", "Verso v2"])
        w.writerows(linhas)

    tipos = {}
    for l in linhas:
        tipos[l[0]] = tipos.get(l[0], 0) + 1
    for t, n in tipos.items():
        print(f"{t}: {n}")
    print(f"Resultado salvo em {SAIDA}")


if __name__ == "__main__":
    main()
