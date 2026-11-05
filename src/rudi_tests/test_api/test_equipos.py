from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from dmr.test import DMRClient

from api_auth.services.jwt import build_jwt_pair
from api_tests.helpers import bearer, route
from rudi_actividades.models import Actividad
from rudi_estados.enums import ActorTypes
from rudi_estados.models import EstadoActividad
from rudi_estados.services.actor import set_actor
from rudi_participacion.models import Equipo, EquipoMiembro
from rudi_tests.test_db.conftest import Mundo

if TYPE_CHECKING:
    from api_auth.models import ApiUser
    from rudi_auth.models import RudiUser

########################################################################################

pytestmark = pytest.mark.django_db

########################################################################################


def cliente(persona: RudiUser) -> DMRClient:
    cuenta: ApiUser = persona.user  # ty: ignore[invalid-assignment]

    return bearer(DMRClient(), build_jwt_pair(cuenta))


def fundar(mundo: Mundo, actividad: Actividad, lider: RudiUser) -> dict:
    mundo.inscripcion(actividad, lider)

    respuesta = cliente(lider).post(
        route("participacion-equipo-list"),
        data={"actividad": str(actividad.pk), "nombre": "Rojo"},
    )

    assert respuesta.status_code == HTTPStatus.CREATED, respuesta.json()

    return respuesta.json()


def unirse(persona: RudiUser, codigo: str) -> int:
    return (
        cliente(persona)
        .post(route("participacion-unirme-equipo"), data={"codigo_union": codigo})
        .status_code
    )


def test_unirse_exige_inscripcion_y_actividad_vigente(mundo: Mundo) -> None:
    actividad: Actividad = mundo.actividad(admite_equipos=True)
    tardia: Actividad = mundo.actividad(admite_equipos=True)
    ana: RudiUser = mundo.persona("ana")
    beto: RudiUser = mundo.persona("beto")

    rojo: dict = fundar(mundo, actividad, ana)

    assert unirse(beto, rojo["codigo_union"]) == HTTPStatus.CONFLICT

    mundo.inscripcion(actividad, beto)

    assert unirse(beto, f" {rojo['codigo_union'].lower()} ") == HTTPStatus.OK

    azul: dict = fundar(mundo, tardia, mundo.persona("caro"))
    dani: RudiUser = mundo.persona("dani")
    mundo.inscripcion(tardia, dani)

    set_actor(ActorTypes.ADMIN)

    for codigo in ("en_curso", "finalizada"):
        Actividad.objects.filter(pk=tardia.pk).update(
            estado=EstadoActividad.objects.get(codigo=codigo),
        )

    assert unirse(dani, azul["codigo_union"]) == HTTPStatus.CONFLICT


def test_el_codigo_solo_lo_ven_los_miembros(mundo: Mundo, superuser: ApiUser) -> None:
    actividad: Actividad = mundo.actividad(admite_equipos=True)
    ana: RudiUser = mundo.persona("ana")

    rojo: dict = fundar(mundo, actividad, ana)

    ajena: DMRClient = cliente(mundo.persona("beto"))
    detalle: dict = ajena.get(route("participacion-equipo-detail", rojo["id"])).json()

    assert "codigo_union" not in detalle
    assert ajena.get(route("participacion-mis-equipo-list")).json()["results"] == []
    assert (
        ajena.get(route("participacion-codigo-equipo-detail", rojo["id"])).status_code
        == HTTPStatus.FORBIDDEN
    )

    propios: dict = cliente(ana).get(route("participacion-mis-equipo-list")).json()

    assert [e["codigo_union"] for e in propios["results"]] == [rojo["codigo_union"]]

    staff: DMRClient = bearer(DMRClient(), build_jwt_pair(superuser))
    respuesta = staff.get(route("participacion-codigo-equipo-detail", rojo["id"]))

    assert respuesta.json()["codigo_union"] == rojo["codigo_union"]


def test_el_lider_gestiona_su_equipo(mundo: Mundo) -> None:
    actividad: Actividad = mundo.actividad(admite_equipos=True)
    ana: RudiUser = mundo.persona("ana")
    beto: RudiUser = mundo.persona("beto")
    caro: RudiUser = mundo.persona("caro")

    rojo: dict = fundar(mundo, actividad, ana)

    for persona in (beto, caro):
        mundo.inscripcion(actividad, persona)

        assert unirse(persona, rojo["codigo_union"]) == HTTPStatus.OK

    cuerpo: dict = {"equipo_id": rojo["id"], "user_id": str(caro.pk)}

    assert (
        cliente(beto)
        .post(route("participacion-retirar-miembro"), data=cuerpo)
        .status_code
        == HTTPStatus.FORBIDDEN
    )

    respuesta = cliente(ana).post(route("participacion-retirar-miembro"), data=cuerpo)

    assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
    assert respuesta.json()["retirado_at"] is not None

    salir: dict = {"equipo_id": rojo["id"]}

    assert (
        cliente(ana).post(route("participacion-salir-equipo"), data=salir).status_code
        == HTTPStatus.CONFLICT
    )

    respuesta = cliente(ana).post(
        route("participacion-transferir-liderazgo"),
        data={"equipo_id": rojo["id"], "user_id": str(beto.pk)},
    )

    assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
    assert (
        EquipoMiembro.objects
        .filter(equipo_id=rojo["id"], is_lider=True, retirado_at__isnull=True)
        .get()
        .user_id
        == beto.pk
    )

    assert (
        cliente(ana).post(route("participacion-salir-equipo"), data=salir).status_code
        == HTTPStatus.OK
    )

    respuesta = cliente(beto).post(route("participacion-regenerar-codigo"), data=salir)

    assert respuesta.status_code == HTTPStatus.OK, respuesta.json()

    nuevo: str = respuesta.json()["codigo_union"]

    assert nuevo != rojo["codigo_union"]
    assert Equipo.objects.get(pk=rojo["id"]).codigo_union == nuevo

    mundo.inscripcion(actividad, dani := mundo.persona("dani"))

    assert unirse(dani, rojo["codigo_union"]) == HTTPStatus.NOT_FOUND
    assert unirse(dani, nuevo) == HTTPStatus.OK
