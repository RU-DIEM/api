from datetime import date

from django.db.backends.postgresql.psycopg_any import DateRange
from django.utils.timezone import now

from rudi_actividades.enums import AlcanceTypes, EntregableSujetoTypes
from rudi_actividades.models import Actividad, ActividadEntregable, ActividadFase
from rudi_analitica.services import cerrar_periodo
from rudi_auth.models import RudiUser
from rudi_catalogos.enums import MotivoAmbitoTypes
from rudi_estados.models import EstadoEquipoFase
from rudi_participacion.enums import EntregaEstadoTypes, EntregaRevisionTypes
from rudi_participacion.models import (
    Entrega,
    EntregaVersion,
    Equipo,
    EquipoFase,
    EquipoFaseIntegrante,
    EquipoMiembro,
    Participacion,
)
from rudi_puntos.enums import MovimientoOrigenTypes, PuntoEventoTypes
from rudi_puntos.models import MovimientoPunto, ReglaPuntuacion
from rudi_puntos.services import previsualizar_fase
from rudi_tests.test_db.conftest import Mundo, rejected

########################################################################################


def cohorte(
    mundo: Mundo,
    *,
    alcance: AlcanceTypes = AlcanceTypes.INSTITUCIONAL,
    anio: int = 2026,
) -> tuple[Actividad, ActividadFase, ActividadFase]:
    actividad: Actividad = mundo.actividad(
        admite_equipos=True,
        alcance=alcance,
        anio=anio,
    )

    pre: ActividadFase = ActividadFase.objects.create(
        actividad=actividad,
        nombre="Preincubación",
        orden=1,
    )
    inc: ActividadFase = ActividadFase.objects.create(
        actividad=actividad,
        nombre="Incubación",
        orden=2,
    )

    ActividadEntregable.objects.create(fase=pre, nombre="Ficha 1", orden=1)
    ActividadEntregable.objects.create(
        fase=pre,
        nombre="Compromiso",
        orden=2,
        sujeto=EntregableSujetoTypes.PERSONA,
    )

    return actividad, pre, inc


def equipo(mundo: Mundo, actividad: Actividad, *personas: RudiUser) -> Equipo:
    nuevo: Equipo = Equipo.objects.create(
        actividad=actividad,
        codigo_union=f"EQ{Equipo.objects.count():04d}",
        nombre=f"Equipo {Equipo.objects.count()}",
    )

    for persona in personas:
        EquipoMiembro.objects.create(equipo=nuevo, user=persona)

    return nuevo


def estado(codigo: str) -> EstadoEquipoFase:
    return EstadoEquipoFase.objects.get(codigo=codigo)


def iniciar(equipo_: Equipo, fase: ActividadFase) -> EquipoFase:
    return EquipoFase.objects.create(
        equipo=equipo_,
        estado=estado("en_curso"),
        fase=fase,
    )


def aprobar_todo(equipo_fase: EquipoFase) -> None:
    for entrega in Entrega.objects.filter(equipo_fase=equipo_fase):
        version: EntregaVersion = EntregaVersion.objects.create(
            enlace="https://drive.example.com/ficha",
            entrega=entrega,
            fecha_recepcion=date(2026, 4, 1),
        )

        EntregaVersion.objects.filter(pk=version.pk).update(
            revision=EntregaRevisionTypes.APROBADO,
            revisada_at=now(),
        )


########################################################################################


def test_fases_de_una_actividad_cerrada(mundo: Mundo) -> None:
    actividad: Actividad = mundo.actividad()

    Actividad.objects.filter(pk=actividad.pk).update(
        cancelada_at=now(),
        estado=mundo.estados.cancelada,
        motivo=mundo.motivo("cancelacion_actividad"),
    )

    with rejected("Las fases de una actividad cerrada no se editan."):
        ActividadFase.objects.create(actividad=actividad, nombre="Fase", orden=1)


