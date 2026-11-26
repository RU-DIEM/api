from typing import TYPE_CHECKING

from django.db.transaction import atomic, on_commit

from api_utils.db import set_immediate_constraints
from rudi_auth.models import IdentificadorUser

from .duplicados import registrar_candidatos
from .persona import persona_de

if TYPE_CHECKING:
    from uuid import UUID

    from django.db.models import QuerySet

    from api_auth.models import ApiUser
    from rudi_auth.models import RudiUser

########################################################################################


@atomic
def registrar_identificador(
    *,
    cuenta: ApiUser,
    qs: QuerySet,
    tipo_id: UUID,
    valor: str,
) -> IdentificadorUser:
    persona: RudiUser = persona_de(cuenta)

    identificador: IdentificadorUser = IdentificadorUser.objects.create(
        tipo_id=tipo_id,
        user=persona,
        valor=valor,
    )

    set_immediate_constraints()

    on_commit(lambda: registrar_candidatos(persona.pk), robust=True)

    return qs.get(pk=identificador.pk)
