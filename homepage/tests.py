import re

from django.test import TestCase
from django.urls import reverse

from .models import Canto, PaginaTexto
from .utils.tei import tei_para_html, tei_para_html_comparado


def tei(*estrofes):
    """Monta um TEI mínimo. Cada estrofe é (numero, [versos em XML])."""
    lgs = "".join(
        f'<lg n="{n}">' + "".join(f"<l>{v}</l>" for v in versos) + "</lg>"
        for n, versos in estrofes
    )
    return f'<div type="canto" n="1">{lgs}</div>'


class DiferencasTests(TestCase):
    def comparar(self, a, b):
        return tei_para_html_comparado(tei((1, [a])), tei((1, [b])))

    def test_palavra_diferente_e_marcada_nos_dois_lados(self):
        html_a, html_b, total = self.comparar("edificáram novo Reino", "edificarão novo Reino")
        self.assertEqual(total, 1)
        self.assertIn('<span class="dif">edificáram</span> novo Reino', html_a)
        self.assertIn('<span class="dif">edificarão</span> novo Reino', html_b)

    def test_versos_iguais_nao_recebem_marcacao(self):
        html_a, html_b, total = self.comparar("As armas e os barões", "As armas e os barões")
        self.assertEqual(total, 0)
        self.assertNotIn("dif", html_a + html_b)

    def test_so_pontuacao_e_nivel_leve(self):
        html_a, html_b, _ = self.comparar("força humana:", "força humana.")
        self.assertIn('<span class="dif dif--leve">:</span>', html_a)
        self.assertIn('<span class="dif dif--leve">.</span>', html_b)

    def test_hifenizacao_e_nivel_leve(self):
        html_a, html_b, _ = self.comparar("praya Lusi-tana,", "praya Lusitana,")
        self.assertIn("dif--leve", html_a)
        self.assertIn("dif--leve", html_b)
        self.assertNotIn('class="dif"', html_a + html_b)

    def test_palavra_a_mais_marca_so_o_lado_que_a_tem(self):
        html_a, html_b, total = self.comparar("E entre gente remota", "entre gente remota")
        self.assertEqual(total, 1)
        self.assertIn('<span class="dif">E</span>', html_a)
        self.assertNotIn("dif", html_b)

    def test_quebra_de_linha_lb_e_preservada(self):
        html_a, html_b, _ = self.comparar('os ba-<lb break="no"/>rões novos', "os barões velhos")
        self.assertIn("<br>", html_a)  # <lb/> continua virando <br>
        # "ba-" + <lb/> + "rões" x "barões": só hifenização, nível leve, nos dois pedaços
        self.assertIn('<span class="dif dif--leve">ba-</span><br><span class="dif dif--leve">rões</span>', html_a)
        self.assertIn('<span class="dif">novos</span>', html_a)
        self.assertIn('<span class="dif">velhos</span>', html_b)

    def test_estrofes_sao_pareadas_pelo_numero_e_versos_pela_posicao(self):
        a = tei((1, ["um", "dois"]), (2, ["tres", "quatro"]))
        b = tei((2, ["tres", "QUATRO"]), (1, ["um", "dois"]))  # ordem trocada
        html_a, html_b, total = tei_para_html_comparado(a, b)
        self.assertEqual(total, 1)
        self.assertIn('<span class="dif">quatro</span>', html_a)
        self.assertIn('<span class="dif">QUATRO</span>', html_b)

    def test_estrofe_sem_par_nao_quebra(self):
        a = tei((1, ["um"]), (2, ["dois"]))
        b = tei((1, ["um"]))
        _, _, total = tei_para_html_comparado(a, b)
        self.assertEqual(total, 0)

    def test_html_continua_com_estrutura_de_estrofe_e_verso(self):
        html_a, _, _ = self.comparar("um dois", "um tres")
        self.assertIn('class="estrofe"', html_a)
        self.assertIn('data-estrofe="1"', html_a)
        self.assertIn('class="verso"', html_a)

    def test_xml_invalido_nao_levanta_excecao(self):
        html_a, html_b, total = tei_para_html_comparado("<lg>", tei((1, ["ok"])))
        self.assertIn("aviso-erro", html_a)
        self.assertEqual(total, 0)

    def test_sem_comparacao_html_e_igual_ao_de_antes(self):
        xml = tei((1, ["um dois"]))
        self.assertEqual(tei_para_html(xml), tei_para_html_comparado(xml, xml)[0])


