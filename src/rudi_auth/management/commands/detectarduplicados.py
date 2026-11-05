from typing import override

from django.core.management.base import BaseCommand
from pglock import Skip, advisory

from rudi_auth.services.duplicados import registrar_candidatos, vigentes

########################################################################################


class Command(BaseCommand):
    @advisory(lock_id="rudi_auth.duplicados", side_effect=Skip, timeout=0)
    @override
    def handle(self, *args: str, **options: str) -> None:
        nuevos: int = sum(
            registrar_candidatos(pk)
            for pk in vigentes().values_list("pk", flat=True).iterator()
        )

        self.stdout.write(msg=f"Se propusieron {nuevos} posibles duplicados.")
