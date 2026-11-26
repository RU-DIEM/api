from collections.abc import Sequence
from http import HTTPMethod, HTTPStatus
from typing import ClassVar, override

from django.db.models import QuerySet
from django.utils.timezone import now
from dmr import Body, modify

from api_auth.services.permissions import T_CHANGE_PERM
from api_core.controllers.mixins import OpenReadMixin
from api_core.controllers.models import (
    ModelController,
    ModelListAllController,
    ModelListController,
    ModelReadOnlyDetailController,
    ModelReadOnlyListController,
    ModelReadUpdateDetailController,
    ScopedDetailController,
    ScopedListController,
    ScopedReadOnlyListController,
)
from api_core.controllers.serializers import CustomPydanticFastSerializer
from api_core.controllers.throttles import STRICT_THROTTLES
from api_core.schemas.factories import build_scoped_path
from api_core.schemas.pagination import Paginated
from api_core.services.mappers import instance_mapper
from api_core.services.operations import (
    CreateOperation,
    ForeignKeyUpdateOperation,
    UpdateOperation,
)
from rudi_auth.controllers.me import SelfScopedMixin
from rudi_auth.services.persona import persona_de
from rudi_core.services import ejecutar
from rudi_estados.enums import ActorTypes, InputSourceTypes
from rudi_estados.services.transicion import transicionar
from rudi_participacion.enums import EntregaOrigenTypes
from rudi_participacion.filtersets import (
    AsignacionMentorFilterSet,
    EntregaFilterSet,
    EquipoFaseFilterSet,
    EquipoFilterSet,
    EquipoMiembroFilterSet,
    InscripcionFilterSet,
    ParticipacionFilterSet,
    ReconocimientoFilterSet,
)
from rudi_participacion.models import (
    AsignacionMentor,
    Entrega,
    Equipo,
    EquipoFase,
    EquipoMiembro,
    Inscripcion,
    Participacion,
    Reconocimiento,
)
from rudi_participacion.schemas import (
    AsignacionAccionPost,
    AsignacionCierrePost,
    AsignacionFinalizarPost,
    AsignacionMentorFilterQuery,
    AsignacionMentorGet,
    AsignacionMentorPatch,
    AsignacionMentorPost,
    AsignacionMentorPut,
    DecidirFasePost,
    EditarEquipoPost,
    EntregaFilterQuery,
    EntregaGet,
    EquipoAccionPost,
    EquipoCodigoGet,
    EquipoFaseAccionPost,
    EquipoFaseFilterQuery,
    EquipoFaseGet,
    EquipoFaseMotivoPost,
    EquipoFilterAllQuery,
    EquipoFilterQuery,
    EquipoGet,
    EquipoMiembroFilterQuery,
    EquipoMiembroGet,
    EquipoMiembroPatch,
    EquipoMiembroPost,
    EquipoMiembroPut,
    EquipoPatch,
    EquipoPost,
    EquipoPut,
    InscribirmePost,
    InscripcionAccionPost,
    InscripcionCierrePost,
    InscripcionFilterQuery,
    InscripcionGet,
    InscripcionPost,
    MiEntregaPost,
    MiembroAccionPost,
    NoAplicaEntregaPost,
    ObservarEntregaPost,
    ObservarFasePost,
    ParticipacionAnularPost,
    ParticipacionFilterQuery,
    ParticipacionGet,
    ParticipacionPatch,
    ParticipacionPost,
    ParticipacionPut,
    ParticipacionValidarPost,
    PausarFasePost,
    ReconocimientoFilterQuery,
    ReconocimientoGet,
    ReconocimientoPatch,
    ReconocimientoPost,
    ReconocimientoPut,
    RegistrarEntregaPost,
    RevisarEntregaPost,
    SolicitarCompletarPost,
    UnirmeEquipoPost,
)
from rudi_participacion.services import (
    AsignacionMentorCreateOperation,
    ParticipacionCreateOperation,
    cerrar_inscripcion,
    crear_equipo,
    decidir_fase,
    editar_equipo,
    inscribir,
    marcar_no_aplica,
    mover_fase,
    no_continua,
    observar_fase,
    observar_version,
    regenerar_codigo,
    registrar_version,
    responder_mentoria,
    retirar_miembro,
    revisar_version,
    salir_del_equipo,
    seleccionar_equipo,
    solicitar_completar,
    transferir_liderazgo,
    unirse_a_equipo,
)

