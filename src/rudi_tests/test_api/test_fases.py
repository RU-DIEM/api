from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from dmr.test import DMRClient

from api_auth.services.jwt import build_jwt_pair
from api_tests.helpers import bearer, route
from rudi_participacion.models import Entrega, EquipoFase
from rudi_tests.test_db.conftest import Mundo
from rudi_tests.test_db.test_fases import cohorte, equipo

if TYPE_CHECKING:
    from api_auth.models import ApiUser
    from rudi_auth.models import RudiUser

########################################################################################

pytestmark = pytest.mark.django_db

########################################################################################


def cliente(cuenta: ApiUser) -> DMRClient:
    return bearer(DMRClient(), build_jwt_pair(cuenta))


def test_recorrido_de_una_fase(mundo: Mundo, superuser: ApiUser) -> None:
    actividad, _, inc = cohorte(mundo)
    ana: RudiUser = mundo.persona("ana")
    rojo = equipo(mundo, actividad, ana)

    admin: DMRClient = cliente(superuser)

    respuesta = admin.get(
        route("actividades-actividad-actividad-fase-list", actividad.pk)
    )

    assert respuesta.status_code == HTTPStatus.OK
    assert [f["orden"] for f in respuesta.json()["results"]] == [2, 1]

    respuesta = admin.post(
        route("participacion-seleccionar-equipo"),
        data={"equipo_id": str(rojo.pk)},
    )

    assert respuesta.status_code == HTTPStatus.CREATED, respuesta.json()
    assert respuesta.json()["total"] == 2
    assert respuesta.json()["revision"] == "en_progreso"

    seleccionada: EquipoFase = EquipoFase.objects.get(equipo=rojo)

    propia: DMRClient = cliente(ana.user)  # ty: ignore[invalid-argument-type]
    ajena: DMRClient = cliente(mundo.persona("beto").user)  # ty: ignore[invalid-argument-type]

    for entrega in Entrega.objects.filter(equipo_fase=seleccionada):
        cuerpo: dict = {
            "enlace": "https://drive.example.com/ficha",
            "entrega_id": str(entrega.pk),
        }

        assert (
            ajena.post(route("participacion-entregar"), data=cuerpo).status_code
            == HTTPStatus.FORBIDDEN
        )

        respuesta = propia.post(route("participacion-entregar"), data=cuerpo)

        assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
        assert respuesta.json()["estado"] == "entregado"

    respuesta = admin.post(
        route("participacion-decidir-fase"),
        data={"equipo_fase_id": str(seleccionada.pk)},
    )

    assert respuesta.status_code == HTTPStatus.CONFLICT

    for entrega in Entrega.objects.filter(equipo_fase=seleccionada):
        respuesta = admin.post(
            route("participacion-revisar-entrega"),
            data={"entrega_id": str(entrega.pk), "revision": "aprobado"},
        )

        assert respuesta.json()["estado"] == "aprobado"

    respuesta = admin.post(
        route("participacion-decidir-fase"),
        data={
            "equipo_fase_id": str(seleccionada.pk),
            "integrantes": [{"user_id": str(ana.pk)}],
            "observacion": "Cumple todos los requisitos.",
        },
    )

    assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
    assert respuesta.json()["estado"]["codigo"] == "aprobada"
    assert respuesta.json()["aprobados"] == 2

    respuesta = admin.get(
        route("participacion-equipo-fase-list"),
        data={"abierta": "true", "actividad_id": str(actividad.pk)},
    )

    assert [f["fase"]["id"] for f in respuesta.json()["results"]] == [str(inc.pk)]

    respuesta = propia.get(route("participacion-mis-entrega-list"))

    assert respuesta.status_code == HTTPStatus.OK
    assert len(respuesta.json()["results"]) == 2