def test_seleccion_crea_las_entregas(mundo: Mundo) -> None:
    actividad, pre, _ = cohorte(mundo)
    ana, beto = mundo.persona("ana"), mundo.persona("beto")

    seleccionada: EquipoFase = iniciar(equipo(mundo, actividad, ana, beto), pre)

    entregas = Entrega.objects.filter(equipo_fase=seleccionada)

    assert entregas.count() == 3
    assert set(entregas.exclude(user=None).values_list("user", flat=True)) == {
        ana.pk,
        beto.pk,
    }
    assert set(entregas.values_list("estado", flat=True)) == {
        EntregaEstadoTypes.PENDIENTE
    }

    ActividadEntregable.objects.create(fase=pre, nombre="Ficha 2", orden=3)

    assert entregas.count() == 4


def test_secuencia_de_fases(mundo: Mundo) -> None:
    actividad, pre, inc = cohorte(mundo)
    rojo: Equipo = equipo(mundo, actividad, mundo.persona("ana"))

    with rejected("El equipo solo avanza a la siguiente fase."):
        iniciar(rojo, inc)

    primera: EquipoFase = iniciar(rojo, pre)

    with rejected("El equipo no ha aprobado su fase anterior."):
        iniciar(rojo, inc)

    with rejected("La fase tiene entregables obligatorios sin aprobar."):
        EquipoFase.objects.filter(pk=primera.pk).update(estado=estado("aprobada"))

    aprobar_todo(primera)
    EquipoFase.objects.filter(pk=primera.pk).update(estado=estado("aprobada"))

    primera.refresh_from_db()

    assert primera.cerrada_at is not None

    iniciar(rojo, inc)

    with rejected("La fase ya tiene equipos; no se desactiva."):
        ActividadFase.objects.filter(pk=pre.pk).update(is_active=False)


def test_versiones_y_revision(mundo: Mundo) -> None:
    actividad, pre, _ = cohorte(mundo)
    seleccionada: EquipoFase = iniciar(
        equipo(mundo, actividad, mundo.persona("ana")),
        pre,
    )

    entrega: Entrega = Entrega.objects.get(equipo_fase=seleccionada, user=None)

    v1: EntregaVersion = EntregaVersion.objects.create(
        enlace="https://drive.example.com/v1",
        entrega=entrega,
        fecha_recepcion=date(2026, 4, 1),
    )
    v1.refresh_from_db()
    entrega.refresh_from_db()

    assert v1.numero == 1
    assert entrega.estado == EntregaEstadoTypes.ENTREGADO

    EntregaVersion.objects.filter(pk=v1.pk).update(
        revision=EntregaRevisionTypes.CORRECCION,
        revisada_at=now(),
    )
    entrega.refresh_from_db()

    assert entrega.estado == EntregaEstadoTypes.CORRECCION

    v2: EntregaVersion = EntregaVersion.objects.create(
        enlace="https://drive.example.com/v2",
        entrega=entrega,
        fecha_recepcion=date(2026, 4, 10),
    )
    v2.refresh_from_db()

    assert v2.numero == 2

    EntregaVersion.objects.filter(pk=v1.pk).update(observacion_mentor="Tarde")
    entrega.refresh_from_db()

    assert entrega.estado == EntregaEstadoTypes.ENTREGADO

    with rejected("El entregable ya tiene entregas; no se desactiva."):
        ActividadEntregable.objects.filter(pk=entrega.entregable_id).update(  # ty: ignore[unresolved-attribute]
            is_active=False,
        )


def test_integrantes_de_la_fase(mundo: Mundo) -> None:
    actividad, pre, _ = cohorte(mundo)
    ana: RudiUser = mundo.persona("ana")
    seleccionada: EquipoFase = iniciar(equipo(mundo, actividad, ana), pre)

    EquipoFaseIntegrante.objects.create(equipo_fase=seleccionada, user=ana)

    with rejected("La persona no ha sido miembro del equipo."):
        EquipoFaseIntegrante.objects.create(
            equipo_fase=seleccionada,
            user=mundo.persona("beto"),
        )


########################################################################################


