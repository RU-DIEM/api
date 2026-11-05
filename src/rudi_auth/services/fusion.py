from typing import TYPE_CHECKING, Final

from django.db import IntegrityError
from django.db.models import Q
from django.db.transaction import atomic
from django.utils.timezone import localdate, now
from pgtrigger import ignore

from api_exceptions.errors import ConflictError, ForbiddenError, NotFoundError
from api_utils.db import set_immediate_constraints
from rudi_actividades.models import ActividadResponsable
from rudi_auth.enums import DuplicadoEstadoTypes
from rudi_auth.models import (
    FusionUsuario,
    IdentificadorUser,
    PosibleDuplicado,
    RudiUser,
)
from rudi_auth.seeders import MOTIVO_FUSION
from rudi_auth.services.persona import puede
from rudi_catalogos.enums import MotivoAmbitoTypes
from rudi_catalogos.models import Motivo
from rudi_estados.enums import ActorTypes
from rudi_estados.models import EstadoRudiUser
from rudi_estados.services.actor import set_actor
from rudi_estados.services.transicion import transicionar
from rudi_participacion.models import (
    Entrega,
    Equipo,
    EquipoFaseIntegrante,
    EquipoMiembro,
    Inscripcion,
    Participacion,
)
from rudi_portafolio.models import PropuestaIntegrante
from rudi_profiles.models import (
    DocenteProfile,
    EstudianteProfile,
    ExternoProfile,
    MentorProfile,
)
from rudi_puntos.models import MovimientoPunto

if TYPE_CHECKING:
    from collections.abc import Sequence
    from uuid import UUID

    from django.db.models import QuerySet

    from api_auth.models import ApiUser
    from api_utils.types import DatabaseModel

########################################################################################

SOLO_LECTURA: Final[Sequence[str]] = (
    "rudiparticipacion.Entrega:trg_readonly_sujeto",
    "rudiparticipacion.Inscripcion:trg_readonly_origen",
    "rudiparticipacion.Participacion:trg_readonly_snapshot",
    "rudipuntos.MovimientoPunto:trg_readonly_asiento",
)

PERFILES: Final[Sequence[type[DatabaseModel]]] = (
    DocenteProfile,
    EstudianteProfile,
    ExternoProfile,
    MentorProfile,
)

DESCRIPCION: Final[str] = "Fusión de registros duplicados."


class Previsualizacion(Exception):  # ruff: ignore[error-suffix-on-exception-name]
    def __init__(self, detalle: dict) -> None:
        super().__init__()

        self.detalle: dict = detalle


########################################################################################


def motivo_fusion(ambito: MotivoAmbitoTypes) -> UUID:
    motivo: UUID | None = (
        Motivo.objects
        .filter(ambito=ambito, codigo=MOTIVO_FUSION, is_active=True)
        .values_list("pk", flat=True)
        .first()
    )

    if motivo is None:
        raise ConflictError(detail="No hay un motivo de fusión configurado.")

    return motivo


def ids(qs: QuerySet) -> list[str]:
    return [str(pk) for pk in qs.values_list("pk", flat=True)]


def mover(qs: QuerySet, conservado: RudiUser, campo: str = "user") -> list[str]:
    movidos: list[str] = ids(qs)

    qs.update(**{campo: conservado})

    return movidos


########################################################################################


def resolver_participaciones(conservado: RudiUser, absorbido: RudiUser) -> list[str]:
    anuladas: list[str] = []

    vivas: QuerySet = Participacion.objects.filter(anulada_at__isnull=True)

    for propia in vivas.filter(user=absorbido).select_related("actividad"):
        otra: Participacion | None = vivas.filter(
            actividad_id=propia.actividad_id,
            user=conservado,
        ).first()

        if otra is None:
            continue

        if propia.validada_at is None or otra.validada_at is None:
            raise ConflictError(
                detail=(
                    "Ambas personas participan en "
                    f"«{propia.actividad.nombre}» y alguna participación no está "
                    "validada; valídala o anúlala antes de fusionar."
                ),
            )

        sobra: Participacion = max(propia, otra, key=lambda p: p.created_at)

        transicionar(
            actor=ActorTypes.ADMIN,
            anulada_at=now(),
            codigo="anulada",
            entidad="participacion",
            motivo_descripcion=DESCRIPCION,
            motivo_id=motivo_fusion(MotivoAmbitoTypes.NULL_PARTICIPACION),
            pk=sobra.pk,
            qs=Participacion.objects.all(),
        )

        anuladas.append(str(sobra.pk))

    return anuladas


