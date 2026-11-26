from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from django.utils.timezone import now
from dmr.test import DMRClient

from api_auth.services.jwt import build_jwt_pair
from api_tests.helpers import bearer, route
from rudi_catalogos.models import TipoIdentificador, TipoMentor
from rudi_participacion.models import AsignacionMentor
from rudi_profiles.models import MentorProfile
from rudi_tests.test_api.test_equipos import cliente, fundar, unirse

if TYPE_CHECKING:
    from api_auth.models import ApiUser
    from rudi_actividades.models import Actividad
    from rudi_auth.models import RudiUser
    from rudi_tests.test_db.conftest import Mundo

########################################################################################

pytestmark = pytest.mark.django_db

########################################################################################


def test_cada_quien_lista_lo_suyo(mundo: Mundo, superuser: ApiUser) -> None:
    actividad: Actividad = mundo.actividad()
    ana: RudiUser = mundo.persona("ana")
    beto: RudiUser = mundo.persona("beto")

    for persona in (ana, beto):
        mundo.inscripcion(actividad, persona)
        mundo.participacion(actividad, persona)

    propia: DMRClient = cliente(ana)

    for nombre in ("inscripcion", "participacion"):
        respuesta = propia.get(route(f"participacion-mis-{nombre}-list"))

        assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
        assert [r["user"]["id"] for r in respuesta.json()["results"]] == [str(ana.pk)]

        assert (
            propia.get(route(f"participacion-{nombre}-list")).status_code
            == HTTPStatus.FORBIDDEN
        )

    staff: DMRClient = bearer(DMRClient(), build_jwt_pair(superuser))
    respuesta = staff.get(route("participacion-mis-inscripcion-list"))

    assert respuesta.json()["results"] == []


def test_el_lider_renombra_su_equipo(mundo: Mundo) -> None:
    actividad: Actividad = mundo.actividad(admite_equipos=True)
    ana: RudiUser = mundo.persona("ana")
    beto: RudiUser = mundo.persona("beto")

    rojo: dict = fundar(mundo, actividad, ana)
    mundo.inscripcion(actividad, beto)

    assert unirse(beto, rojo["codigo_union"]) == HTTPStatus.OK

    cuerpo: dict = {"equipo_id": rojo["id"], "nombre": "Carmesí"}

    assert (
        cliente(beto)
        .post(route("participacion-editar-equipo"), data=cuerpo)
        .status_code
        == HTTPStatus.FORBIDDEN
    )

    respuesta = cliente(ana).post(route("participacion-editar-equipo"), data=cuerpo)

    assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
    assert respuesta.json()["nombre"] == "Carmesí"

    fundar(mundo, actividad, mundo.persona("caro"))

    choque: dict = {"equipo_id": rojo["id"], "nombre": "ROJO"}

    assert (
        cliente(ana).post(route("participacion-editar-equipo"), data=choque).status_code
        == HTTPStatus.CONFLICT
    )


def test_cada_quien_registra_su_identificador(
    mundo: Mundo,
    superuser: ApiUser,
) -> None:
    ana: RudiUser = mundo.persona("ana")
    cif: TipoIdentificador = TipoIdentificador.objects.get(codigo="carnet_uam")
    cuerpo: dict = {"tipo": str(cif.pk), "valor": "21011234"}

    respuesta = cliente(ana).post(route("me-identificadores"), data=cuerpo)

    assert respuesta.status_code == HTTPStatus.CREATED, respuesta.json()
    assert respuesta.json()["is_main"] is True
    assert respuesta.json()["verificado_at"] is None

    propios: dict = cliente(ana).get(route("me-identificadores")).json()

    assert [i["valor"] for i in propios["results"]] == ["21011234"]

    assert (
        cliente(mundo.persona("beto"))
        .post(route("me-identificadores"), data=cuerpo)
        .status_code
        == HTTPStatus.CONFLICT
    )

    staff: DMRClient = bearer(DMRClient(), build_jwt_pair(superuser))

    assert (
        staff.post(route("me-identificadores"), data=cuerpo).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_el_mentor_deja_observaciones_al_finalizar(mundo: Mundo) -> None:
    mentora: RudiUser = mundo.persona("mentora")
    mentor: MentorProfile = MentorProfile.objects.create(
        confirmado_at=now(),
        confirmado_por=mundo.admin,
        tipo_mentor=TipoMentor.objects.create(codigo="uam", etiqueta="UAM"),
        user=mentora,
    )
    asignacion: AsignacionMentor = AsignacionMentor.objects.create(
        actividad=mundo.actividad(),
        estado=mundo.estados.mentoria_propuesta,
        mentor=mentor,
        tipo_acompanamiento="charla",
    )
    propia: DMRClient = cliente(mentora)
    accion: dict = {"asignacion_id": str(asignacion.pk)}

    assert (
        propia.post(route("participacion-aceptar-mentoria"), data=accion).status_code
        == HTTPStatus.OK
    )

    cierre: dict = accion | {
        "enlace_evidencia": "https://example.com/acta",
        "observaciones": "El equipo cumplió el plan.",
    }

    assert (
        cliente(mundo.persona("otra"))
        .post(route("participacion-finalizar-mentoria"), data=cierre)
        .status_code
        == HTTPStatus.FORBIDDEN
    )

    respuesta = propia.post(route("participacion-finalizar-mentoria"), data=cierre)

    assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
    assert respuesta.json()["finalizada_at"] is not None

    asignacion.refresh_from_db()

    assert asignacion.observaciones == "El equipo cumplió el plan."
    assert asignacion.enlace_evidencia == "https://example.com/acta"
