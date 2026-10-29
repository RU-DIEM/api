from datetime import date

import pytest

from django.db.backends.postgresql.psycopg_any import DateRange

from rudi_auth.models import RudiUser
from rudi_catalogos.enums import MotivoAmbitoTypes
from rudi_catalogos.models import Motivo
from rudi_participacion.models import Participacion
from rudi_puntos.enums import MovimientoOrigenTypes
from rudi_puntos.models import MovimientoPunto, ReglaPuntuacion

from .conftest import Mundo, rejected

pytestmark = pytest.mark.django_db

VIGENCIA: DateRange = DateRange(date(2000, 1, 1), None)

########################################################################################


def saldo(persona: RudiUser) -> int:
    return sum(
        MovimientoPunto.objects
        .filter(user=persona, revertido_at__isnull=True)
        .exclude(origen=MovimientoOrigenTypes.REVERSO)
        .values_list("puntos", flat=True)
    )


########################################################################################
# puntos


def test_validar_otorga_la_regla_mas_especifica(mundo: Mundo) -> None:
    ReglaPuntuacion.objects.create(
        codigo="general",
        etiqueta="General",
        puntos=5,
        tipo_actividad=mundo.tipo,
        vigencia=VIGENCIA,
    )
    ReglaPuntuacion.objects.create(
        codigo="por_rol",
        etiqueta="Por rol",
        puntos=8,
        rol=mundo.rol,
        tipo_actividad=mundo.tipo,
        vigencia=VIGENCIA,
    )

    persona: RudiUser = mundo.persona("ana")

    mundo.validar(mundo.participacion(mundo.actividad(), persona))

    assert saldo(persona) == 8


def test_puntos_base_prevalece(mundo: Mundo) -> None:
    ReglaPuntuacion.objects.create(
        codigo="general",
        etiqueta="General",
        puntos=5,
        tipo_actividad=mundo.tipo,
        vigencia=VIGENCIA,
    )

    persona: RudiUser = mundo.persona("ana")
    participacion: Participacion = mundo.participacion(
        mundo.actividad(puntos_base=20),
        persona,
    )

    mundo.validar(participacion)

    assert MovimientoPunto.objects.filter(
        anio=participacion.anio,
        puntos=20,
        regla=None,
        user=persona,
    ).exists()


def test_reglas_solapadas(mundo: Mundo) -> None:
    ReglaPuntuacion.objects.create(
        codigo="una",
        etiqueta="Una",
        puntos=5,
        tipo_actividad=mundo.tipo,
        vigencia=VIGENCIA,
    )

    with rejected("excl_reglapuntuacion_vigencia"):
        ReglaPuntuacion.objects.create(
            codigo="otra",
            etiqueta="Otra",
            puntos=7,
            tipo_actividad=mundo.tipo,
            vigencia=DateRange(date(2026, 1, 1), date(2027, 1, 1)),
        )


def test_reverso_exacto(mundo: Mundo) -> None:
    ana: RudiUser = mundo.persona("ana")
    ajuste: Motivo = mundo.motivo(MotivoAmbitoTypes.AJUSTE_PUNTOS)

    asiento: MovimientoPunto = MovimientoPunto.objects.create(
        anio=2026,
        motivo=ajuste,
        origen=MovimientoOrigenTypes.MANUAL,
        puntos=10,
        user=ana,
    )
    reverso: dict = {
        "anio": 2026,
        "motivo": ajuste,
        "origen": MovimientoOrigenTypes.REVERSO,
        "revierte": asiento,
    }

    with rejected("Un reverso anula el asiento completo"):
        MovimientoPunto.objects.create(**reverso, puntos=-5, user=ana)

    with rejected("Un reverso es de la misma persona"):
        MovimientoPunto.objects.create(
            **reverso,
            puntos=-10,
            user=mundo.persona("beto"),
        )

    MovimientoPunto.objects.create(**reverso, puntos=-10, user=ana)

    assert MovimientoPunto.objects.filter(
        pk=asiento.pk,
        revertido_at__isnull=False,
    ).exists()

    with rejected():
        MovimientoPunto.objects.filter(pk=asiento.pk).update(puntos=99)
