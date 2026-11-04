from typing import TYPE_CHECKING, Final

from django.db.models import (
    RESTRICT,
    BooleanField,
    CharField,
    CheckConstraint,
    DateField,
    F,
    ForeignKey,
    PositiveSmallIntegerField,
    Q,
    TextField,
    UniqueConstraint,
)
from django.db.models.functions import Upper
from pgtrigger import Before, Insert, Trigger, Update

from api_core.models.base import ApiSoftDeleteModel
from api_utils.db import ImmutableUnaccent, track_table
from api_utils.strings import normalize_trigger
from rudi_actividades.enums import EntregableSujetoTypes
from rudi_core.triggers import catalogo_activo_trigger
from rudi_estados.models import EstadoActividad

from .actividad import Actividad

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################

CERRADA_CHECK: Final[str] = f"""
    IF EXISTS (
        SELECT 1
        FROM {Actividad._meta.db_table} AS actividad
        JOIN {EstadoActividad._meta.db_table} AS estado
        ON estado.id = actividad.estado_id
        WHERE actividad.id = actividad_ref
        AND estado.codigo IN ('cancelada', 'finalizada')
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'actividad_id',
            MESSAGE = 'Las fases de una actividad cerrada no se editan.';
    END IF;
    RETURN NEW;
"""  # ruff: ignore[hardcoded-sql-expression, private-member-access]

FASE_EDITABLE_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    actividad_ref uuid := NEW.actividad_id;
BEGIN
    {CERRADA_CHECK}
END;
""")

########################################################################################


@track_table()
class ActividadFase(ApiSoftDeleteModel):
    actividad = ForeignKey(
        on_delete=RESTRICT,
        related_name="fases",
        to=Actividad,
    )

    orden = PositiveSmallIntegerField()
    nombre = CharField(max_length=120)
    descripcion = TextField(db_default="", default="")

    fecha_inicio = DateField(null=True)
    fecha_fin = DateField(null=True)

    requiere_observacion_mentor = BooleanField(db_default=False, default=False)

    class Meta(ApiSoftDeleteModel.Meta):  # ty: ignore[invalid-attribute-override]
        constraints: Sequence[CheckConstraint | UniqueConstraint] = (
            CheckConstraint(
                condition=Q(orden__gte=1),
                name="chk_%(class)s_orden",
            ),
            CheckConstraint(
                condition=Q(nombre__len__gte=2),
                name="chk_%(class)s_nombre",
            ),
            CheckConstraint(
                condition=(
                    Q(fecha_inicio__isnull=True)
                    | Q(fecha_fin__isnull=True)
                    | Q(fecha_fin__gte=F("fecha_inicio"))
                ),
                name="chk_%(class)s_fechas",
            ),
            UniqueConstraint(
                condition=Q(is_active=True),
                fields=["actividad", "orden"],
                name="unq_%(class)s_orden",
            ),
            UniqueConstraint(
                F("actividad"),
                Upper(ImmutableUnaccent("nombre")),
                condition=Q(is_active=True),
                name="unq_%(class)s_nombre",
            ),
        )

        triggers: Sequence[Trigger] = (
            *ApiSoftDeleteModel.Meta.triggers,
            Trigger(
                func=FASE_EDITABLE_TRIGGER,
                name="trg_actividadfase_editable",
                operation=(Insert | Update),
                when=Before,
            ),
        )


########################################################################################

ENTREGABLE_EDITABLE_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    actividad_ref uuid;
BEGIN
    SELECT actividad_id
    INTO actividad_ref
    FROM {ActividadFase._meta.db_table}
    WHERE id = NEW.fase_id;
    {CERRADA_CHECK}
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

########################################################################################


@track_table()
class ActividadEntregable(ApiSoftDeleteModel):
    fase = ForeignKey(
        on_delete=RESTRICT,
        related_name="entregables",
        to=ActividadFase,
    )

    orden = PositiveSmallIntegerField()
    nombre = CharField(max_length=120)
    descripcion = TextField(db_default="", default="")
    criterio_revision = TextField(db_default="", default="")

    fecha_limite = DateField(null=True)

    is_obligatorio = BooleanField(db_default=True, default=True)

    sujeto = CharField(
        db_default=EntregableSujetoTypes.EQUIPO,
        default=EntregableSujetoTypes.EQUIPO,
        max_length=20,
    )

    class Meta(ApiSoftDeleteModel.Meta):  # ty: ignore[invalid-attribute-override]
        constraints: Sequence[CheckConstraint | UniqueConstraint] = (
            CheckConstraint(
                condition=Q(orden__gte=1),
                name="chk_%(class)s_orden",
            ),
            CheckConstraint(
                condition=Q(nombre__len__gte=2),
                name="chk_%(class)s_nombre",
            ),
            CheckConstraint(
                condition=Q(sujeto__in=EntregableSujetoTypes.values),
                name="chk_%(class)s_sujeto",
            ),
            UniqueConstraint(
                condition=Q(is_active=True),
                fields=["fase", "orden"],
                name="unq_%(class)s_orden",
            ),
            UniqueConstraint(
                F("fase"),
                Upper(ImmutableUnaccent("nombre")),
                condition=Q(is_active=True),
                name="unq_%(class)s_nombre",
            ),
        )

        triggers: Sequence[Trigger] = (
            *ApiSoftDeleteModel.Meta.triggers,
            catalogo_activo_trigger(
                catalogos={"fase_id": ActividadFase},
                entidad="actividadentregable",
            ),
            Trigger(
                func=ENTREGABLE_EDITABLE_TRIGGER,
                name="trg_actividadentregable_editable",
                operation=(Insert | Update),
                when=Before,
            ),
        )
