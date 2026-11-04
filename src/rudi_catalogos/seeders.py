from typing import TYPE_CHECKING, Final

from api_core.seeding import register_structural
from rudi_catalogos.enums import ParametroGrupoTypes, ParametroTypes
from rudi_catalogos.models import Parametro, TipoIdentificador

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################

DOMINIO_INSTITUCIONAL: Final[str] = "uamv.edu.ni"

PARAMETROS: Final[Sequence[dict]] = (
    {
        "codigo": "vigencia.recuperacion",
        "descripcion": "Vigencia del enlace de recuperación de contraseña.",
        "grupo": ParametroGrupoTypes.VIGENCIA,
        "tipo": ParametroTypes.TIME,
        "valor": "PT2H",
    },
    {
        "codigo": "vigencia.invitacion",
        "descripcion": "Vigencia del enlace de invitación administrativa.",
        "grupo": ParametroGrupoTypes.VIGENCIA,
        "tipo": ParametroTypes.TIME,
        "valor": "P7D",
    },
    {
        "codigo": "vigencia.propuesta_mentoria",
        "descripcion": "Plazo para responder una propuesta de mentoría.",
        "grupo": ParametroGrupoTypes.VIGENCIA,
        "tipo": ParametroTypes.TIME,
        "valor": "P7D",
    },
    {
        "codigo": "registro.dominio_institucional",
        "descripcion": "Dominio de correo exigido a los estudiantes de la UAM.",
        "grupo": ParametroGrupoTypes.REGISTRO,
        "tipo": ParametroTypes.STR,
        "valor": DOMINIO_INSTITUCIONAL,
    },
)

TIPOS_IDENTIFICADOR: Final[Sequence[dict]] = (
    {
        "codigo": "cedula",
        "etiqueta": "Cédula",
        "regex": r"^[0-9]{3}[0-9]{6}[0-9]{4}[A-Z]$",
    },
    {
        "codigo": "pasaporte",
        "etiqueta": "Pasaporte",
    },
    {
        "codigo": "carnet_uam",
        "etiqueta": "Carné UAM",
        "is_institucional": True,
    },
)

########################################################################################


@register_structural(app_label="rudicatalogos", name="catalogos")
def seed_catalogos() -> None:
    for fields in PARAMETROS:
        Parametro.objects.get_or_create(codigo=fields["codigo"], defaults=fields)

    for fields in TIPOS_IDENTIFICADOR:
        TipoIdentificador.objects.get_or_create(
            codigo=fields["codigo"],
            defaults=fields,
        )
