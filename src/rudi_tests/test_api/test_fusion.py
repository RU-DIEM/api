from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from dmr.test import DMRClient

from api_auth.services.jwt import build_jwt_pair
from api_tests.helpers import bearer, route
from rudi_auth.models import FusionUsuario
from rudi_profiles.models import MentorProfile
from rudi_tests.test_db.conftest import Mundo

if TYPE_CHECKING:
    from api_auth.models import ApiUser
    from rudi_auth.models import RudiUser

########################################################################################

pytestmark = pytest.mark.django_db

########################################################################################


def test_fusionar_por_la_api(mundo: Mundo, superuser: ApiUser) -> None:
    ana: RudiUser = mundo.persona("ana")
    otra: RudiUser = mundo.persona("ana2")

    for persona in (ana, otra):
        MentorProfile.objects.create(user=persona)

    cuerpo: dict = {
        "absorbido_id": str(otra.pk),
        "conservado_id": str(ana.pk),
        "motivo": "Registro duplicado.",
    }

    participante: DMRClient = bearer(
        DMRClient(),
        build_jwt_pair(ana.user),  # ty: ignore[invalid-argument-type]
    )

    assert (
        participante.post(route("usuarios-fusionar"), data=cuerpo).status_code
        == HTTPStatus.FORBIDDEN
    )

    admin: DMRClient = bearer(DMRClient(), build_jwt_pair(superuser))

    respuesta = admin.post(route("usuarios-previsualizar-fusion"), data=cuerpo)

    assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
    assert not FusionUsuario.objects.exists()

    respuesta = admin.post(route("usuarios-fusionar"), data=cuerpo)

    assert respuesta.status_code == HTTPStatus.CREATED, respuesta.json()
    assert respuesta.json()["absorbido"]["id"] == str(otra.pk)

    listado: dict = admin.get(route("usuarios-fusiones-list")).json()

    assert [f["id"] for f in listado["results"]] == [respuesta.json()["id"]]
    assert admin.get(route("usuarios-duplicados-list")).status_code == HTTPStatus.OK
