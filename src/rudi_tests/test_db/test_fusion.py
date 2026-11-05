from datetime import date

import pytest

from django.contrib.auth.models import Group

from api_auth.enums import ApiUserTypes
from api_auth.models import ApiUser
from api_exceptions.errors import ConflictError, ForbiddenError
from rudi_actividades.models import Actividad
from rudi_auth.enums import DuplicadoCriterioTypes, DuplicadoEstadoTypes
from rudi_auth.models import (
    FusionUsuario,
    IdentificadorUser,
    PosibleDuplicado,
    RudiUser,
)
from rudi_auth.services.duplicados import marcar_distintos, registrar_candidatos
from rudi_auth.services.fusion import fusionar, previsualizar_fusion
from rudi_catalogos.models import TipoIdentificador
from rudi_participacion.models import Inscripcion, Participacion
from rudi_profiles.models import DocenteProfile, MentorProfile
from rudi_tests.test_db.conftest import Mundo

########################################################################################

NACIMIENTO: date = date(2000, 5, 17)


def nombrar(persona: RudiUser, nombre: str, apellido: str) -> RudiUser:
    ApiUser.objects.filter(rudi=persona).update(first_name=nombre, last_name=apellido)
    RudiUser.objects.filter(pk=persona.pk).update(fecha_nacimiento=NACIMIENTO)

    return RudiUser.objects.get(pk=persona.pk)


def gestor(mundo: Mundo) -> ApiUser:
    mundo.admin.groups.add(  # ty: ignore[unresolved-attribute]
        Group.objects.get(name=ApiUserTypes.STAFF.value),
    )

    return ApiUser.objects.get(pk=mundo.admin.pk)


def fusionar_como(
    cuenta: ApiUser, conservado: RudiUser, absorbido: RudiUser
) -> FusionUsuario:
    return fusionar(
        absorbido_id=absorbido.pk,
        conservado_id=conservado.pk,
        cuenta=cuenta,
        motivo="Misma persona registrada dos veces.",
        qs=FusionUsuario.objects.all(),
    )


########################################################################################
# detección


def test_un_par_se_propone_una_sola_vez(mundo: Mundo) -> None:
    ana: RudiUser = nombrar(mundo.persona("ana"), "Ana María", "López")
    otra: RudiUser = nombrar(mundo.persona("ana2"), "Ana Maria", "Lopez")
    beto: RudiUser = nombrar(mundo.persona("beto"), "Roberto", "Pérez")

    for persona in (ana, otra, beto):
        MentorProfile.objects.create(user=persona)

    assert registrar_candidatos(ana.pk) == 1
    assert registrar_candidatos(otra.pk) == 0

    par: PosibleDuplicado = PosibleDuplicado.objects.get()

    assert par.criterio == DuplicadoCriterioTypes.NOMBRE_NACIMIENTO
    assert {par.user_a_id, par.user_b_id} == {ana.pk, otra.pk}  # ty: ignore[unresolved-attribute]

    marcar_distintos(
        cuenta=mundo.admin,
        motivo="Son gemelas.",
        posible_duplicado_id=par.pk,
        qs=PosibleDuplicado.objects.all(),
    )

    assert registrar_candidatos(ana.pk) == 0
    assert PosibleDuplicado.objects.get().estado == DuplicadoEstadoTypes.DISTINTOS

    with pytest.raises(ConflictError):
        marcar_distintos(
            cuenta=mundo.admin,
            motivo="Otra vez.",
            posible_duplicado_id=par.pk,
            qs=PosibleDuplicado.objects.all(),
        )


def test_el_mismo_documento_con_otro_tipo_es_candidato(mundo: Mundo) -> None:
    caro: RudiUser = mundo.persona("caro")
    dani: RudiUser = mundo.persona("dani")

    IdentificadorUser.objects.create(
        tipo=TipoIdentificador.objects.get(codigo="cedula"),
        user=caro,
        valor="001-170500-1000A",
    )
    IdentificadorUser.objects.create(
        tipo=TipoIdentificador.objects.get(codigo="pasaporte"),
        user=dani,
        valor="0011705001000A",
    )

    assert registrar_candidatos(caro.pk) == 1
    assert (
        PosibleDuplicado.objects.get().criterio == DuplicadoCriterioTypes.IDENTIFICADOR
    )


