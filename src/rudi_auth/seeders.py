from typing import TYPE_CHECKING, Final

from django.apps import apps
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission
from django.db.models import Q

from api_auth.enums import ApiUserTypes, PermissionTypes
from api_core.seeding import register_structural
from rudi_catalogos.enums import MotivoAmbitoTypes
from rudi_catalogos.models import Motivo

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

########################################################################################

OPERATIVOS: Final[Mapping[str, Sequence[str]]] = {
    "rudiauth": ("posibleduplicado",),
    "rudiactividades": (
        "actividad",
        "actividadentregable",
        "actividadfase",
        "actividadresponsable",
        "programa",
    ),
    "rudiparticipacion": (
        "asignacionmentor",
        "entrega",
        "entregaversion",
        "equipo",
        "equipofase",
        "equipofaseintegrante",
        "equipomiembro",
        "inscripcion",
        "participacion",
        "reconocimiento",
    ),
    "rudiportafolio": (
        "propuesta",
        "propuestaactividad",
        "propuestaintegrante",
    ),
    "rudiprofiles": (
        "docenteprofile",
        "estudiantecarrera",
        "estudianteprofile",
        "externoprofile",
        "mentorareaexperiencia",
        "mentorcertificacion",
        "mentorprofile",
    ),
    "rudipuntos": ("movimientopunto",),
}

ESCRITURA: Final[Sequence[str]] = (PermissionTypes.ADD, PermissionTypes.CHANGE)

ESPECIALES: Final[Mapping[str, Sequence[str]]] = {
    "rudiauth": ("add_fusionusuario", "merge_rudiuser"),
}

MOTIVO_FUSION: Final[str] = "fusion_duplicado"

AMBITOS_FUSION: Final[Sequence[str]] = (
    MotivoAmbitoTypes.CANCEL_INSCRIPCION,
    MotivoAmbitoTypes.NULL_PARTICIPACION,
)

########################################################################################


@register_structural(
    app_label="rudiauth",
    name="permisos_personal",
    depends_on=(("apiauth", "groups_and_permissions"),),
)
def seed_permisos_personal() -> None:
    for app_config in apps.get_app_configs():
        if app_config.label.startswith("rudi"):
            create_permissions(app_config, verbosity=0)

    permisos: Q = Q(
        codename__startswith=f"{PermissionTypes.VIEW}_",
        content_type__app_label__startswith="rudi",
    )

    for app_label, modelos in OPERATIVOS.items():
        permisos |= Q(
            codename__in=[f"{a}_{m}" for a in ESCRITURA for m in modelos],
            content_type__app_label=app_label,
        )

    for app_label, codenames in ESPECIALES.items():
        permisos |= Q(codename__in=codenames, content_type__app_label=app_label)

    Group.objects.get(name=ApiUserTypes.STAFF.value).permissions.set(
        Permission.objects.filter(permisos),
    )


########################################################################################


@register_structural(app_label="rudiauth", name="motivos_fusion")
def seed_motivos_fusion() -> None:
    for ambito in AMBITOS_FUSION:
        Motivo.objects.get_or_create(
            ambito=ambito,
            codigo=MOTIVO_FUSION,
            defaults={"etiqueta": "Fusión de registros duplicados"},
        )