class EdicaoTokenizadaTests(TestCase):
    """Edição modernizada com <w>/<pc> e vínculos ao Dicionário de Peixoto e Pinto."""

    VERSO = (
        '<w lemma="o" lemmaRef="dicionarioPeixotoPinto.xml#o" cert="high">As</w> '
        '<w lemma="arma" lemmaRef="dicionarioPeixotoPinto.xml#arma">armas</w> '
        '<w lemmaRef="dicionarioPeixotoPinto.xml#e dicionarioPeixotoPinto.xml#e-2">e</w>'
        '<pc>,</pc> <persName ref="autoridades.xml#marte"><w>Marte</w></persName>'
    )

    def test_espacos_entre_palavras_sao_mantidos(self):
        html = tei_para_html(tei((1, [self.VERSO])))
        texto = re.sub(r"<[^>]+>", "", html)
        self.assertIn("As armas e, Marte", texto)

    def test_palavra_leva_os_verbetes(self):
        html = tei_para_html(tei((1, [self.VERSO])))
        self.assertIn('<span class="palavra" data-verbete="arma" data-lema="arma">armas</span>', html)
        self.assertIn('data-verbete="e e-2"', html)
        self.assertNotIn("lemmaRef", html)

    def test_indentacao_entre_estrofes_nao_vira_texto(self):
        xml = '<div type="canto" n="1">\n  <lg n="1">\n    <l><w>As</w> <w>armas</w></l>\n  </lg>\n</div>'
        html = tei_para_html(xml)
        self.assertNotIn("\n", html)


class LeituraViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        canto = Canto.objects.create(numero=1, titulo="Canto Primeiro")
        PaginaTexto.objects.create(canto=canto, numero=1, versao="original_a", tei_xml=tei((1, ["praya Lusi-tana"])))
        PaginaTexto.objects.create(canto=canto, numero=1, versao="original_b", tei_xml=tei((1, ["praia Lusitana"])))

    def url(self, esq, dir):
        return reverse("leitura", args=[1, esq, "esq"]) + f"?p=1&dir={dir}"

    def test_duas_versoes_mostram_botao_e_contagem(self):
        r = self.client.get(self.url("original_a", "original_b"))
        self.assertContains(r, "alternar-diferencas")
        self.assertContains(r, 'class="dif')
        self.assertTrue(r.context["pode_comparar"])

    def test_mesma_versao_nos_dois_lados_nao_compara(self):
        r = self.client.get(self.url("original_a", "original_a"))
        self.assertNotContains(r, "alternar-diferencas")
        self.assertFalse(r.context["pode_comparar"])

    def test_coluna_de_imagem_nao_compara(self):
        r = self.client.get(self.url("original_a", "imagem_a"))
        self.assertNotContains(r, "alternar-diferencas")


# ---------------------------------------------------------------------------
# Importação de todos os cantos + relatório de integridade
# ---------------------------------------------------------------------------
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from lxml import etree

from .utils.importacao import ESTROFES_ESPERADAS, carregar_xml, verificar_integridade


def estrofe_xml(n, versos=8, texto="verso"):
    ls = "".join(f"<l>{texto} {n}.{i}</l>" for i in range(1, versos + 1))
    return f'<lg type="estrofe" n="{n}">{ls}</lg>'


def arquivo_tei(pasta, nome, cantos):
    """cantos: lista de (n_do_atributo, [estrofes em XML])."""
    divs = "".join(
        f'<div type="canto" n="{n}"><head>Canto {n}</head>{"".join(estrofes)}</div>'
        for n, estrofes in cantos
    )
    caminho = Path(pasta) / nome
    caminho.write_text(f'<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>{divs}</body></text></TEI>', encoding="utf-8")
    return caminho


