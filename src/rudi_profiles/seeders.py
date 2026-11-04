from typing import TYPE_CHECKING, Final

from api_core.seeding import register_structural
from rudi_profiles.models import Carrera, Facultad

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################

FACULTADES: Final[Sequence[tuple[str, str]]] = (
    ("FO", "Facultad de Odontología"),
    ("FCM", "Facultad de Ciencias Médicas"),
    ("FMDCC", "Facultad de Marketing, Diseño y Ciencias de la Comunicación"),
    ("FCAE", "Facultad de Ciencias Administrativas y Económicas"),
    ("FIA", "Facultad de Ingeniería y Arquitectura"),
    (
        "FCJHRI",
        "Facultad de Ciencias Jurídicas, Humanidades y Relaciones Internacionales",
    ),
    ("UAMC", "UAM College"),
)

CARRERAS: Final[dict[str, Sequence[tuple[str, str, int]]]] = {
    "FO": (("odontologia", "Odontología", 5),),
    "FCM": (
        ("medicina", "Medicina", 5),
        ("psicologia", "Psicología", 5),
        ("nutricion", "Nutrición", 4),
    ),
    "FMDCC": (
        ("marketing_publicidad", "Marketing y Publicidad", 4),
        ("diseno_comunicacion_visual", "Diseño y Comunicación Visual", 4),
        (
            "comunicacion_relaciones_publicas",
            "Comunicación y Relaciones Públicas",
            4,
        ),
    ),
    "FCAE": (
        ("administracion_empresas", "Administración de Empresas", 4),
        ("contabilidad_finanzas", "Contabilidad y Finanzas", 5),
        ("economia_empresarial", "Economía Empresarial", 5),
        ("negocios_internacionales", "Negocios Internacionales", 5),
    ),
    "FIA": (
        ("arquitectura", "Arquitectura", 5),
        ("ingenieria_civil", "Ingeniería Civil", 5),
        ("ingenieria_industrial", "Ingeniería Industrial", 5),
        ("ingenieria_sistemas", "Ingeniería en Sistemas de Información", 5),
    ),
    "FCJHRI": (
        ("derecho", "Derecho", 4),
        (
            "diplomacia_relaciones_internacionales",
            "Diplomacia y Relaciones Internacionales",
            5,
        ),
    ),
    "UAMC": (
        ("global_management", "Global Management", 4),
        ("global_finance", "Global Finance", 4),
        ("strategic_marketing", "Strategic Marketing", 4),
        ("international_development", "International Development", 4),
    ),
}

########################################################################################


@register_structural(app_label="rudiprofiles", name="academia")
def seed_academia() -> None:
    for abreviacion, etiqueta in FACULTADES:
        facultad, _ = Facultad.objects.get_or_create(
            codigo=abreviacion.lower(),
            defaults={"abreviacion": abreviacion, "etiqueta": etiqueta},
        )

        for codigo, nombre, duracion in CARRERAS.get(abreviacion, ()):
            Carrera.objects.get_or_create(
                codigo=codigo,
                defaults={
                    "duracion": duracion,
                    "etiqueta": nombre,
                    "facultad": facultad,
                },
            )