########################################################################################

ADMIN_PERMISSIONS: dict[HTTPMethod, Sequence[str]] = {HTTPMethod.POST: (T_CHANGE_PERM,)}

# the service checks ownership: a participant acts on their own rows only
OPEN_PERMISSIONS: dict[HTTPMethod, Sequence[str]] = {HTTPMethod.POST: ()}

########################################################################################
# inscripción


class InscripcionDetailController(
    ModelReadOnlyDetailController[
        CustomPydanticFastSerializer,
        Inscripcion,
        InscripcionGet,
    ],
):
    pass


class InscripcionListController(
    ModelListController[
        CustomPydanticFastSerializer,
        Inscripcion,
        InscripcionFilterSet,
        InscripcionFilterQuery,
        InscripcionGet,
        InscripcionPost,
        Paginated[InscripcionGet],
    ],
):
    async def post(self, parsed_body: Body[InscripcionPost]) -> InscripcionGet:
        inscripcion: Inscripcion = await ejecutar(
            inscribir,
            actividad_id=parsed_body.actividad,
            creada_por=self.request.user,
            is_excepcion_cupo=parsed_body.is_excepcion_cupo,
            origen=InputSourceTypes.MODERN,
            persona_id=parsed_body.user,
            qs=self.qs,
        )

        return self.mapper(inscripcion, self.schema)


class MisInscripcionesController(
    SelfScopedMixin,
    ModelReadOnlyListController[
        CustomPydanticFastSerializer,
        Inscripcion,
        InscripcionFilterSet,
        InscripcionFilterQuery,
        InscripcionGet,
        Paginated[InscripcionGet],
    ],
):
    namespace = "mis"

    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {HTTPMethod.GET: ()}

    self_field: ClassVar[str] = "user__user"


