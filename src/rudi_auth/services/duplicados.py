from typing import TYPE_CHECKING, Final

from django.contrib.postgres.lookups import Unaccent
from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import CharField, Value
from django.db.models.functions import Concat, Lower, Trim
from django.db.transaction import atomic
from django.utils.timezone import now

from api_exceptions.errors import ConflictError
from rudi_auth.enums import DuplicadoCriterioTypes, DuplicadoEstadoTypes
from rudi_auth.models import IdentificadorUser, PosibleDuplicado, RudiUser
from rudi_catalogos.models import Parametro

if TYPE_CHECKING:
    from collections.abc import Sequence
    from uuid import UUID

    from django.db.models import QuerySet

    from api_auth.models import ApiUser

########################################################################################

UMBRAL: Final[int] = 60

FUSIONADA: Final[str] = "fusionada"


def umbral() -> int:
    valor: object = (
        Parametro.objects
        .filter(codigo="duplicados.umbral_similitud", is_active=True)
        .values_list("valor", flat=True)
        .first()
    )

    return valor if isinstance(valor, int) and not isinstance(valor, bool) else UMBRAL


def nombre_normalizado() -> Trim:
    return Trim(
        Unaccent(
            Lower(
                Concat(
                    "user__first_name",
                    Value(" "),
                    "user__last_name",
                    output_field=CharField(),
                ),
            ),
        ),
    )


def vigentes() -> QuerySet:
    return RudiUser.objects.exclude(estado__codigo=FUSIONADA)


########################################################################################


def candidatos(persona: RudiUser) -> Sequence[tuple[UUID, str, int]]:
    hallados: dict[UUID, tuple[str, int]] = {}

    valores: Sequence[tuple[UUID, str]] = tuple(
        IdentificadorUser.objects.filter(user=persona).values_list(
            "tipo_id", "valor_normalizado"
        ),
    )

    for tipo_id, valor in valores:
        for otro in (
            IdentificadorUser.objects
            .filter(user__in=vigentes(), valor_normalizado=valor)
            .exclude(tipo_id=tipo_id)
            .exclude(user=persona)
            .values_list("user_id", flat=True)
        ):
            hallados[otro] = (DuplicadoCriterioTypes.IDENTIFICADOR, 100)

    nombre: str | None = (
        RudiUser.objects
        .filter(pk=persona.pk)
        .annotate(nombre=nombre_normalizado())
        .values_list("nombre", flat=True)
        .first()
    )

    if persona.fecha_nacimiento is not None and nombre:
        minimo: float = umbral() / 100

        for otro, similitud in (
            vigentes()
            .filter(fecha_nacimiento=persona.fecha_nacimiento)
            .exclude(pk=persona.pk)
            .annotate(similitud=TrigramSimilarity(nombre_normalizado(), nombre))
            .filter(similitud__gte=minimo)
            .values_list("pk", "similitud")
        ):
            hallados.setdefault(
                otro,
                (DuplicadoCriterioTypes.NOMBRE_NACIMIENTO, round(similitud * 100)),
            )

    return tuple((otro, *datos) for otro, datos in hallados.items())


def registrar_candidatos(persona_id: UUID) -> int:
    persona: RudiUser | None = vigentes().filter(pk=persona_id).first()

    if persona is None:
        return 0

    pares: Sequence[PosibleDuplicado] = tuple(
        PosibleDuplicado(
            criterio=criterio,
            similitud=similitud,
            user_a_id=min(persona.pk, otro),
            user_b_id=max(persona.pk, otro),
        )
        for otro, criterio, similitud in candidatos(persona)
    )

    antes: int = PosibleDuplicado.objects.count()

    PosibleDuplicado.objects.bulk_create(pares, ignore_conflicts=True)

    return PosibleDuplicado.objects.count() - antes


########################################################################################


@atomic
def marcar_distintos(
    *,
    cuenta: ApiUser,
    motivo: str,
    posible_duplicado_id: UUID,
    qs: QuerySet,
) -> PosibleDuplicado:
    if not PosibleDuplicado.objects.filter(
        estado=DuplicadoEstadoTypes.PENDIENTE,
        pk=posible_duplicado_id,
    ).update(
        decidido_at=now(),
        decidido_por=cuenta,
        estado=DuplicadoEstadoTypes.DISTINTOS,
        motivo=motivo,
    ):
        raise ConflictError(detail="El par no existe o ya fue resuelto.")

    return qs.get(pk=posible_duplicado_id)
