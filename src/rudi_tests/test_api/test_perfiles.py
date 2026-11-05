from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from django.contrib.auth.models import Group
from dmr.test import DMRClient

from api_auth.enums import ApiUserTypes
from api_auth.models import ApiUser
from api_auth.services.jwt import build_jwt_pair
from api_tests.helpers import bearer, route
from rudi_catalogos.seeders import DOMINIO_INSTITUCIONAL
from rudi_profiles.models import Carrera, DocenteProfile
from rudi_tests.test_db.conftest import Mundo

if TYPE_CHECKING:
    from rudi_auth.models import RudiUser

########################################################################################

pytestmark = pytest.mark.django_db

########################################################################################


def cliente(cuenta: ApiUser) -> DMRClient:
    return bearer(DMRClient(), build_jwt_pair(cuenta))


def test_declarar_el_propio_perfil(mundo: Mundo) -> None:
    ana: RudiUser = mundo.persona("ana")
    beto: RudiUser = mundo.persona("beto")

    propia: DMRClient = cliente(ana.user)  # ty: ignore[invalid-argument-type]

    assert propia.get(route("perfiles-mis-docente")).status_code == HTTPStatus.NOT_FOUND

    respuesta = propia.post(
        route("perfiles-mis-docente"),
        data={"cargo": "Profesor", "user": str(beto.pk)},
    )

    assert respuesta.status_code == HTTPStatus.BAD_REQUEST, respuesta.json()

    respuesta = propia.post(route("perfiles-mis-docente"), data={"cargo": "Profesor"})

    assert respuesta.status_code == HTTPStatus.CREATED, respuesta.json()
    assert respuesta.json()["user"]["id"] == str(ana.pk)
    assert not DocenteProfile.objects.filter(user=beto).exists()

    respuesta = propia.post(route("perfiles-mis-docente"), data={"cargo": "Decano"})

    assert respuesta.status_code == HTTPStatus.CONFLICT

    respuesta = propia.get(route("perfiles-mis-docente"))

    assert respuesta.status_code == HTTPStatus.OK
    assert respuesta.json()["cargo"] == "Profesor"

    ajena: DMRClient = cliente(beto.user)  # ty: ignore[invalid-argument-type]

    assert ajena.get(route("perfiles-mis-docente")).status_code == HTTPStatus.NOT_FOUND


def test_mentor_y_estudiante_propios(mundo: Mundo) -> None:
    ana: RudiUser = mundo.persona("ana")
    propia: DMRClient = cliente(ana.user)  # ty: ignore[invalid-argument-type]

    respuesta = propia.post(route("perfiles-mis-mentor"), data={})

    assert respuesta.status_code == HTTPStatus.CREATED, respuesta.json()
    assert respuesta.json()["confirmado_at"] is None

    ApiUser.objects.filter(rudi=ana).update(email=f"ana@{DOMINIO_INSTITUCIONAL}")

    carrera: Carrera = Carrera.objects.order_by("codigo").first()

    respuesta = propia.post(
        route("perfiles-mis-estudiante"),
        data={"carreras": [{"carrera": str(carrera.pk)}]},
    )

    assert respuesta.status_code == HTTPStatus.CREATED, respuesta.json()
    assert respuesta.json()["carreras"][0]["is_main"] is True


def test_una_cuenta_sin_persona_no_declara_perfiles(staff_user: ApiUser) -> None:
    respuesta = cliente(staff_user).post(route("perfiles-mis-docente"), data={})

    assert respuesta.status_code == HTTPStatus.FORBIDDEN


def test_permisos_del_personal(db: None) -> None:
    personal: Group = Group.objects.get(name=ApiUserTypes.STAFF.value)

    codigos: set[str] = set(
        personal.permissions.values_list("codename", flat=True),  # ty: ignore[unresolved-attribute]
    )

    assert {
        "add_entregaversion",
        "change_actividad",
        "change_actividadfase",
        "change_equipofase",
        "view_motivo",
        "view_reglapuntuacion",
    } <= codigos

    assert (
        not {
            "add_motivo",
            "change_parametro",
            "change_reglapuntuacion",
            "change_rudiuser",
            "delete_actividad",
        }
        & codigos
    )
