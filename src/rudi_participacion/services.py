from datetime import timedelta
from secrets import choice
from string import ascii_uppercase, digits
from typing import TYPE_CHECKING, Final, override

from asgiref.sync import sync_to_async
from django.db import IntegrityError
from django.db.models import Max
from django.db.transaction import atomic
from django.utils.dateparse import parse_duration
from django.utils.timezone import now

from api_core.services.operations import ForeignKeyCreateOperation
from api_exceptions.enums import RequestScopes
from api_exceptions.errors import ConflictError, ForbiddenError, NotFoundError
from rudi_actividades.models import Actividad, ActividadFase
from rudi_auth.services.persona import persona_de, puede
from rudi_catalogos.models import Parametro
from rudi_estados.enums import ActorTypes, InputSourceTypes
from rudi_estados.services.actor import set_actor
from rudi_estados.services.catalogo import initial_estado_id, resolve_estado_id
from rudi_estados.services.transicion import transicionar
from rudi_participacion.enums import EntregaEstadoTypes, EntregaOrigenTypes
from rudi_participacion.models import (
    AsignacionMentor,
    Entrega,
    EntregaVersion,
    Equipo,
    EquipoFase,
    EquipoFaseIntegrante,
    EquipoMiembro,
    Inscripcion,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import date
    from uuid import UUID

    from django.db.models import QuerySet

    from api_auth.models import ApiUser
    from api_core.schemas.base import DTO
    from api_utils.types import DatabaseModel
    from rudi_auth.models import RudiUser

########################################################################################

CODIGO_UNION: Final[str] = ascii_uppercase + digits

INTENTOS_CODIGO: Final[int] = 5

PLAZO_MENTORIA: Final[timedelta] = timedelta(days=7)

########################################################################################
# inscripción


@atomic
def inscribir(  # ruff: ignore[too-many-arguments]
    *,
    actividad_id: UUID,
    creada_por: ApiUser | None,
    is_excepcion_cupo: bool = False,
    origen: InputSourceTypes,
    persona_id: UUID,
    qs: QuerySet,
) -> Inscripcion:
    """
    File an inscription, into the waiting list when the quota is full.

    The activity row is locked first, so two people competing for its last
    seat queue here instead of both reading a free seat; the quota itself is
    still the database's `chk_actividad_cupo_coherente`, this only decides
    whether the newcomer waits.

    Returns:
        The new inscription, read back through *qs*.

    """

    actividad: Actividad | None = (
        Actividad.objects.select_for_update().filter(pk=actividad_id).first()
    )

    if actividad is None:
        raise NotFoundError(field_errors={"actividad": str(actividad_id)}).scoped(
            RequestScopes.BODY,
        )

    lleno: bool = (
        actividad.cupo is not None and actividad.inscritos_activos >= actividad.cupo
    )

    datos: dict = {
        "actividad_id": actividad_id,
        "creada_por": creada_por,
        "is_excepcion_cupo": is_excepcion_cupo,
        "origen": origen,
        "user_id": persona_id,
    }

    if lleno and not is_excepcion_cupo and actividad.admite_lista_espera:
        ultima: int | None = Inscripcion.objects.filter(
            actividad_id=actividad_id,
        ).aggregate(ultima=Max("posicion_espera"))["ultima"]

        datos |= {
            "estado_id": resolve_estado_id("inscripcion", "en_espera"),
            "posicion_espera": (ultima or 0) + 1,
        }
    else:
        datos["estado_id"] = initial_estado_id("inscripcion", origen)

    return qs.get(pk=Inscripcion.objects.create(**datos).pk)


def cerrar_inscripcion(  # ruff: ignore[too-many-arguments]
    *,
    codigo: str,
    cuenta: ApiUser,
    inscripcion_id: UUID,
    motivo_descripcion: str,
    motivo_id: UUID,
    qs: QuerySet,
) -> Inscripcion:
    """
    Cancel or reject an inscription; its holder may cancel their own.

    Returns:
        The closed inscription.

    Raises:
        ForbiddenError: The account neither holds it nor manages inscriptions.

    """

    propia: bool = Inscripcion.objects.filter(
        pk=inscripcion_id,
        user__user=cuenta,
    ).exists()

    if not propia and not puede(cuenta, "rudiparticipacion.change_inscripcion"):
        raise ForbiddenError

    return transicionar(
        actor=(ActorTypes.USER if propia else ActorTypes.ADMIN),
        cerrada_at=now(),
        codigo=codigo,
        entidad="inscripcion",
        motivo_descripcion=motivo_descripcion,
        motivo_id=motivo_id,
        pk=inscripcion_id,
        posicion_espera=None,
        qs=qs,
    )


########################################################################################
# participación


class ParticipacionCreateOperation[Get: DTO, Post: DTO](
    ForeignKeyCreateOperation[Get, Post],
):
    """
    A participation starts in the initial state; its year comes from the activity.
    """

    __slots__ = ()

    @override
    async def execute(self, data: dict) -> DatabaseModel:
        estado_id: UUID = await sync_to_async(func=initial_estado_id)("participacion")

        # `trg_participacion_snapshot` overwrites the year from the activity
        return await super().execute(data | {"anio": None, "estado_id": estado_id})


########################################################################################
# equipos


def nuevo_codigo_union() -> str:
    return "".join(choice(CODIGO_UNION) for _ in range(8))


@atomic
def crear_equipo(
    *,
    actividad_id: UUID,
    cuenta: ApiUser,
    nombre: str,
    qs: QuerySet,
) -> Equipo:
    persona: RudiUser | None = getattr(cuenta, "rudi", None)

    set_actor(actor_equipo(cuenta))

    equipo: Equipo = Equipo.objects.create(
        actividad_id=actividad_id,
        codigo_union=nuevo_codigo_union(),
        creado_por=persona,
        nombre=nombre,
    )

    if persona is not None:
        EquipoMiembro.objects.create(equipo=equipo, is_lider=True, user=persona)

    return qs.get(pk=equipo.pk)


@atomic
def unirse_a_equipo(*, codigo_union: str, cuenta: ApiUser, qs: QuerySet) -> Equipo:
    equipo: Equipo | None = Equipo.objects.filter(codigo_union=codigo_union).first()

    if equipo is None:
        raise NotFoundError(field_errors={"codigo_union": codigo_union}).scoped(
            RequestScopes.BODY,
        )

    persona: RudiUser = persona_de(cuenta)

    set_actor(ActorTypes.USER)

    EquipoMiembro.objects.create(equipo=equipo, user=persona)

    return qs.get(pk=equipo.pk)


def actor_equipo(cuenta: ApiUser) -> ActorTypes:
    if puede(cuenta, "rudiparticipacion.change_equipomiembro"):
        return ActorTypes.ADMIN

    return ActorTypes.USER


def miembro_vivo(equipo_id: UUID, user_id: UUID) -> EquipoMiembro:
    miembro: EquipoMiembro | None = EquipoMiembro.objects.filter(
        equipo_id=equipo_id,
        retirado_at__isnull=True,
        user_id=user_id,
    ).first()

    if miembro is None:
        raise no_encontrado("user_id", user_id)

    return miembro


def gestionar_equipo(cuenta: ApiUser, equipo_id: UUID) -> None:
    if not Equipo.objects.filter(pk=equipo_id).exists():
        raise no_encontrado("equipo_id", equipo_id)

    actor: ActorTypes = actor_equipo(cuenta)

    if (
        actor == ActorTypes.USER
        and not EquipoMiembro.objects.filter(
            equipo_id=equipo_id,
            is_lider=True,
            retirado_at__isnull=True,
            user=persona_de(cuenta),
        ).exists()
    ):
        raise ForbiddenError(detail="Solo el líder del equipo puede hacer esto.")

    set_actor(actor)


@atomic
def retirar_miembro(
    *,
    cuenta: ApiUser,
    equipo_id: UUID,
    qs: QuerySet,
    user_id: UUID,
) -> EquipoMiembro:
    gestionar_equipo(cuenta, equipo_id)

    miembro: EquipoMiembro = miembro_vivo(equipo_id, user_id)

    if miembro.is_lider:
        raise ConflictError(
            detail="El líder no se retira; primero transfiere el liderazgo.",
        )

    miembro.retirado_at = now()
    miembro.save(update_fields=["retirado_at"])

    return qs.get(pk=miembro.pk)


@atomic
def salir_del_equipo(
    *,
    cuenta: ApiUser,
    equipo_id: UUID,
    qs: QuerySet,
) -> EquipoMiembro:
    miembro: EquipoMiembro = miembro_vivo(equipo_id, persona_de(cuenta).pk)

    if (
        miembro.is_lider
        and EquipoMiembro.objects
        .filter(equipo_id=equipo_id, retirado_at__isnull=True)
        .exclude(pk=miembro.pk)
        .exists()
    ):
        raise ConflictError(
            detail="El líder no sale de un equipo con miembros; primero transfiere "
            "el liderazgo.",
        )

    set_actor(ActorTypes.USER)

    miembro.retirado_at = now()
    miembro.save(update_fields=["retirado_at"])

    return qs.get(pk=miembro.pk)


@atomic
def transferir_liderazgo(
    *,
    cuenta: ApiUser,
    equipo_id: UUID,
    qs: QuerySet,
    user_id: UUID,
) -> EquipoMiembro:
    gestionar_equipo(cuenta, equipo_id)

    nuevo: EquipoMiembro = miembro_vivo(equipo_id, user_id)

    EquipoMiembro.objects.filter(
        equipo_id=equipo_id,
        is_lider=True,
        retirado_at__isnull=True,
    ).exclude(pk=nuevo.pk).update(is_lider=False)

    EquipoMiembro.objects.filter(pk=nuevo.pk).update(is_lider=True)

    return qs.get(pk=nuevo.pk)


@atomic
def editar_equipo(
    *,
    cuenta: ApiUser,
    equipo_id: UUID,
    nombre: str,
    qs: QuerySet,
) -> Equipo:
    gestionar_equipo(cuenta, equipo_id)

    Equipo.objects.filter(pk=equipo_id).update(nombre=nombre)

    return qs.get(pk=equipo_id)


@atomic
def regenerar_codigo(*, cuenta: ApiUser, equipo_id: UUID, qs: QuerySet) -> Equipo:
    gestionar_equipo(cuenta, equipo_id)

    for _ in range(INTENTOS_CODIGO):
        try:
            with atomic():
                Equipo.objects.filter(pk=equipo_id).update(
                    codigo_union=nuevo_codigo_union(),
                )
        except IntegrityError:
            continue

        return qs.get(pk=equipo_id)

    raise ConflictError(detail="No se pudo generar un código de unión libre.")


########################################################################################
# asignación de mentores


class AsignacionMentorCreateOperation[Get: DTO, Post: DTO](
    ForeignKeyCreateOperation[Get, Post],
):
    __slots__ = ()

    @override
    async def execute(self, data: dict) -> DatabaseModel:
        estado_id: UUID = await sync_to_async(func=initial_estado_id)(
            "asignacion_mentor",
        )

        return await super().execute(data | {"estado_id": estado_id})


def responder_mentoria(
    *,
    asignacion_id: UUID,
    codigo: str,
    cuenta: ApiUser,
    qs: QuerySet,
    **cambios: object,
) -> AsignacionMentor:
    """
    Move a mentoring assignment; the mentor answers their own proposals.

    Returns:
        The moved assignment.

    Raises:
        ForbiddenError: The account is neither its mentor nor manages them.

    """

    propia: bool = AsignacionMentor.objects.filter(
        mentor__user__user=cuenta,
        pk=asignacion_id,
    ).exists()

    if not propia and not puede(cuenta, "rudiparticipacion.change_asignacionmentor"):
        raise ForbiddenError

    return transicionar(
        actor=(ActorTypes.USER if propia else ActorTypes.ADMIN),
        codigo=codigo,
        entidad="asignacion_mentor",
        pk=asignacion_id,
        qs=qs,
        **cambios,
    )


def vencer_propuestas_mentoria() -> int:
    """
    Expire mentoring proposals nobody answered in time (procesos.md).

    The deadline is `vigencia.propuesta_mentoria` (seven days if unset). A
    proposal is never confirmed by silence: it expires.

    Returns:
        How many proposals expired.

    """

    valor: object = (
        Parametro.objects
        .filter(codigo="vigencia.propuesta_mentoria", is_active=True)
        .values_list("valor", flat=True)
        .first()
    )

    plazo: timedelta = (
        parse_duration(valor) if isinstance(valor, str) else None
    ) or PLAZO_MENTORIA

    vencidas: int = 0

    for pk in AsignacionMentor.objects.filter(
        estado__initial=True,
        finalizada_at__isnull=True,
        propuesta_at__lt=(now() - plazo),
        respondida_at__isnull=True,
    ).values_list("pk", flat=True):
        try:
            transicionar(
                actor=ActorTypes.SYS,
                codigo="vencida",
                entidad="asignacion_mentor",
                pk=pk,
                qs=AsignacionMentor.objects.all(),
            )
        except IntegrityError:
            continue

        vencidas += 1

    return vencidas


########################################################################################
# fases


def siguiente_fase(actividad_id: UUID, orden: int | None) -> ActividadFase | None:
    fases = ActividadFase.objects.filter(actividad_id=actividad_id, is_active=True)

    if orden is not None:
        fases = fases.filter(orden__gt=orden)

    return fases.order_by("orden").first()


def no_encontrado(campo: str, valor: object) -> NotFoundError:
    return NotFoundError(field_errors={campo: str(valor)}).scoped(RequestScopes.BODY)


@atomic
def seleccionar_equipo(*, equipo_id: UUID, qs: QuerySet) -> EquipoFase:
    equipo: Equipo | None = Equipo.objects.filter(pk=equipo_id).first()

    if equipo is None:
        raise no_encontrado("equipo_id", equipo_id)

    fase: ActividadFase | None = siguiente_fase(equipo.actividad_id, None)  # ty: ignore[unresolved-attribute]

    if fase is None:
        raise no_encontrado("equipo_id", equipo_id)

    nueva: EquipoFase = EquipoFase.objects.create(
        equipo=equipo,
        estado_id=initial_estado_id("equipo_fase"),
        fase=fase,
    )

    return qs.get(pk=nueva.pk)


def mover_fase(
    *,
    codigo: str,
    equipo_fase_id: UUID,
    qs: QuerySet,
    **cambios: object,
) -> EquipoFase:
    return transicionar(
        actor=ActorTypes.ADMIN,
        codigo=codigo,
        entidad="equipo_fase",
        pk=equipo_fase_id,
        qs=qs,
        **cambios,
    )


@atomic
def solicitar_completar(
    *,
    equipo_fase_id: UUID,
    observacion: str,
    plazo: date,
    qs: QuerySet,
) -> EquipoFase:
    actual: EquipoFase | None = (
        EquipoFase.objects.select_related("estado").filter(pk=equipo_fase_id).first()
    )

    if actual is None:
        raise no_encontrado("equipo_fase_id", equipo_fase_id)

    if actual.estado.codigo == "revision_manual":  # ty: ignore[unresolved-attribute]
        return mover_fase(
            codigo="en_curso",
            equipo_fase_id=equipo_fase_id,
            observacion=observacion,
            plazo=plazo,
            qs=qs,
        )

    EquipoFase.objects.filter(pk=equipo_fase_id).update(
        observacion=observacion,
        plazo=plazo,
    )

    return qs.get(pk=equipo_fase_id)


@atomic
def no_continua(
    *,
    cuenta: ApiUser,
    equipo_fase_id: UUID,
    motivo_descripcion: str,
    motivo_id: UUID,
    qs: QuerySet,
) -> EquipoFase:
    cerrada: EquipoFase = mover_fase(
        codigo="no_continua",
        decidida_at=now(),
        decidida_por=cuenta,
        equipo_fase_id=equipo_fase_id,
        motivo_descripcion=motivo_descripcion,
        motivo_id=motivo_id,
        qs=qs,
    )

    Equipo.objects.filter(pk=cerrada.equipo_id, congelado_at__isnull=True).update(  # ty: ignore[unresolved-attribute]
        congelado_at=now(),
    )

    for asignacion in AsignacionMentor.objects.filter(
        equipo_id=cerrada.equipo_id,  # ty: ignore[unresolved-attribute]
        estado__terminal=False,
    ).values_list("pk", flat=True):
        transicionar(
            actor=ActorTypes.ADMIN,
            codigo="finalizada",
            entidad="asignacion_mentor",
            pk=asignacion,
            qs=AsignacionMentor.objects.all(),
        )

    return qs.get(pk=cerrada.pk)


@atomic
def decidir_fase(  # ruff: ignore[too-many-arguments]
    *,
    condiciones: str = "",
    condiciones_vencen: date | None = None,
    cuenta: ApiUser,
    dispensadas: Sequence[UUID] = (),
    equipo_fase_id: UUID,
    excepcion: bool,
    integrantes: Sequence[tuple[UUID, bool]],
    motivo_descripcion: str = "",
    motivo_id: UUID | None = None,
    observacion: str,
    qs: QuerySet,
) -> EquipoFase:
    actual: EquipoFase | None = (
        EquipoFase.objects.select_related("fase").filter(pk=equipo_fase_id).first()
    )

    if actual is None:
        raise no_encontrado("equipo_fase_id", equipo_fase_id)

    EquipoFaseIntegrante.objects.bulk_create(
        EquipoFaseIntegrante(equipo_fase=actual, participo=participo, user_id=user_id)
        for user_id, participo in integrantes
    )

    if excepcion:
        Entrega.objects.filter(
            dispensada_at__isnull=True,
            equipo_fase=actual,
            pk__in=dispensadas,
        ).update(dispensada_at=now())

    cambios: dict = {
        "decidida_at": now(),
        "decidida_por": cuenta,
        "observacion": observacion,
    }

    if excepcion:
        cambios |= {
            "condiciones": condiciones,
            "condiciones_vencen": condiciones_vencen,
            "motivo_descripcion": motivo_descripcion,
            "motivo_id": motivo_id,
        }

    aprobada: EquipoFase = mover_fase(
        codigo=("aprobada_excepcion" if excepcion else "aprobada"),
        equipo_fase_id=equipo_fase_id,
        qs=qs,
        **cambios,
    )

    siguiente: ActividadFase | None = siguiente_fase(
        actual.fase.actividad_id,  # ty: ignore[unresolved-attribute]
        actual.fase.orden,  # ty: ignore[unresolved-attribute]
    )

    if siguiente is not None:
        EquipoFase.objects.create(
            equipo_id=actual.equipo_id,  # ty: ignore[unresolved-attribute]
            estado_id=initial_estado_id("equipo_fase"),
            fase=siguiente,
        )

    return aprobada


def observar_fase(
    *,
    cuenta: ApiUser,
    equipo_fase_id: UUID,
    observacion: str,
    qs: QuerySet,
) -> EquipoFase:
    if not es_mentor_de(cuenta, equipo_fase_id) and not puede(
        cuenta,
        "rudiparticipacion.change_equipofase",
    ):
        raise ForbiddenError

    if not EquipoFase.objects.filter(pk=equipo_fase_id).update(
        mentor_observo_at=now(),
        observacion_mentor=observacion,
    ):
        raise no_encontrado("equipo_fase_id", equipo_fase_id)

    return qs.get(pk=equipo_fase_id)


########################################################################################
# entregas


def es_mentor_de(cuenta: ApiUser, equipo_fase_id: UUID) -> bool:
    return AsignacionMentor.objects.filter(
        equipo__fases__pk=equipo_fase_id,
        estado__vigente=True,
        mentor__user__user=cuenta,
    ).exists()


def es_responsable_de(cuenta: ApiUser, entrega: Entrega) -> bool:
    miembros = EquipoMiembro.objects.filter(
        equipo_id=entrega.equipo_fase.equipo_id,  # ty: ignore[unresolved-attribute]
        retirado_at__isnull=True,
        user__user=cuenta,
    )

    if entrega.user_id is not None:  # ty: ignore[unresolved-attribute]
        miembros = miembros.filter(user_id=entrega.user_id)  # ty: ignore[unresolved-attribute]

    return miembros.exists()


@atomic
def registrar_version(  # ruff: ignore[too-many-arguments]
    *,
    cuenta: ApiUser,
    enlace: str,
    entrega_id: UUID,
    fecha_recepcion: date | None = None,
    observacion: str = "",
    origen: EntregaOrigenTypes,
    propia: bool,
    qs: QuerySet,
) -> Entrega:
    entrega: Entrega | None = (
        Entrega.objects.select_related("equipo_fase").filter(pk=entrega_id).first()
    )

    if entrega is None:
        raise no_encontrado("entrega_id", entrega_id)

    if propia and not es_responsable_de(cuenta, entrega):
        raise ForbiddenError

    EntregaVersion.objects.create(
        enlace=enlace,
        entrega=entrega,
        fecha_recepcion=(fecha_recepcion or now().date()),
        observacion=observacion,
        origen=(EntregaOrigenTypes.AUTOSERVICIO if propia else origen),
        registrada_por=cuenta,
    )

    return qs.get(pk=entrega_id)


def ultima_version(entrega_id: UUID) -> EntregaVersion:
    version: EntregaVersion | None = (
        EntregaVersion.objects
        .select_related("entrega__equipo_fase")
        .filter(entrega_id=entrega_id)
        .order_by("-numero")
        .first()
    )

    if version is None:
        raise no_encontrado("entrega_id", entrega_id)

    return version


@atomic
def revisar_version(
    *,
    cuenta: ApiUser,
    entrega_id: UUID,
    observacion: str,
    qs: QuerySet,
    revision: str,
) -> Entrega:
    version: EntregaVersion = ultima_version(entrega_id)

    EntregaVersion.objects.filter(pk=version.pk).update(
        observacion_revision=observacion,
        revisada_at=now(),
        revisada_por=cuenta,
        revision=revision,
    )

    return qs.get(pk=entrega_id)


@atomic
def observar_version(
    *,
    cuenta: ApiUser,
    entrega_id: UUID,
    observacion: str,
    qs: QuerySet,
) -> Entrega:
    version: EntregaVersion = ultima_version(entrega_id)

    if not es_mentor_de(cuenta, version.entrega.equipo_fase_id) and not puede(  # ty: ignore[unresolved-attribute]
        cuenta,
        "rudiparticipacion.change_entregaversion",
    ):
        raise ForbiddenError

    EntregaVersion.objects.filter(pk=version.pk).update(observacion_mentor=observacion)

    return qs.get(pk=entrega_id)


def marcar_no_aplica(*, entrega_id: UUID, justificacion: str, qs: QuerySet) -> Entrega:
    if not Entrega.objects.filter(pk=entrega_id).update(
        estado=EntregaEstadoTypes.NO_APLICA,
        justificacion=justificacion,
    ):
        raise no_encontrado("entrega_id", entrega_id)

    return qs.get(pk=entrega_id)
