"""Escreve e lê planilhas .xlsx simples sem dependências além do lxml.

Basta para as planilhas de revisão: uma aba, texto, números, links, largura
de coluna, quebra de linha, cabeçalho congelado com filtro e listas
suspensas. A leitura aceita a planilha depois de salva no Excel ou no
LibreOffice (strings compartilhadas ou em linha).
"""
import re
import zipfile
from xml.sax.saxutils import escape

from lxml import etree

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"


def coluna(n):
    """0 -> A, 25 -> Z, 26 -> AA."""
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _attr(v):
    return escape(str(v), {'"': "&quot;"})


def escrever(caminho, cabecalho, linhas, larguras=None, links=None, listas=None,
             nome_aba="Revisão", editaveis=()):
    """Grava a planilha.

    linhas:   lista de listas (str, int ou None)
    larguras: {índice da coluna: largura em caracteres}
    links:    {(linha, coluna): url}, linha 0 = primeira linha de dados
    listas:   {índice da coluna: [opções]} -> lista suspensa na coluna toda
    editaveis: colunas destacadas (fundo amarelo) para o revisor preencher,
              em formato texto (o Excel não converte "7.10" em 7,1)
    """
    larguras, links, listas = larguras or {}, links or {}, listas or {}
    n_lin, n_col = len(linhas) + 1, len(cabecalho)
    fim = f"{coluna(n_col - 1)}{n_lin}"

    def celula(ref, valor, estilo):
        if valor is None or valor == "":
            return f'<c r="{ref}" s="{estilo}"/>'
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            return f'<c r="{ref}" s="{estilo}"><v>{valor}</v></c>'
        texto = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(valor)))
        return f'<c r="{ref}" t="inlineStr" s="{estilo}"><is><t xml:space="preserve">{texto}</t></is></c>'

    xs = [f'<row r="1">' + "".join(celula(f"{coluna(j)}1", h, 1) for j, h in enumerate(cabecalho)) + "</row>"]
    for i, linha in enumerate(linhas, start=2):
        cels = []
        for j, valor in enumerate(linha):
            estilo = 3 if (i - 2, j) in links else 4 if j in editaveis else 2
            cels.append(celula(f"{coluna(j)}{i}", valor, estilo))
        xs.append(f'<row r="{i}">' + "".join(cels) + "</row>")

    cols = "".join(f'<col min="{j + 1}" max="{j + 1}" width="{w}" customWidth="1"/>'
                   for j, w in sorted(larguras.items()))
    validacoes = ""
    if listas:
        partes = []
        for j, opcoes in listas.items():
            formula = '"' + ",".join(opcoes) + '"'
            partes.append(f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" '
                          f'sqref="{coluna(j)}2:{coluna(j)}{n_lin}"><formula1>{escape(formula)}</formula1>'
                          f'</dataValidation>')
        validacoes = f'<dataValidations count="{len(partes)}">' + "".join(partes) + "</dataValidations>"
    hl, rels = [], []
    for k, ((i, j), url) in enumerate(sorted(links.items()), start=1):
        hl.append(f'<hyperlink ref="{coluna(j)}{i + 2}" r:id="rId{k}"/>')
        rels.append(f'<Relationship Id="rId{k}" Type="{R}/hyperlink" Target="{_attr(url)}" TargetMode="External"/>')

    folha = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             f'<worksheet xmlns="{NS}" xmlns:r="{R}">'
             f'<dimension ref="A1:{fim}"/>'
             '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
             'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
             '<sheetFormatPr defaultRowHeight="15"/>'
             + (f"<cols>{cols}</cols>" if cols else "")
             + "<sheetData>" + "".join(xs) + "</sheetData>"
             + f'<autoFilter ref="A1:{fim}"/>'
             + validacoes
             + (f"<hyperlinks>{''.join(hl)}</hyperlinks>" if hl else "")
             + "</worksheet>")
    estilos = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               f'<styleSheet xmlns="{NS}">'
               '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font>'
               '<font><b/><sz val="11"/><name val="Calibri"/></font>'
               '<font><u/><sz val="11"/><color rgb="FF0563C1"/><name val="Calibri"/></font></fonts>'
               '<fills count="4"><fill><patternFill patternType="none"/></fill>'
               '<fill><patternFill patternType="gray125"/></fill>'
               '<fill><patternFill patternType="solid"><fgColor rgb="FFDDE5F0"/></patternFill></fill>'
               '<fill><patternFill patternType="solid"><fgColor rgb="FFFFF4C2"/></patternFill></fill></fills>'
               '<borders count="1"><border/></borders>'
               '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
               '<cellXfs count="5"><xf/>'
               '<xf fontId="1" fillId="2" applyFont="1" applyFill="1" applyAlignment="1">'
               '<alignment vertical="top" wrapText="1"/></xf>'
               '<xf applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
               '<xf fontId="2" applyFont="1" applyAlignment="1"><alignment vertical="top"/></xf>'
               '<xf numFmtId="49" fillId="3" applyNumberFormat="1" applyFill="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
               '</cellXfs></styleSheet>')
    livro = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             f'<workbook xmlns="{NS}" xmlns:r="{R}"><sheets>'
             f'<sheet name="{_attr(nome_aba)}" sheetId="1" r:id="rId1"/></sheets>'
             f'<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'
             f"'{_attr(nome_aba)}'!$A$1:${coluna(n_col - 1)}${n_lin}</definedName></definedNames>"
             '</workbook>')
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{PR}">'
                   f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{PR}">'
                   f'<Relationship Id="rId1" Type="{R}/worksheet" Target="worksheets/sheet1.xml"/>'
                   f'<Relationship Id="rId2" Type="{R}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", livro)
        z.writestr("xl/styles.xml", estilos)
        z.writestr("xl/worksheets/sheet1.xml", folha)
        z.writestr("xl/worksheets/_rels/sheet1.xml.rels",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{PR}">'
                   + "".join(rels) + "</Relationships>")


