from typing import TYPE_CHECKING, Final

from django.conf import settings
from django.db.models import (
    RESTRICT,
    CharField,
    CheckConstraint,
    DateField,
    DateTimeField,
    ForeignKey,
    PositiveSmallIntegerField,
    Q,
    TextField,
    URLField,
    UniqueConstraint,
)
from pgtrigger import After, Before, Func, Insert, ReadOnly, Trigger, UpdateOf

from api_core.models.base import ApiProtectedModel
from api_utils.db import track_table
from api_utils.strings import normalize_trigger
from rudi_actividades.enums import EntregableSujetoTypes
from rudi_actividades.models import ActividadEntregable
from rudi_auth.models import RudiUser
from rudi_participacion.enums import (
    EntregaEstadoTypes,
    EntregaOrigenTypes,
    EntregaRevisionTypes,
)

from .fase import EquipoFase

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################

COHERENTE_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    entregable RECORD;
BEGIN
    SELECT fase_id, sujeto
    INTO entregable
    FROM {ActividadEntregable._meta.db_table}
    WHERE id = NEW.entregable_id;
    IF NOT FOUND THEN
        RAISE foreign_key_violation USING COLUMN = 'entregable_id';
    END IF;
    IF entregable.fase_id IS DISTINCT FROM (
        SELECT fase_id
        FROM {EquipoFase._meta.db_table}
        WHERE id = NEW.equipo_fase_id
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'entregable_id',
            MESSAGE = 'El entregable no pertenece a la fase del equipo.';
    END IF;
    IF (entregable.sujeto = '{EntregableSujetoTypes.PERSONA.value}')
    IS DISTINCT FROM (NEW.user_id IS NOT NULL) THEN
        RAISE check_violation
        USING
            COLUMN = 'user_id',
            MESSAGE = 'Solo los entregables por persona nombran a una persona.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

########################################################################################


@track_table()
class Entrega(ApiProtectedModel):
    equipo_fase = ForeignKey(
        on_delete=RESTRICT,
        related_name="entregas",
        to=EquipoFase,
    )

    entregable = ForeignKey(
        on_delete=RESTRICT,
        related_name="entregas",
        to=ActividadEntregable,
    )

    user = ForeignKey(
        null=True,
        on_delete=RESTRICT,
        related_name="entregas",
        to=RudiUser,
    )

    estado = CharField(
        db_default=EntregaEstadoTypes.PENDIENTE,
        default=EntregaEstadoTypes.PENDIENTE,
        max_length=20,
    )

    fecha_entrega = DateField(null=True)

    dispensada_at = DateTimeField(null=True)

    justificacion = TextField(db_default="", default="")

    class Meta(ApiProtectedModel.Meta):  # ty: ignore[invalid-attribute-override]
        constraints: Sequence[CheckConstraint | UniqueConstraint] = (
            CheckConstraint(
                condition=Q(estado__in=EntregaEstadoTypes.values),
                name="chk_%(class)s_estado",
            ),
            CheckConstraint(
                condition=(
                    ~Q(estado=EntregaEstadoTypes.NO_APLICA) | ~Q(justificacion="")
                ),
                name="chk_%(class)s_no_aplica",
            ),
            UniqueConstraint(
                fields=["equipo_fase", "entregable", "user"],
                name="unq_%(class)s_sujeto",
                nulls_distinct=False,
            ),
        )

        triggers: Sequence[Trigger] = (
            *ApiProtectedModel.Meta.triggers,
            ReadOnly(
                fields=["entregable", "equipo_fase", "user"],
                name="trg_readonly_sujeto",
            ),
            Trigger(
                func=COHERENTE_TRIGGER,
                name="trg_entrega_coherente",
                operation=Insert,
                when=Before,
            ),
        )


########################################################################################

NUMERO_TRIGGER: Final[str] = normalize_trigger("""
BEGIN
    PERFORM 1
    FROM {meta.db_table}
    WHERE entrega_id = NEW.entrega_id
    FOR UPDATE;
    SELECT coalesce(max(numero), 0) + 1
    INTO NEW.numero
    FROM {meta.db_table}
    WHERE entrega_id = NEW.entrega_id;
    RETURN NEW;
END;
""")

RECIBIDA_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    UPDATE {Entrega._meta.db_table}
    SET
        estado = '{EntregaEstadoTypes.ENTREGADO.value}',
        fecha_entrega = NEW.fecha_recepcion
    WHERE id = NEW.entrega_id;
    RETURN NULL;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

REVISADA_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    IF EXISTS (
        SELECT 1
        FROM {{meta.db_table}}
        WHERE entrega_id = NEW.entrega_id
        AND numero > NEW.numero
    ) THEN
        RETURN NULL;
    END IF;
    IF NEW.revision <> '' THEN
        UPDATE {Entrega._meta.db_table}
        SET estado = NEW.revision
        WHERE id = NEW.entrega_id;
    ELSIF NEW.observacion_mentor <> '' THEN
        UPDATE {Entrega._meta.db_table}
        SET estado = '{EntregaEstadoTypes.EN_REVISION.value}'
        WHERE id = NEW.entrega_id;
    END IF;
    RETURN NULL;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

########################################################################################


@track_table()
class EntregaVersion(ApiProtectedModel):
    entrega = ForeignKey(
        on_delete=RESTRICT,
        related_name="versiones",
        to=Entrega,
    )

    numero = PositiveSmallIntegerField(db_default=1)

    enlace = URLField(max_length=500)

    origen = CharField(
        db_default=EntregaOrigenTypes.AUTOSERVICIO,
        default=EntregaOrigenTypes.AUTOSERVICIO,
        max_length=20,
    )

    fecha_recepcion = DateField()

    registrada_por = ForeignKey(
        null=True,
        on_delete=RESTRICT,
        related_name="versiones_registradas",
        to=settings.AUTH_USER_MODEL,
    )

    observacion = TextField(db_default="", default="")

    observacion_mentor = TextField(db_default="", default="")

    revision = CharField(db_default="", default="", max_length=20)
    revisada_por = ForeignKey(
        null=True,
        on_delete=RESTRICT,
        related_name="versiones_revisadas",
        to=settings.AUTH_USER_MODEL,
    )
    revisada_at = DateTimeField(null=True)
    observacion_revision = TextField(db_default="", default="")

    class Meta(ApiProtectedModel.Meta):  # ty: ignore[invalid-attribute-override]
        constraints: Sequence[CheckConstraint | UniqueConstraint] = (
            CheckConstraint(
                condition=Q(origen__in=EntregaOrigenTypes.values),
                name="chk_%(class)s_origen",
            ),
            CheckConstraint(
                condition=(
                    Q(revision="", revisada_at__isnull=True)
                    | Q(
                        revision__in=EntregaRevisionTypes.values,
                        revisada_at__isnull=False,
                    )
                ),
                name="chk_%(class)s_revision",
            ),
            UniqueConstraint(
                fields=["entrega", "numero"],
                name="unq_%(class)s_numero",
            ),
        )

        triggers: Sequence[Trigger] = (
            *ApiProtectedModel.Meta.triggers,
            ReadOnly(
                fields=["enlace", "entrega", "fecha_recepcion", "numero", "origen"],
                name="trg_readonly_recepcion",
            ),
            Trigger(
                func=Func(NUMERO_TRIGGER),
                name="trg_entregaversion_numero",
                operation=Insert,
                when=Before,
            ),
            Trigger(
                func=RECIBIDA_TRIGGER,
                name="trg_entregaversion_recibida",
                operation=Insert,
                when=After,
            ),
            Trigger(
                func=Func(REVISADA_TRIGGER),
                name="trg_entregaversion_revisada",
                operation=UpdateOf("observacion_mentor", "revision"),
                when=After,
            ),
        )
