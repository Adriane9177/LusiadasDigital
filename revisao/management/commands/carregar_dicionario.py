from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from revisao.dicionario import carregar


class Command(BaseCommand):
    help = ("Põe em dia as filas de revisão do Dicionário de Peixoto e Pinto (homógrafos e "
            "citações) com os arquivos de LusiadasTextos/. Pode ser repetido à vontade: as "
            "decisões já tomadas são preservadas.")

    def add_arguments(self, parser):
        parser.add_argument("--textos", default=settings.BASE_DIR / "LusiadasTextos")

    def handle(self, *args, **opcoes):
        try:
            conta = carregar(opcoes["textos"])
        except (OSError, ValueError, KeyError) as erro:
            raise CommandError(f"Não foi possível ler os arquivos do dicionário: {erro}")
        for tipo, c in conta.items():
            self.stdout.write(self.style.SUCCESS(
                f"{tipo}: {c['novas']} nova(s), {c['atualizadas']} atualizada(s), "
                f"{c['encerradas']} encerrada(s); {c['pendentes']} pendente(s)."))
