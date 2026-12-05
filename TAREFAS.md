# Tarefas de revisão humana

Este arquivo lista as revisões humanas pendentes do projeto. Os números são os
da extração de 5/12/2026 (branch `feat-dicPeixoto`). Eles diminuem à medida
que as decisões são registradas e os scripts rodam de novo.

A coluna **Site** indica se a tarefa pode virar uma fila no site de revisão
(testes.lusiadasdigital.org/revisao), como a revisão das transcrições.

| Situação | Tarefa | Tamanho | Onde | Site |
|---|---|---|---|---|
| em andamento | 0. Transcrições das edições A e B de 1572 | — | site de revisão | já está |
| pronta para começar | 1. Citações do dicionário | 1.328 citações | `revisao_citacoes.xlsx` | sim |
| pronta para começar | 2. Texto dos verbetes (OCR) | 586 verbetes ruins em 335 páginas, além dos sinalizados | `revisao_verbetes.csv` | sim |
| depois da 1 | 3. Escolha entre homógrafos | 10.815 palavras | `LusiadasModernizado.xml` | sim |
| depois da 1 | 4. Palavras sem verbete | 1.705 formas (3.932 ocorrências) | `revisao_vinculos.csv` | sim |
| por amostragem | 5. Conferência dos vínculos automáticos | 41.333 palavras (`medium` e `low`) | `LusiadasModernizado.xml` | em parte |
| por amostragem | 6. Lemas do spaCy | 55.248 palavras, 111 sem lema | `revisao_lemas.csv` | em parte |
| com a coordenação | 7. Decisões de critério | — | este arquivo | não |

Os arquivos de revisão ficam em `LusiadasTextos/dicionario/`, salvo indicação
em contrário.

---

## 1. Citações do dicionário

O dicionário remete cada palavra às estrofes em que ela ocorre, como em
"(7.62)". Em 1.328 citações, a palavra não foi achada na estrofe citada da
edição modernizada.

- **Planilha:** `revisao_citacoes.xlsx`. Cada linha traz um link para a página
  do dicionário (Internet Archive e imagem local), a abonação, o texto da
  estrofe citada e, se houver, a estrofe onde o verso foi achado.
- **Grupo 1 (381):** há sugestão de estrofe, quase sempre um dígito mal lido
  pelo OCR (8.62 → 7.62). Basta escolher "aceitar sugestão".
- **Grupo 2 (491):** há abonação, mas sem sugestão. Pode ser:
  - variante de leitura ("abundancias" × "abastanças");
  - grafia diferente ("Dea" × "Deia"): escolher "referência certa";
  - uso gramatical em que a palavra falta de propósito: escolher "palavra
    omitida";
  - erro de OCR na referência: escolher "corrigir estrofe" e preencher a
    estrofe correta.
- **Grupo 3 (456):** referências das listas "V. cantos", sem abonação. É
  preciso conferir na imagem da página. Tem prioridade menor.
- **Decisões possíveis:**
  - aceitar sugestão;
  - corrigir estrofe (preencher "estrofe correta" no formato `7.62`);
  - referência certa;
  - variante textual;
  - palavra omitida;
  - remover (erro de OCR);
  - dúvida (explicar no comentário).
- **Registrar:** `python -I LusiadasTextos/dicionario/planilha_citacoes.py registrar`.
  As decisões vão para `correcoes_citacoes.csv` (versionado). O comando refaz
  o dicionário, os vínculos e a planilha, que passa a mostrar só o que falta.
  A planilha pode ser dividida entre pessoas por grupo ou por faixa de
  páginas.

## 2. Texto dos verbetes (OCR)

O texto do dicionário saiu do OCR e tem erros. Alguns exemplos: palavras
coladas ("oImperioeas"), letras trocadas ("Hiscudos") e números ilegíveis nas
listas "V. cantos". Cada `entry` tem `@cert`: `high` (2.929), `medium`
(1.563) e `low` (586).

- **`revisao_verbetes.csv`:** 1.831 verbetes com problemas detectados, cada
  um com link para a página:
  - 900 abonações sem referência;
  - 385 verbetes sem nenhuma referência ao poema;
  - 328 entradas com caracteres estranhos;
  - 236 entradas fora da ordem alfabética (podem ser entradas falsas);
  - 175 linhas que o script devolveu ao verbete anterior;
  - 140 entradas sem vírgula.