class IntegridadeTests(TestCase):
    def verificar(self, cantos, esperados=None):
        with tempfile.TemporaryDirectory() as pasta:
            root = carregar_xml(arquivo_tei(pasta, "t.xml", cantos))
        return verificar_integridade(root, esperados or {1: 2, 2: 2})

    def mensagens(self, problemas):
        return " | ".join(str(p) for p in problemas)

    def test_arquivo_sem_problemas(self):
        problemas = self.verificar([("1", [estrofe_xml(1), estrofe_xml(2)]), ("2", [estrofe_xml(1), estrofe_xml(2)])])
        self.assertEqual(problemas, [])

    def test_canto_com_n_errado_e_apontado(self):
        problemas = self.verificar([("1", [estrofe_xml(1), estrofe_xml(2)]), ("8", [estrofe_xml(1), estrofe_xml(2)])])
        self.assertIn('posição 2 está marcado n="8"', self.mensagens(problemas))

    def test_estrofes_com_1_7_e_9_versos(self):
        problemas = self.verificar([
            ("1", [estrofe_xml(1, 1), estrofe_xml(2, 9)]),
            ("2", [estrofe_xml(1, 7), estrofe_xml(2)]),
        ])
        texto = self.mensagens(problemas)
        self.assertIn("estrofe 1 tem 1 verso(s)", texto)
        self.assertIn("fragmento", texto)  # dica para estrofe de 1 verso
        self.assertIn("estrofe 2 tem 9 verso(s)", texto)
        self.assertIn("estrofe 1 tem 7 verso(s)", texto)

    def test_numeracao_repetida_e_com_lacuna(self):
        problemas = self.verificar([("1", [estrofe_xml(1), estrofe_xml(3), estrofe_xml(3)]), ("2", [estrofe_xml(1), estrofe_xml(2)])])
        texto = self.mensagens(problemas)
        self.assertIn("repetido: 3 aparece 2 vezes", texto)
        self.assertIn("falta(m) 2", texto)
        self.assertIn("3 estrofes (esperado: 2)", texto)

    def test_arquivo_parcial_e_informativo(self):
        problemas = self.verificar([("1", [estrofe_xml(1), estrofe_xml(2)])])
        self.assertTrue(any(p.nivel == "INFO" and "arquivo parcial" in p.mensagem for p in problemas))
        self.assertFalse(any(p.nivel == "ERRO" for p in problemas))