def bloquea_cierre(inscripcion: Inscripcion) -> bool:
    return Participacion.objects.filter(
        anulada_at__isnull=True,
        inscripcion=inscripcion,
        validada_at__isnull=False,
    ).exists()


def resolver_inscripciones(conservado: RudiUser, absorbido: RudiUser) -> list[str]:
    canceladas: list[str] = []

    abiertas: QuerySet = Inscripcion.objects.filter(cerrada_at__isnull=True)

    for propia in abiertas.filter(user=absorbido).select_related("actividad"):
        otra: Inscripcion | None = abiertas.filter(
            actividad_id=propia.actividad_id,
            user=conservado,
        ).first()

        if otra is None:
            continue

        sobra: Inscripcion | None = next(
            (i for i in (propia, otra) if not bloquea_cierre(i)),
            None,
        )

        if sobra is None:
            raise ConflictError(
                detail=(
                    "Ambas inscripciones en "
                    f"«{propia.actividad.nombre}» tienen participaciones validadas."
                ),
            )

        transicionar(
            actor=ActorTypes.ADMIN,
            cerrada_at=now(),
            codigo="cancelada",
            entidad="inscripcion",
            motivo_descripcion=DESCRIPCION,
            motivo_id=motivo_fusion(MotivoAmbitoTypes.CANCEL_INSCRIPCION),
            pk=sobra.pk,
            posicion_espera=None,
            qs=Inscripcion.objects.all(),
        )

        canceladas.append(str(sobra.pk))

    return canceladas


def retirar_repetidos(conservado: RudiUser, absorbido: RudiUser) -> dict[str, list]:
    miembros: QuerySet = EquipoMiembro.objects.filter(
        equipo__actividad__in=EquipoMiembro.objects.filter(
            retirado_at__isnull=True, user=conservado
        ).values("equipo__actividad"),
        retirado_at__isnull=True,
        user=absorbido,
    )
    responsables: QuerySet = ActividadResponsable.objects.filter(
        actividad__in=ActividadResponsable.objects.filter(
            retirado_at__isnull=True, user=conservado
        ).values("actividad"),
        retirado_at__isnull=True,
        user=absorbido,
    )
    integrantes: QuerySet = PropuestaIntegrante.objects.filter(
        hasta__isnull=True,
        propuesta__in=PropuestaIntegrante.objects.filter(
            hasta__isnull=True, user=conservado
        ).values("propuesta"),
        user=absorbido,
    )

    retirados: dict[str, list] = {
        "equipo_miembro": ids(miembros),
        "actividad_responsable": ids(responsables),
        "propuesta_integrante": ids(integrantes),
    }

    miembros.update(is_lider=False, retirado_at=now())
    responsables.update(retirado_at=now())

    for integrante in integrantes:
        integrante.hasta = max(integrante.desde, localdate())
        integrante.save(update_fields=["hasta"])

    return retirados


########################################################################################


def mover_identificadores(conservado: RudiUser, absorbido: RudiUser) -> dict:
    tipos: set = set(
        IdentificadorUser.objects.filter(user=conservado).values_list(
            "tipo_id", flat=True
        ),
    )
    tiene_principal: bool = IdentificadorUser.objects.filter(
        is_main=True,
        user=conservado,
    ).exists()

    propios: QuerySet = IdentificadorUser.objects.filter(user=absorbido)

    choques: list[str] = ids(propios.filter(tipo_id__in=tipos))
    movibles: QuerySet = propios.exclude(tipo_id__in=tipos)

    if tiene_principal:
        movibles.filter(is_main=True).update(is_main=False)

    return {"choques": choques, "movidos": mover(movibles, conservado)}


def mover_perfiles(conservado: RudiUser, absorbido: RudiUser) -> dict:
    movidos: list[str] = []
    choques: list[str] = []

    for perfil in PERFILES:
        propio: DatabaseModel | None = perfil.objects.filter(user=absorbido).first()

        if propio is None:
            continue

        if perfil.objects.filter(user=conservado).exists():
            choques.append(str(propio.pk))
            continue

        try:
            with atomic():
                perfil.objects.filter(pk=propio.pk).update(user=conservado)
        except IntegrityError:
            choques.append(str(propio.pk))
            continue

        movidos.append(str(propio.pk))

    return {"choques": choques, "movidos": movidos}


def mover_sin_repetir(
    model: type[DatabaseModel],
    conservado: RudiUser,
    absorbido: RudiUser,
    claves: Sequence[str],
) -> dict:
    propios: QuerySet = model.objects.filter(user=absorbido)
    ocupados: Q = Q()

    for fila in model.objects.filter(user=conservado).values(*claves):
        ocupados |= Q(**fila)

    choques: QuerySet = propios.filter(ocupados) if ocupados else propios.none()

    return {
        "choques": ids(choques),
        "movidos": mover(propios.exclude(pk__in=choques.values("pk")), conservado),
    }