- **Primeiro, uma amostra.** Antes da revisão linha a linha, convém examinar
  umas 20 páginas para separar dois tipos de erro: **erros de estrutura**
  (entrada falsa, verbetes fundidos, abonação tratada como nota), que se
  corrigem melhor ajustando `extrair_verbetes.py`, e **erros de letra**,
  que são revisão humana.
- **Atenção:** `dicionarioPeixotoPinto.xml` é regenerado a cada execução do
  extrator. Correções feitas direto no XML se perdem. Enquanto não houver um
  registro próprio para o texto dos verbetes, como o de citações, anote-as
  numa planilha.

## 3. Escolha entre homógrafos

Quando a palavra pode ser de mais de um verbete homógrafo e o script não
decidiu, o `@lemmaRef` aponta para o grupo (`superEntry`). São exemplos os 6
verbetes "Que", "Mar (1)" e "Mar (2)", e os 7 "Peito". Isso afeta 10.815
palavras.

- **Tarefa:** para cada palavra, ler o verso e escolher a acepção.
- **Antes de começar:** decidir o critério para as palavras gramaticais, que
  são a maioria das ocorrências (ver item 7).
- **No XML:** substituir o `@lemmaRef` pelo verbete escolhido e apagar o
  `@cert`. O `vincular.py` preserva vínculos sem `@cert`.

## 4. Palavras sem verbete

O arquivo `revisao_vinculos.csv` lista 1.705 formas (3.932 ocorrências) sem
vínculo, como "assim", "água", "ilha" e "mouros". Pode ser:

- grafia de 1924 diferente ("Assi");
- entrada perdida no OCR;
- palavra realmente ausente do dicionário.

Para cada forma, indicar o verbete certo ou "não há verbete". Os casos de OCR
voltam para o item 2.

## 5. Conferência dos vínculos automáticos

| `@cert` | Palavras | Origem do vínculo |
|---|---|---|
| `high` | 9.983 | achado pela citação do próprio dicionário |
| `medium` | 12.460 | forma vinculada de modo unânime nas citações |
| `low` | 28.873 | homógrafos (item 3) ou apenas o lema do spaCy |

Não é preciso revisar tudo. Uma **amostra** de cerca de 200 palavras por
nível basta para medir a taxa de erro. Se `high` e `medium` estiverem acima
de 95% de acerto, podem ser aceitos em bloco.

## 6. Lemas do spaCy

Os `@lemma` e `@pos` vêm do spaCy, treinado em português moderno. Ele erra em
formas antigas e em contrações ("da" vira "de o"). Hoje o lema serve só de
apoio ao vínculo, e o verbete é o que vale para o leitor.

- **111 palavras sem lema:** `revisao_lemas.csv`, quase todas em versos
  revisados depois da lematização.
- **Decidir se vale revisar os lemas** ou adotar a entrada do dicionário
  como lema.

## 7. Decisões de critério (coordenação)

- **Palavras gramaticais** (que, e, o, de, a, se): o dicionário tem várias
  acepções para cada uma. É preciso decidir se vale desambiguar todas as
  ocorrências ou deixá-las ligadas ao grupo de homógrafos.
- **Locuções** ("Onde (por —)", "A custa de", "Em cima"): hoje não são
  vinculadas. É preciso decidir se ligam a todas as palavras da locução ou
  só à primeira.
- **Introdução do dicionário** (pp. 1–60, notas gramaticais e estilísticas):
  decidir se será transcrita.
- **Direitos autorais:** confirmar o domínio público antes de publicar.
  Afrânio Peixoto morreu em 1947; falta confirmar a data de Pedro A. Pinto.
- **Exibição:** definir como o verbete aparece ao clicar na palavra (coluna
  lateral, janela, outro formato).

## Pendências técnicas (não são revisão)

- Adaptar `marcar_os_lusiadas10.py` ao texto tokenizado. Hoje ele espera
  texto corrido em `<l>`, sem `<w>`.
- Criar a interface do verbete no site. As palavras já saem como
  `<span class="palavra" data-verbete="…">`.
- Criar as filas de revisão do dicionário no site de revisão (ver itens com
  "Site: sim").