class InscribirmeController(
    ModelController[CustomPydanticFastSerializer, Inscripcion, InscripcionGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    async def post(self, parsed_body: Body[InscribirmePost]) -> InscripcionGet:
        persona = await ejecutar(persona_de, cuenta=self.request.user)

        inscripcion: Inscripcion = await ejecutar(
            inscribir,
            actividad_id=parsed_body.actividad_id,
            creada_por=None,
            origen=InputSourceTypes.SELF,
            persona_id=persona.pk,
            qs=self.qs,
        )

        return self.mapper(inscripcion, self.schema)


class ConfirmarInscripcionController(
    ModelController[CustomPydanticFastSerializer, Inscripcion, InscripcionGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = ADMIN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[InscripcionAccionPost]) -> InscripcionGet:
        inscripcion: Inscripcion = await ejecutar(
            transicionar,
            actor=ActorTypes.ADMIN,
            codigo="confirmada",
            confirmada_at=now(),
            entidad="inscripcion",
            pk=parsed_body.inscripcion_id,
            qs=self.qs,
        )

        return self.mapper(inscripcion, self.schema)


class RechazarInscripcionController(
    ModelController[CustomPydanticFastSerializer, Inscripcion, InscripcionGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = ADMIN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[InscripcionCierrePost]) -> InscripcionGet:
        inscripcion: Inscripcion = await ejecutar(
            cerrar_inscripcion,
            codigo="rechazada",
            cuenta=self.request.user,
            inscripcion_id=parsed_body.inscripcion_id,
            motivo_descripcion=parsed_body.motivo_descripcion,
            motivo_id=parsed_body.motivo_id,
            qs=self.qs,
        )

        return self.mapper(inscripcion, self.schema)


class CancelarInscripcionController(
    ModelController[CustomPydanticFastSerializer, Inscripcion, InscripcionGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[InscripcionCierrePost]) -> InscripcionGet:
        inscripcion: Inscripcion = await ejecutar(
            cerrar_inscripcion,
            codigo="cancelada",
            cuenta=self.request.user,
            inscripcion_id=parsed_body.inscripcion_id,
            motivo_descripcion=parsed_body.motivo_descripcion,
            motivo_id=parsed_body.motivo_id,
            qs=self.qs,
        )

        return self.mapper(inscripcion, self.schema)


########################################################################################
# participación


class ParticipacionDetailController(
    ModelReadUpdateDetailController[
        CustomPydanticFastSerializer,
        Participacion,
        ParticipacionGet,
        ParticipacionPut,
        ParticipacionPatch,
    ],
):
    update_operation: ClassVar[type[UpdateOperation]] = ForeignKeyUpdateOperation


class ParticipacionListController(
    ModelListController[
        CustomPydanticFastSerializer,
        Participacion,
        ParticipacionFilterSet,
        ParticipacionFilterQuery,
        ParticipacionGet,
        ParticipacionPost,
        Paginated[ParticipacionGet],
    ],
):
    create_operation: ClassVar[type[CreateOperation]] = ParticipacionCreateOperation


class MisParticipacionesController(
    SelfScopedMixin,
    ModelReadOnlyListController[
        CustomPydanticFastSerializer,
        Participacion,
        ParticipacionFilterSet,
        ParticipacionFilterQuery,
        ParticipacionGet,
        Paginated[ParticipacionGet],
    ],
):
    namespace = "mis"

    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {HTTPMethod.GET: ()}

    self_field: ClassVar[str] = "user__user"


class ValidarParticipacionController(
    ModelController[CustomPydanticFastSerializer, Participacion, ParticipacionGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = ADMIN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(
        self,
        parsed_body: Body[ParticipacionValidarPost],
    ) -> ParticipacionGet:
        # the points are `trg_participacion_otorgar_puntos`' job
        participacion: Participacion = await ejecutar(
            transicionar,
            actor=ActorTypes.ADMIN,
            campo="desenlace",
            codigo=parsed_body.desenlace,
            entidad="participacion",
            pk=parsed_body.participacion_id,
            qs=self.qs,
            validada_at=now(),
            validada_por_id=self.request.user.pk,
        )

        return self.mapper(participacion, self.schema)


class AnularParticipacionController(
    ModelController[CustomPydanticFastSerializer, Participacion, ParticipacionGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = ADMIN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(
        self,
        parsed_body: Body[ParticipacionAnularPost],
    ) -> ParticipacionGet:
        # reverting points and annulling certificates are the triggers' job
        participacion: Participacion = await ejecutar(
            transicionar,
            actor=ActorTypes.ADMIN,
            anulada_at=now(),
            codigo="anulada",
            entidad="participacion",
            motivo_descripcion=parsed_body.motivo_descripcion,
            motivo_id=parsed_body.motivo_id,
            pk=parsed_body.participacion_id,
            qs=self.qs,
        )

        return self.mapper(participacion, self.schema)


class ReconocimientoDetailController(
    ScopedDetailController[
        CustomPydanticFastSerializer,
        Reconocimiento,
        ReconocimientoGet,
        ReconocimientoPut,
        ReconocimientoPatch,
        build_scoped_path(Reconocimiento, "participacion"),  # ty: ignore[invalid-type-form]
    ],
):
    parent_field: ClassVar[str] = "participacion"


class ReconocimientoListController(
    ScopedListController[
        CustomPydanticFastSerializer,
        Reconocimiento,
        ReconocimientoFilterSet,
        ReconocimientoFilterQuery,
        ReconocimientoGet,
        ReconocimientoPost,
        Paginated[ReconocimientoGet],
    ],
):
    parent_field: ClassVar[str] = "participacion"


########################################################################################
# equipos


class EquipoDetailController(
    OpenReadMixin,
    ModelReadUpdateDetailController[
        CustomPydanticFastSerializer,
        Equipo,
        EquipoGet,
        EquipoPut,
        EquipoPatch,
    ],
):
    pass


class EquipoListController(
    OpenReadMixin,
    ModelListController[
        CustomPydanticFastSerializer,
        Equipo,
        EquipoFilterSet,
        EquipoFilterQuery,
        EquipoGet,
        EquipoPost,
        Paginated[EquipoGet],
    ],
):
    # participants found their own teams (RF-P-20); the founder joins as leader
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = (
        OpenReadMixin.permissions | OPEN_PERMISSIONS
    )

    async def post(self, parsed_body: Body[EquipoPost]) -> EquipoCodigoGet:
        equipo: Equipo = await ejecutar(
            crear_equipo,
            actividad_id=parsed_body.actividad,
            cuenta=self.request.user,
            nombre=parsed_body.nombre,
            qs=self.qs,
        )

        return instance_mapper(equipo, EquipoCodigoGet)


class EquipoListAllController(
    OpenReadMixin,
    ModelListAllController[
        CustomPydanticFastSerializer,
        Equipo,
        EquipoFilterSet,
        EquipoFilterAllQuery,
        EquipoGet,
        list[EquipoGet],
    ],
):
    pass


class UnirmeEquipoController(
    ModelController[CustomPydanticFastSerializer, Equipo, EquipoGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    throttling = STRICT_THROTTLES

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[UnirmeEquipoPost]) -> EquipoCodigoGet:
        equipo: Equipo = await ejecutar(
            unirse_a_equipo,
            codigo_union=parsed_body.codigo_union,
            cuenta=self.request.user,
            qs=self.qs,
        )

        return instance_mapper(equipo, EquipoCodigoGet)


class MisEquiposController(
    ModelReadOnlyListController[
        CustomPydanticFastSerializer,
        Equipo,
        EquipoFilterSet,
        EquipoFilterQuery,
        EquipoCodigoGet,
        Paginated[EquipoCodigoGet],
    ],
):
    namespace = "mis"

    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {HTTPMethod.GET: ()}

    @override
    def build_qs(self) -> QuerySet:
        return (
            super()
            .build_qs()
            .filter(
                miembros__retirado_at__isnull=True,
                miembros__user__user=self.request.user.pk,
            )
        )


class EquipoCodigoDetailController(
    ModelReadOnlyDetailController[
        CustomPydanticFastSerializer,
        Equipo,
        EquipoCodigoGet,
    ],
):
    namespace = "codigo"

    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {
        HTTPMethod.GET: (T_CHANGE_PERM,),
    }


class RegenerarCodigoController(
    ModelController[CustomPydanticFastSerializer, Equipo, EquipoCodigoGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[EquipoAccionPost]) -> EquipoCodigoGet:
        equipo: Equipo = await ejecutar(
            regenerar_codigo,
            cuenta=self.request.user,
            equipo_id=parsed_body.equipo_id,
            qs=self.qs,
        )

        return self.mapper(equipo, self.schema)


class EditarEquipoController(
    ModelController[CustomPydanticFastSerializer, Equipo, EquipoCodigoGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[EditarEquipoPost]) -> EquipoCodigoGet:
        equipo: Equipo = await ejecutar(
            editar_equipo,
            cuenta=self.request.user,
            equipo_id=parsed_body.equipo_id,
            nombre=parsed_body.nombre,
            qs=self.qs,
        )

        return self.mapper(equipo, self.schema)


class MiembroAccionController(
    ModelController[CustomPydanticFastSerializer, EquipoMiembro, EquipoMiembroGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS


class RetirarMiembroController(MiembroAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[MiembroAccionPost]) -> EquipoMiembroGet:
        miembro: EquipoMiembro = await ejecutar(
            retirar_miembro,
            cuenta=self.request.user,
            equipo_id=parsed_body.equipo_id,
            qs=self.qs,
            user_id=parsed_body.user_id,
        )

        return self.mapper(miembro, self.schema)


class SalirEquipoController(MiembroAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[EquipoAccionPost]) -> EquipoMiembroGet:
        miembro: EquipoMiembro = await ejecutar(
            salir_del_equipo,
            cuenta=self.request.user,
            equipo_id=parsed_body.equipo_id,
            qs=self.qs,
        )

        return self.mapper(miembro, self.schema)


class TransferirLiderazgoController(MiembroAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[MiembroAccionPost]) -> EquipoMiembroGet:
        miembro: EquipoMiembro = await ejecutar(
            transferir_liderazgo,
            cuenta=self.request.user,
            equipo_id=parsed_body.equipo_id,
            qs=self.qs,
            user_id=parsed_body.user_id,
        )

        return self.mapper(miembro, self.schema)


class EquipoMiembroDetailController(
    OpenReadMixin,
    ScopedDetailController[
        CustomPydanticFastSerializer,
        EquipoMiembro,
        EquipoMiembroGet,
        EquipoMiembroPut,
        EquipoMiembroPatch,
        build_scoped_path(EquipoMiembro, "equipo"),  # ty: ignore[invalid-type-form]
    ],
):
    parent_field: ClassVar[str] = "equipo"


class EquipoMiembroListController(
    OpenReadMixin,
    ScopedListController[
        CustomPydanticFastSerializer,
        EquipoMiembro,
        EquipoMiembroFilterSet,
        EquipoMiembroFilterQuery,
        EquipoMiembroGet,
        EquipoMiembroPost,
        Paginated[EquipoMiembroGet],
    ],
):
    parent_field: ClassVar[str] = "equipo"


########################################################################################
# fases de los equipos


class EquipoFaseDetailController(
    OpenReadMixin,
    ModelReadOnlyDetailController[
        CustomPydanticFastSerializer,
        EquipoFase,
        EquipoFaseGet,
    ],
):
    pass


class EquipoFaseListController(
    OpenReadMixin,
    ModelReadOnlyListController[
        CustomPydanticFastSerializer,
        EquipoFase,
        EquipoFaseFilterSet,
        EquipoFaseFilterQuery,
        EquipoFaseGet,
        Paginated[EquipoFaseGet],
    ],
):
    pass


class EquipoFaseAccionController(
    ModelController[CustomPydanticFastSerializer, EquipoFase, EquipoFaseGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = ADMIN_PERMISSIONS


class SeleccionarEquipoController(EquipoFaseAccionController):
    async def post(self, parsed_body: Body[EquipoAccionPost]) -> EquipoFaseGet:
        seleccionada: EquipoFase = await ejecutar(
            seleccionar_equipo,
            equipo_id=parsed_body.equipo_id,
            qs=self.qs,
        )

        return self.mapper(seleccionada, self.schema)


class SolicitarCompletarController(EquipoFaseAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[SolicitarCompletarPost]) -> EquipoFaseGet:
        actual: EquipoFase = await ejecutar(
            solicitar_completar,
            equipo_fase_id=parsed_body.equipo_fase_id,
            observacion=parsed_body.observacion,
            plazo=parsed_body.plazo,
            qs=self.qs,
        )

        return self.mapper(actual, self.schema)


class RevisionManualController(EquipoFaseAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[EquipoFaseAccionPost]) -> EquipoFaseGet:
        actual: EquipoFase = await ejecutar(
            mover_fase,
            codigo="revision_manual",
            equipo_fase_id=parsed_body.equipo_fase_id,
            qs=self.qs,
        )

        return self.mapper(actual, self.schema)


class PausarFaseController(EquipoFaseAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[PausarFasePost]) -> EquipoFaseGet:
        actual: EquipoFase = await ejecutar(
            mover_fase,
            codigo="en_pausa",
            equipo_fase_id=parsed_body.equipo_fase_id,
            motivo_descripcion=parsed_body.motivo_descripcion,
            motivo_id=parsed_body.motivo_id,
            qs=self.qs,
            revision_el=parsed_body.revision_el,
        )

        return self.mapper(actual, self.schema)


class ReanudarFaseController(EquipoFaseAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[EquipoFaseAccionPost]) -> EquipoFaseGet:
        actual: EquipoFase = await ejecutar(
            mover_fase,
            codigo="en_curso",
            equipo_fase_id=parsed_body.equipo_fase_id,
            qs=self.qs,
            revision_el=None,
        )

        return self.mapper(actual, self.schema)


class DecidirFaseController(EquipoFaseAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[DecidirFasePost]) -> EquipoFaseGet:
        decidida: EquipoFase = await ejecutar(
            decidir_fase,
            condiciones=parsed_body.condiciones,
            condiciones_vencen=parsed_body.condiciones_vencen,
            cuenta=self.request.user,
            dispensadas=parsed_body.dispensadas,
            equipo_fase_id=parsed_body.equipo_fase_id,
            excepcion=parsed_body.excepcion,
            integrantes=[(i.user_id, i.participo) for i in parsed_body.integrantes],
            motivo_descripcion=parsed_body.motivo_descripcion,
            motivo_id=parsed_body.motivo_id,
            observacion=parsed_body.observacion,
            qs=self.qs,
        )

        return self.mapper(decidida, self.schema)


class NoContinuaController(EquipoFaseAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[EquipoFaseMotivoPost]) -> EquipoFaseGet:
        cerrada: EquipoFase = await ejecutar(
            no_continua,
            cuenta=self.request.user,
            equipo_fase_id=parsed_body.equipo_fase_id,
            motivo_descripcion=parsed_body.motivo_descripcion,
            motivo_id=parsed_body.motivo_id,
            qs=self.qs,
        )

        return self.mapper(cerrada, self.schema)


class ObservarFaseController(EquipoFaseAccionController):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[ObservarFasePost]) -> EquipoFaseGet:
        actual: EquipoFase = await ejecutar(
            observar_fase,
            cuenta=self.request.user,
            equipo_fase_id=parsed_body.equipo_fase_id,
            observacion=parsed_body.observacion,
            qs=self.qs,
        )

        return self.mapper(actual, self.schema)


########################################################################################
# entregas


class EntregaListController(
    OpenReadMixin,
    ScopedReadOnlyListController[
        CustomPydanticFastSerializer,
        Entrega,
        EntregaFilterSet,
        EntregaFilterQuery,
        EntregaGet,
        Paginated[EntregaGet],
    ],
):
    parent_field: ClassVar[str] = "equipo_fase"


class MisEntregasController(
    SelfScopedMixin,
    ModelReadOnlyListController[
        CustomPydanticFastSerializer,
        Entrega,
        EntregaFilterSet,
        EntregaFilterQuery,
        EntregaGet,
        Paginated[EntregaGet],
    ],
):
    namespace = "mis"

    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {HTTPMethod.GET: ()}

    self_field: ClassVar[str] = "equipo_fase__equipo__miembros__user__user"


class EntregaAccionController(
    ModelController[CustomPydanticFastSerializer, Entrega, EntregaGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = ADMIN_PERMISSIONS


class RegistrarEntregaController(EntregaAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[RegistrarEntregaPost]) -> EntregaGet:
        entrega: Entrega = await ejecutar(
            registrar_version,
            cuenta=self.request.user,
            enlace=parsed_body.enlace,
            entrega_id=parsed_body.entrega_id,
            fecha_recepcion=parsed_body.fecha_recepcion,
            observacion=parsed_body.observacion,
            origen=parsed_body.origen,
            propia=False,
            qs=self.qs,
        )

        return self.mapper(entrega, self.schema)


class EntregarController(EntregaAccionController):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[MiEntregaPost]) -> EntregaGet:
        entrega: Entrega = await ejecutar(
            registrar_version,
            cuenta=self.request.user,
            enlace=parsed_body.enlace,
            entrega_id=parsed_body.entrega_id,
            observacion=parsed_body.observacion,
            origen=EntregaOrigenTypes.AUTOSERVICIO,
            propia=True,
            qs=self.qs,
        )

        return self.mapper(entrega, self.schema)


class RevisarEntregaController(EntregaAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[RevisarEntregaPost]) -> EntregaGet:
        entrega: Entrega = await ejecutar(
            revisar_version,
            cuenta=self.request.user,
            entrega_id=parsed_body.entrega_id,
            observacion=parsed_body.observacion,
            qs=self.qs,
            revision=parsed_body.revision,
        )

        return self.mapper(entrega, self.schema)


class ObservarEntregaController(EntregaAccionController):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[ObservarEntregaPost]) -> EntregaGet:
        entrega: Entrega = await ejecutar(
            observar_version,
            cuenta=self.request.user,
            entrega_id=parsed_body.entrega_id,
            observacion=parsed_body.observacion,
            qs=self.qs,
        )

        return self.mapper(entrega, self.schema)


class NoAplicaEntregaController(EntregaAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[NoAplicaEntregaPost]) -> EntregaGet:
        entrega: Entrega = await ejecutar(
            marcar_no_aplica,
            entrega_id=parsed_body.entrega_id,
            justificacion=parsed_body.justificacion,
            qs=self.qs,
        )

        return self.mapper(entrega, self.schema)


########################################################################################
# asignación de mentores


class AsignacionMentorDetailController(
    OpenReadMixin,
    ModelReadUpdateDetailController[
        CustomPydanticFastSerializer,
        AsignacionMentor,
        AsignacionMentorGet,
        AsignacionMentorPut,
        AsignacionMentorPatch,
    ],
):
    pass


class AsignacionMentorListController(
    OpenReadMixin,
    ModelListController[
        CustomPydanticFastSerializer,
        AsignacionMentor,
        AsignacionMentorFilterSet,
        AsignacionMentorFilterQuery,
        AsignacionMentorGet,
        AsignacionMentorPost,
        Paginated[AsignacionMentorGet],
    ],
):
    create_operation: ClassVar[type[CreateOperation]] = AsignacionMentorCreateOperation


class AsignacionAccionController(
    ModelController[
        CustomPydanticFastSerializer,
        AsignacionMentor,
        AsignacionMentorGet,
    ],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = OPEN_PERMISSIONS

    async def responder(
        self,
        body: AsignacionAccionPost,
        codigo: str,
        **cambios: object,
    ) -> AsignacionMentorGet:
        asignacion: AsignacionMentor = await ejecutar(
            responder_mentoria,
            asignacion_id=body.asignacion_id,
            codigo=codigo,
            cuenta=self.request.user,
            qs=self.qs,
            **cambios,
        )

        return self.mapper(asignacion, self.schema)


class AceptarMentoriaController(AsignacionAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(
        self,
        parsed_body: Body[AsignacionAccionPost],
    ) -> AsignacionMentorGet:
        return await self.responder(parsed_body, "confirmada")


class FinalizarMentoriaController(AsignacionAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(
        self,
        parsed_body: Body[AsignacionFinalizarPost],
    ) -> AsignacionMentorGet:
        cierre: dict[str, str] = {
            campo: valor
            for campo, valor in (
                ("enlace_evidencia", parsed_body.enlace_evidencia),
                ("observaciones", parsed_body.observaciones),
            )
            if valor is not None
        }

        return await self.responder(parsed_body, "finalizada", **cierre)


class DeclinarMentoriaController(AsignacionAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(
        self,
        parsed_body: Body[AsignacionCierrePost],
    ) -> AsignacionMentorGet:
        return await self.responder(
            parsed_body,
            "declinada",
            motivo_descripcion=parsed_body.motivo_descripcion,
            motivo_id=parsed_body.motivo_id,
        )


class CancelarMentoriaController(AsignacionAccionController):
    @modify(status_code=HTTPStatus.OK)
    async def post(
        self,
        parsed_body: Body[AsignacionCierrePost],
    ) -> AsignacionMentorGet:
        return await self.responder(
            parsed_body,
            "cancelada",
            motivo_descripcion=parsed_body.motivo_descripcion,
            motivo_id=parsed_body.motivo_id,
        )


########################################################################################

__all__ = (
    "AceptarMentoriaController",
    "AnularParticipacionController",
    "AsignacionMentorDetailController",
    "AsignacionMentorListController",
    "CancelarInscripcionController",
    "CancelarMentoriaController",
    "ConfirmarInscripcionController",
    "DeclinarMentoriaController",
    "EditarEquipoController",
    "EquipoCodigoDetailController",
    "EquipoDetailController",
    "EquipoListAllController",
    "EquipoListController",
    "EquipoMiembroDetailController",
    "EquipoMiembroListController",
    "FinalizarMentoriaController",
    "InscribirmeController",
    "InscripcionDetailController",
    "InscripcionListController",
    "MisEquiposController",
    "MisInscripcionesController",
    "MisParticipacionesController",
    "ParticipacionDetailController",
    "ParticipacionListController",
    "RechazarInscripcionController",
    "ReconocimientoDetailController",
    "ReconocimientoListController",
    "RegenerarCodigoController",
    "RetirarMiembroController",
    "SalirEquipoController",
    "TransferirLiderazgoController",
    "UnirmeEquipoController",
    "ValidarParticipacionController",
)