class ImportarTudoTests(TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        dois = [estrofe_xml(1), estrofe_xml(2), estrofe_xml(3)]
        arquivo_tei(self.pasta.name, "LusiadasModernizado.xml", [("1", dois), ("2", dois)])
        arquivo_tei(self.pasta.name, "LusiadasEsquerda.xml", [("1", dois)])          # parcial
        arquivo_tei(self.pasta.name, "LusiadasDireita.xml", [("1", dois), ("8", dois)])  # 2º canto com n errado

    def rodar(self, *extra):
        saida = StringIO()
        call_command("importar_tudo", "--pasta", self.pasta.name, "--cantos", "1", "2", *extra, stdout=saida)
        return saida.getvalue()

    def rodar_todos(self, *extra):
        saida = StringIO()
        call_command("importar_tudo", "--pasta", self.pasta.name, *extra, stdout=saida)
        return saida.getvalue()

    def test_importa_as_tres_versoes_usando_a_posicao_do_canto(self):
        saida = self.rodar()
        self.assertEqual(Canto.objects.count(), 2)
        self.assertEqual(PaginaTexto.objects.filter(versao="modernizado").count(), 4)  # 2 cantos x 2 págs
        self.assertEqual(PaginaTexto.objects.filter(versao="original_a").count(), 2)   # só o canto 1
        # o <div n="8"> do arquivo B foi gravado como canto 2
        self.assertTrue(PaginaTexto.objects.filter(versao="original_b", canto__numero=2).exists())
        self.assertFalse(Canto.objects.filter(numero=8).exists())
        self.assertIn('marcado n="8"', saida)

    def test_so_relatorio_nao_grava_nada(self):
        saida = self.rodar("--so-relatorio")
        self.assertEqual(PaginaTexto.objects.count(), 0)
        self.assertIn("nada foi gravado", saida)

    def test_rodar_de_novo_atualiza_sem_duplicar(self):
        self.rodar()
        total = PaginaTexto.objects.count()
        self.rodar()
        self.assertEqual(PaginaTexto.objects.count(), total)

    def test_remove_paginas_que_deixaram_de_existir_no_xml(self):
        self.rodar()
        arquivo_tei(
            self.pasta.name,
            "LusiadasModernizado.xml",
            [("1", [estrofe_xml(1)]), ("2", [estrofe_xml(1), estrofe_xml(2)])],
        )

        self.rodar()

        self.assertEqual(
            PaginaTexto.objects.filter(canto__numero=1, versao="modernizado").count(),
            1,
        )
        self.assertEqual(
            PaginaTexto.objects.filter(canto__numero=2, versao="modernizado").count(),
            1,
        )

    def test_remove_canto_ausente_de_todos_os_xmls(self):
        self.rodar()
        for nome in (
            "LusiadasModernizado.xml",
            "LusiadasEsquerda.xml",
            "LusiadasDireita.xml",
        ):
            arquivo_tei(self.pasta.name, nome, [("1", [estrofe_xml(1)])])

        self.rodar_todos()

        self.assertFalse(Canto.objects.filter(numero=2).exists())
        self.assertFalse(PaginaTexto.objects.filter(canto__numero=2).exists())

    def test_filtro_de_cantos_preserva_registros_fora_do_escopo(self):
        self.rodar()
        canto = Canto.objects.create(numero=3, titulo="Canto fora do escopo")
        PaginaTexto.objects.create(
            canto=canto,
            numero=1,
            versao="modernizado",
            tei_xml=tei((1, ["texto preservado"])),
        )

        self.rodar()

        self.assertTrue(
            PaginaTexto.objects.filter(canto=canto, versao="modernizado").exists()
        )

    def test_relatorio_pode_ser_salvo_em_arquivo(self):
        destino = Path(self.pasta.name) / "relatorio.txt"
        self.rodar("--so-relatorio", "--relatorio", str(destino))
        self.assertIn("LusiadasDireita.xml", destino.read_text(encoding="utf-8"))

    def test_importar_canto_continua_funcionando(self):
        caminho = Path(self.pasta.name) / "LusiadasModernizado.xml"
        call_command("importar_canto", "1", str(caminho), "--versao", "modernizado", stdout=StringIO())
        self.assertEqual(PaginaTexto.objects.filter(canto__numero=1, versao="modernizado").count(), 2)


# ---------------------------------------------------------------------------
# Paginação real, pelas <pb facs="..."> dos originais
# ---------------------------------------------------------------------------
from django.test import override_settings

from .models import PaginaImagem
from .utils.indice_estrofes import construir_indice_estrofes


def arquivo_paginado(pasta, nome, prefixo):
    """2 cantos; a 2ª página tem o fim do canto 1 e o começo do canto 2.

    pág. 1: canto 1, estrofes 1-2 | pág. 2: c1 e3 + c2 e1 | pág. 3: c2 e2
    """
    pb = lambda i: f'<pb facs="../img/{prefixo}{i:03d}.jpg"/>'
    corpo = (
        pb(1)
        + f'<div type="canto" n="1"><head>Canto 1</head>{estrofe_xml(1)}{estrofe_xml(2)}'
        + f'<fw type="catch">x</fw>{pb(2)}{estrofe_xml(3)}</div>'
        + f'<div type="canto" n="2"><head>Canto 2</head>{estrofe_xml(1)}{pb(3)}{estrofe_xml(2)}</div>'
    )
    caminho = Path(pasta) / nome
    caminho.write_text(f'<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>{corpo}</body></text></TEI>', encoding="utf-8")


class PaginacaoRealTests(TestCase):
    def setUp(self):
        self.raiz = tempfile.TemporaryDirectory()
        self.addCleanup(self.raiz.cleanup)
        raiz = Path(self.raiz.name)
        self.pasta = raiz / "textos"
        self.pasta.mkdir()
        (raiz / "img").mkdir()
        self.media = raiz / "media"
        tres = [estrofe_xml(1), estrofe_xml(2), estrofe_xml(3)]
        arquivo_tei(self.pasta, "LusiadasModernizado.xml", [("1", tres), ("2", tres[:2])])
        arquivo_paginado(self.pasta, "LusiadasEsquerda.xml", "E")
        arquivo_paginado(self.pasta, "LusiadasDireita.xml", "D")
        for i in (1, 2, 3):
            (raiz / "img" / f"E{i:03d}.jpg").write_bytes(b"jpg")
        for i in (1, 2):  # falta a D003
            (raiz / "img" / f"D{i:03d}.jpg").write_bytes(b"jpg")

    def rodar(self, *extra):
        saida = StringIO()
        with override_settings(MEDIA_ROOT=str(self.media)):
            call_command("importar_tudo", "--pasta", str(self.pasta), *extra, stdout=saida)
        return saida.getvalue()

    def estrofes(self, canto, numero, versao):
        tei = PaginaTexto.objects.get(canto__numero=canto, numero=numero, versao=versao).tei_xml
        raiz = etree.fromstring(tei)
        return [(int(lg.getparent().get("n")), int(lg.get("n"))) for lg in raiz.iter("lg")]

    def test_paginas_seguem_as_pb_e_a_pagina_compartilhada_vai_para_os_dois_cantos(self):
        self.rodar()
        for versao in ("original_a", "original_b", "modernizado"):
            self.assertEqual(PaginaTexto.objects.filter(canto__numero=1, versao=versao).count(), 2)
            self.assertEqual(PaginaTexto.objects.filter(canto__numero=2, versao=versao).count(), 2)
            self.assertEqual(self.estrofes(1, 1, versao), [(1, 1), (1, 2)])
            self.assertEqual(self.estrofes(1, 2, versao), [(1, 3), (2, 1)])
            self.assertEqual(self.estrofes(2, 1, versao), [(1, 3), (2, 1)])
            self.assertEqual(self.estrofes(2, 2, versao), [(2, 2)])

    def test_imagens_sao_copiadas_e_associadas(self):
        saida = self.rodar()
        img = PaginaImagem.objects.get(canto__numero=2, numero=1, edicao="A")
        self.assertEqual(img.imagem.name, "facsimile/img/E002.jpg")
        self.assertTrue((self.media / "facsimile" / "img" / "E002.jpg").exists())
        self.assertEqual(PaginaImagem.objects.filter(edicao="A").count(), 4)
        # D003 não existe: a página fica sem imagem B e o comando avisa
        self.assertFalse(PaginaImagem.objects.filter(canto__numero=2, numero=2, edicao="B").exists())
        self.assertIn("D003.jpg", saida)

    def test_sem_imagens(self):
        self.rodar("--sem-imagens")
        self.assertEqual(PaginaImagem.objects.count(), 0)

    def test_por_pagina_forca_paginacao_sintetica(self):
        self.rodar("--por-pagina", "1", "--sem-imagens")
        self.assertEqual(PaginaTexto.objects.filter(canto__numero=1, versao="original_a").count(), 3)

    def test_indice_de_estrofes_ignora_o_outro_canto_da_pagina(self):
        self.rodar("--sem-imagens")
        self.assertEqual(construir_indice_estrofes(1, "original_a"), {1: 1, 2: 1, 3: 2})
        self.assertEqual(construir_indice_estrofes(2, "original_a"), {1: 1, 2: 2})

    def test_leitura_mostra_texto_ao_lado_da_imagem(self):
        self.rodar()
        r = self.client.get(reverse("leitura", args=[2, "original_a", "esq"]) + "?p=1&dir=imagem_a")
        self.assertContains(r, "facsimile/img/E002.jpg")
        self.assertContains(r, 'data-estrofe="3"')