########################################################################################
# fusión


def test_la_fusion_traslada_y_anula_lo_repetido(mundo: Mundo) -> None:
    cuenta: ApiUser = gestor(mundo)

    ana: RudiUser = nombrar(mundo.persona("ana"), "Ana María", "López")
    otra: RudiUser = nombrar(mundo.persona("ana2"), "Ana Maria", "Lopez")
    registrar_candidatos(ana.pk)

    IdentificadorUser.objects.create(
        tipo=TipoIdentificador.objects.get(codigo="pasaporte"),
        user=otra,
        valor="P123456",
    )
    DocenteProfile.objects.create(cargo="Profesora", user=otra)
    MentorProfile.objects.create(user=ana)
    mentor_otra: MentorProfile = MentorProfile.objects.create(user=otra)

    comun: Actividad = mundo.actividad()
    primera: Participacion = mundo.participacion(comun, ana)
    segunda: Participacion = mundo.participacion(comun, otra)
    mundo.validar(primera)
    mundo.validar(segunda)

    abierta: Actividad = mundo.actividad()
    mundo.inscripcion(abierta, ana)
    repetida: Inscripcion = mundo.inscripcion(abierta, otra)

    propia: Actividad = mundo.actividad()
    solo_otra: Participacion = mundo.participacion(propia, otra)

    detalle: dict = previsualizar_fusion(
        absorbido_id=otra.pk,
        conservado_id=ana.pk,
        cuenta=cuenta,
        motivo="Vista previa.",
        qs=FusionUsuario.objects.all(),
    )

    assert detalle["anulados"]["participacion"] == [str(segunda.pk)]
    assert RudiUser.objects.get(pk=otra.pk).fusionado_en_id is None

    fusion: FusionUsuario = fusionar_como(cuenta, ana, otra)

    assert fusion.detalle["perfil"]["choques"] == [str(mentor_otra.pk)]  # ty: ignore[not-subscriptable]
    assert Participacion.objects.get(pk=segunda.pk).anulada_at is not None
    assert Inscripcion.objects.get(pk=repetida.pk).cerrada_at is not None
    assert Participacion.objects.get(pk=solo_otra.pk).user_id == ana.pk
    assert DocenteProfile.objects.get(cargo="Profesora").user_id == ana.pk
    assert IdentificadorUser.objects.get(valor="P123456").user_id == ana.pk

    absorbida: RudiUser = RudiUser.objects.select_related("estado", "user").get(
        pk=otra.pk,
    )

    assert absorbida.estado.codigo == "fusionada"  # ty: ignore[unresolved-attribute]
    assert absorbida.fusionado_en_id == ana.pk  # ty: ignore[unresolved-attribute]
    assert not absorbida.user.is_active  # ty: ignore[unresolved-attribute]
    assert PosibleDuplicado.objects.get().estado == DuplicadoEstadoTypes.FUSIONADOS

    with pytest.raises(ConflictError):
        fusionar_como(cuenta, ana, otra)


def test_la_fusion_exige_permiso_y_choques_resueltos(mundo: Mundo) -> None:
    ana: RudiUser = mundo.persona("ana")
    otra: RudiUser = mundo.persona("ana2")

    for persona in (ana, otra):
        MentorProfile.objects.create(user=persona)

    with pytest.raises(ForbiddenError):
        fusionar_como(mundo.admin, ana, otra)

    cuenta: ApiUser = gestor(mundo)

    comun: Actividad = mundo.actividad()
    mundo.participacion(comun, ana)
    mundo.participacion(comun, otra)

    with pytest.raises(ConflictError):
        fusionar_como(cuenta, ana, otra)

    assert not FusionUsuario.objects.exists()