def test_puntos_por_fase(mundo: Mundo) -> None:
    vigencia: DateRange = DateRange(date(2000, 1, 1), None)

    ReglaPuntuacion.objects.create(
        codigo="seleccion",
        etiqueta="Seleccionado",
        evento=PuntoEventoTypes.INGRESO_FASE,
        fase_orden=1,
        puntos=10,
        tipo_actividad=mundo.tipo,
        vigencia=vigencia,
    )
    ReglaPuntuacion.objects.create(
        codigo="culmina",
        etiqueta="Culmina el programa",
        evento=PuntoEventoTypes.CULMINACION,
        puntos=100,
        tipo_actividad=mundo.tipo,
        vigencia=vigencia,
    )
    ReglaPuntuacion.objects.create(
        codigo="validada",
        etiqueta="Validada",
        puntos=5,
        tipo_actividad=mundo.tipo,
        vigencia=vigencia,
    )

    actividad, pre, inc = cohorte(mundo)
    ana, beto, caro = (mundo.persona(n) for n in ("ana", "beto", "caro"))
    participaciones: dict[str, Participacion] = {
        persona.user.username: mundo.participacion(actividad, persona)  # ty: ignore[unresolved-attribute]
        for persona in (ana, beto)
    }

    rojo: Equipo = equipo(mundo, actividad, ana, beto, caro)
    primera: EquipoFase = iniciar(rojo, pre)

    def puntos(persona: RudiUser) -> int:
        return sum(
            MovimientoPunto.objects
            .filter(user=persona, revertido_at__isnull=True)
            .exclude(origen=MovimientoOrigenTypes.REVERSO)
            .values_list("puntos", flat=True)
        )

    assert (puntos(ana), puntos(beto), puntos(caro)) == (10, 10, 0)

    previa: dict = previsualizar_fase(primera.pk)

    assert previa["evento"] == PuntoEventoTypes.INGRESO_FASE
    assert {a["puntos"] for a in previa["asientos"]} == {0}

    aprobar_todo(primera)
    EquipoFase.objects.filter(pk=primera.pk).update(estado=estado("aprobada"))
    segunda: EquipoFase = iniciar(rojo, inc)

    assert (puntos(ana), puntos(beto)) == (10, 10)

    previa = previsualizar_fase(segunda.pk)

    assert previa["evento"] == PuntoEventoTypes.CULMINACION
    assert sorted(a["puntos"] for a in previa["asientos"]) == [100, 100]

    EquipoFaseIntegrante.objects.create(equipo_fase=segunda, user=ana)
    EquipoFaseIntegrante.objects.create(equipo_fase=segunda, participo=False, user=beto)
    EquipoFase.objects.filter(pk=segunda.pk).update(estado=estado("aprobada"))

    assert (puntos(ana), puntos(beto)) == (110, 10)

    mundo.validar(participaciones["ana"])

    assert puntos(ana) == 115

    Participacion.objects.filter(pk=participaciones["ana"].pk).update(
        anulada_at=now(),
        estado=mundo.estados.anulada,
        motivo=mundo.motivo(MotivoAmbitoTypes.NULL_PARTICIPACION),
    )

    assert puntos(ana) == 0


def test_indicadores_de_equipos(mundo: Mundo) -> None:
    actividad, pre, inc = cohorte(mundo, alcance=AlcanceTypes.NACIONAL, anio=2025)
    ana, beto = mundo.persona("ana"), mundo.persona("beto")

    mundo.validar(mundo.participacion(actividad, ana))

    primero: Equipo = equipo(mundo, actividad, ana)
    rojo: EquipoFase = iniciar(primero, pre)
    aprobar_todo(rojo)
    EquipoFase.objects.filter(pk=rojo.pk).update(estado=estado("aprobada"))
    final: EquipoFase = iniciar(primero, inc)
    EquipoFase.objects.filter(pk=final.pk).update(estado=estado("aprobada"))

    azul: EquipoFase = iniciar(equipo(mundo, actividad, beto), pre)
    EquipoFase.objects.filter(pk=azul.pk).update(
        estado=estado("no_continua"),
        motivo=mundo.motivo(MotivoAmbitoTypes.NO_CONTINUA_EQUIPO),
    )

    valores: dict = {
        (i.indicador, i.dimension, i.dimension_valor): i.valor
        for i in cerrar_periodo(anio=2025, cerrado_por=mundo.admin)
    }

    assert valores["equipos_culminados", "", ""] == 1
    assert valores["equipos_no_continuan", "", ""] == 1
    assert valores["participantes_unicos", "alcance", "nacional"] == 1