########################################################################################


@atomic
def fusionar(
    *,
    absorbido_id: UUID,
    conservado_id: UUID,
    cuenta: ApiUser,
    motivo: str,
    qs: QuerySet,
) -> FusionUsuario:
    if not puede(cuenta, "rudiauth.merge_rudiuser"):
        raise ForbiddenError

    if absorbido_id == conservado_id:
        raise ConflictError(detail="Una persona no se fusiona consigo misma.")

    personas: dict = {
        p.pk: p
        for p in RudiUser.objects.select_for_update().filter(
            pk__in=(absorbido_id, conservado_id)
        )
    }

    if len(personas) != 2:  # ruff: ignore[magic-value-comparison]
        raise NotFoundError(
            field_errors={
                "absorbido_id": str(absorbido_id),
                "conservado_id": str(conservado_id),
            },
        )

    absorbido: RudiUser = personas[absorbido_id]
    conservado: RudiUser = personas[conservado_id]

    if RudiUser.objects.filter(
        fusionado_en__isnull=False,
        pk__in=(absorbido_id, conservado_id),
    ).exists():
        raise ConflictError(detail="Una de las personas ya fue fusionada.")

    set_actor(ActorTypes.ADMIN)
    set_immediate_constraints()

    detalle: dict = {
        "anulados": {
            "participacion": resolver_participaciones(conservado, absorbido),
            "inscripcion": resolver_inscripciones(conservado, absorbido),
        },
        "retirados": retirar_repetidos(conservado, absorbido),
    }

    set_actor(ActorTypes.ADMIN)

    with ignore(*SOLO_LECTURA):
        detalle["identificador"] = mover_identificadores(conservado, absorbido)
        detalle["perfil"] = mover_perfiles(conservado, absorbido)
        detalle["inscripcion"] = mover(
            Inscripcion.objects.filter(user=absorbido),
            conservado,
        )
        detalle["participacion"] = mover(
            Participacion.objects.filter(user=absorbido),
            conservado,
        )
        detalle["movimiento_punto"] = mover(
            MovimientoPunto.objects.filter(user=absorbido),
            conservado,
        )
        detalle["equipo_miembro"] = mover(
            EquipoMiembro.objects.filter(user=absorbido),
            conservado,
        )
        detalle["equipo_fase_integrante"] = mover_sin_repetir(
            EquipoFaseIntegrante,
            conservado,
            absorbido,
            ("equipo_fase_id",),
        )
        detalle["entrega"] = mover_sin_repetir(
            Entrega,
            conservado,
            absorbido,
            ("equipo_fase_id", "entregable_id"),
        )
        detalle["actividad_responsable"] = mover(
            ActividadResponsable.objects.filter(user=absorbido),
            conservado,
        )
        detalle["propuesta_integrante"] = mover(
            PropuestaIntegrante.objects.filter(user=absorbido),
            conservado,
        )
        detalle["equipo_creado"] = mover(
            Equipo.objects.filter(creado_por=absorbido),
            conservado,
            campo="creado_por",
        )

    RudiUser.objects.filter(pk=absorbido.pk).update(
        estado=EstadoRudiUser.objects.get(codigo="fusionada"),
        fusionado_en=conservado,
    )

    par: PosibleDuplicado | None = PosibleDuplicado.objects.filter(
        user_a_id=min(absorbido_id, conservado_id),
        user_b_id=max(absorbido_id, conservado_id),
    ).first()

    PosibleDuplicado.objects.filter(
        Q(user_a=absorbido) | Q(user_b=absorbido),
        estado=DuplicadoEstadoTypes.PENDIENTE,
    ).update(
        decidido_at=now(),
        decidido_por=cuenta,
        estado=DuplicadoEstadoTypes.FUSIONADOS,
        motivo=motivo,
    )

    fusion: FusionUsuario = FusionUsuario.objects.create(
        absorbido=absorbido,
        conservado=conservado,
        detalle=detalle,
        ejecutada_por=cuenta,
        motivo=motivo,
        posible_duplicado=par,
    )

    return qs.get(pk=fusion.pk)


def ensayar(**kwargs: object) -> None:
    fusion: FusionUsuario = fusionar(**kwargs)

    raise Previsualizacion(fusion.detalle)  # ty: ignore[invalid-argument-type]


def previsualizar_fusion(**kwargs: object) -> dict:
    try:
        with atomic():
            ensayar(**kwargs)
    except Previsualizacion as p:
        return p.detalle

    return {}