def ler(caminho):
    """[{cabeçalho: valor}] da primeira aba."""
    n = {"m": NS}
    with zipfile.ZipFile(caminho) as z:
        nomes = z.namelist()
        compartilhadas = []
        if "xl/sharedStrings.xml" in nomes:
            for si in etree.fromstring(z.read("xl/sharedStrings.xml")).iterfind("m:si", n):
                compartilhadas.append("".join(si.itertext()))
        rels = etree.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        primeira = etree.fromstring(z.read("xl/workbook.xml")).find("m:sheets/m:sheet", n)
        rid = primeira.get(f"{{{R}}}id")
        alvo = next(r.get("Target") for r in rels if r.get("Id") == rid)
        alvo = alvo.lstrip("/")
        folha = etree.fromstring(z.read(alvo if alvo.startswith("xl/") else "xl/" + alvo))

    def valor(c):
        t = c.get("t")
        if t == "inlineStr":
            return "".join(c.find("m:is", n).itertext())
        v = c.findtext("m:v", namespaces=n)
        if v is None:
            return ""
        if t == "s":
            return compartilhadas[int(v)]
        if t in (None, "n") and re.fullmatch(r"-?\d+(\.0+)?", v):
            return str(int(float(v)))
        return v

    tabela = []
    for row in folha.iterfind("m:sheetData/m:row", n):
        linha = {}
        for c in row.iterfind("m:c", n):
            letras = re.match(r"[A-Z]+", c.get("r")).group()
            j = 0
            for ch in letras:
                j = j * 26 + ord(ch) - 64
            linha[j - 1] = valor(c)
        tabela.append([linha.get(j, "") for j in range(max(linha, default=-1) + 1)])
    if not tabela:
        return []
    cab = tabela[0]
    return [{cab[j]: (lin[j] if j < len(lin) else "") for j in range(len(cab))} for lin in tabela[1:]]
