# LusiadasDigital
Esta pasta reúne os arquivos do projeto Lusíadas Digital.

Versão 0.1.0 - Primeiro teste para exibição.

Versão 0.1.1 - Inclusão das imagens das páginas.

## Autoridades da edição modernizada

`autoridades.xml` reúne as fichas de pessoas, personagens mitológicos e lugares.
As ocorrências em `LusiadasModernizado.xml` usam, por exemplo,
`ref="autoridades.xml#jupiter"` para apontar para a ficha com
`xml:id="jupiter"`. As edições direita e esquerda não usam esse catálogo.

- Para ampliar uma ficha, acrescente uma nota, imagem ou coordenada à entrada
  correspondente e preserve seu `xml:id`.
- Para uma entidade nova, crie uma entrada em `listPerson` ou `listPlace` com
  um `xml:id` único. Reutilize esse identificador em todas as ocorrências.
- Para reconhecer automaticamente uma nova forma, acrescente-a ao dicionário
  em `marcar_os_lusiadas10.py`, com o mesmo identificador da ficha. O script
  usa o catálogo como destino dos vínculos, e o reconhecimento segue suas
  regras de marcação.
- Em uma cópia com versos em texto corrido, execute na raiz do repositório
  `python3 marcar_os_lusiadas10.py caminho/para/copia.xml --canto 2` para gerar
  uma prévia do Canto II. Confira as ocorrências ambíguas no terminal e os
  vínculos no XML. Na edição modernizada atual, tokenizada em `w`, revise
  as marcações de entidades diretamente no TEI.
- Valide a edição modernizada com `tei_Lusiadas.rng`. O catálogo é um documento
  TEI separado, organizado em `standOff`, e pode ser validado com o esquema
  geral TEI P5 (`tei_all.rng`). Confira também se cada fragmento depois
  de `autoridades.xml#` corresponde a um `xml:id` no catálogo.

## Dicionário de Peixoto e Pinto

`dicionarioPeixotoPinto.xml` é a transcrição em TEI do *Dicionario d'Os
Lusiadas* de Afrânio Peixoto e Pedro A. Pinto (Rio de Janeiro, Francisco Alves,
1924), pp. 61-616, feita a partir do OCR do Internet Archive
(`dicionariodoslus00peix`). Cada verbete é um `entry` com `xml:id` (`abalar`,
`olhar-2`). As abonações ficam em `cit/quote`. Cada referência ao poema é um
`ref` com `@cRef="canto.estrofe"`. Os homógrafos seguidos ficam agrupados em
`superEntry` (`hom-que`). O `@cert` de cada verbete indica a confiança do OCR.

Na edição modernizada, cada palavra é um `w` com `xml:id`
(`w{canto}.{estrofe}.{verso}.{n}`), `@lemma` e `@pos` (spaCy) e `@lemmaRef`,
que aponta para o verbete, como em
`lemmaRef="dicionarioPeixotoPinto.xml#abalar"`. Quando o sentido entre
homógrafos ainda não foi escolhido, `@lemmaRef` aponta para o `superEntry`.
A pontuação fica em `pc`.

- O `@cert` de um `w` indica um vínculo automático: `high` (achado pela
  citação do próprio dicionário), `medium` ou `low`. Ao revisar um vínculo,
  corrija o `@lemmaRef` se precisar e apague o `@cert`. O `vincular.py`
  preserva os vínculos sem `@cert`.
- Os scripts ficam em `dicionario/`. Rode-os na raiz do repositório:
  - `python -I LusiadasTextos/dicionario/extrair_verbetes.py` gera o
    dicionário a partir do OCR. Ele reescreve `dicionarioPeixotoPinto.xml`,
    então as correções manuais devem ir para o XML só depois que a
    extração estiver estável.
  - `python -I LusiadasTextos/dicionario/lematizar.py` tokeniza e lematiza a
    edição modernizada. Rode-o uma única vez, porque recusa um arquivo já
    tokenizado.
  - `python -I LusiadasTextos/dicionario/vincular.py` refaz os vínculos
    automáticos. Pode ser rodado de novo depois de corrigir o dicionário.
  - `python -I LusiadasTextos/dicionario/baixar_imagens.py` baixa as páginas
    do dicionário para `imagens/dicionarioPeixotoPinto/` (fora do git).
- Os relatórios de revisão ficam em `dicionario/revisao_*.csv`. A lista
  completa das revisões pendentes está em `TAREFAS.md`, na raiz.
- `python -I LusiadasTextos/dicionario/planilha_citacoes.py gerar` cria a
  planilha de revisão das citações (`revisao_citacoes.xlsx`).
- `python -I LusiadasTextos/dicionario/planilha_citacoes.py registrar` grava
  as decisões da planilha em `correcoes_citacoes.csv`. O `extrair_verbetes.py`
  reaplica esse arquivo a cada execução, então as correções não se perdem
  quando o dicionário é regenerado.
- `correcoes_verbetes.csv` lista os verbetes que o OCR juntou num só
  (decisão "Dois ou mais verbetes lidos como um só" do site de revisão).
  `correcoes.py` e `extrair_verbetes.py` separam esses verbetes antes de
  aplicar as correções das citações.
- `marcar_os_lusiadas10.py` marca entidades no texto corrido de `l`. Ele
  ainda não foi adaptado ao texto tokenizado em `w`.
- Valide o dicionário com o esquema geral TEI P5 (`tei_all.rng`), como
  `autoridades.xml`.
