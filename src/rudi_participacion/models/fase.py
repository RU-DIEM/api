from typing import TYPE_CHECKING, Final

from django.conf import settings
from django.db.models import (
    RESTRICT,
    BooleanField,
    CheckConstraint,
    DateField,
    DateTimeField,
    ForeignKey,
    Q,
    TextField,
    UniqueConstraint,
)
from pgtrigger import Before, Func, Insert, Trigger, UpdateOf

from api_core.models.base import ApiProtectedModel
from api_utils.db import track_table
from api_utils.strings import normalize_trigger
from rudi_actividades.models import Actividad, ActividadFase
from rudi_auth.models import RudiUser
from rudi_catalogos.enums import MotivoAmbitoTypes
from rudi_catalogos.models import Motivo
from rudi_estados.models import (
    EstadoActividad,
    EstadoEquipoFase,
    TransicionEstadoEquipoFase,
)
from rudi_estados.triggers import estado_lifecycle_triggers, motivo_ambito_trigger
from rudi_participacion.enums import EntregaEstadoTypes, EquipoFaseRevisionTypes

from .equipo import Equipo, EquipoMiembro

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################

APROBADOS: Final[str] = "('aprobada', 'aprobada_excepcion')"

COHERENTE_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    fase RECORD;
    equipo_actividad uuid;
BEGIN
    SELECT actividad_id, is_active
    INTO fase
    FROM {ActividadFase._meta.db_table}
    WHERE id = NEW.fase_id;
    IF NOT FOUND THEN
        RAISE foreign_key_violation USING COLUMN = 'fase_id';
    END IF;
    SELECT actividad_id
    INTO equipo_actividad
    FROM {Equipo._meta.db_table}
    WHERE id = NEW.equipo_id;
    IF fase.actividad_id IS DISTINCT FROM equipo_actividad THEN
        RAISE check_violation
        USING
            COLUMN = 'fase_id',
            MESSAGE = 'La fase no pertenece a la actividad del equipo.';
    END IF;
    IF TG_OP = 'INSERT' AND NOT fase.is_active THEN
        RAISE check_violation
        USING
            COLUMN = 'fase_id',
            MESSAGE = 'La fase está desactivada.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

VIGENTE_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM {Equipo._meta.db_table} AS equipo
        JOIN {Actividad._meta.db_table} AS actividad
        ON actividad.id = equipo.actividad_id
        JOIN {EstadoActividad._meta.db_table} AS estado
        ON estado.id = actividad.estado_id
        WHERE equipo.id = NEW.equipo_id
        AND estado.codigo IN ('en_curso', 'publicada')
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'equipo_id',
            MESSAGE = 'La actividad del equipo no está publicada ni en curso.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

SECUENCIA_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    anterior RECORD;
    orden_nuevo smallint;
    orden_esperado smallint;
BEGIN
    SELECT orden
    INTO orden_nuevo
    FROM {ActividadFase._meta.db_table}
    WHERE id = NEW.fase_id;
    SELECT fase.orden, estado.codigo
    INTO anterior
    FROM {{meta.db_table}} AS previa
    JOIN {ActividadFase._meta.db_table} AS fase
    ON fase.id = previa.fase_id
    JOIN {EstadoEquipoFase._meta.db_table} AS estado
    ON estado.id = previa.estado_id
    WHERE previa.equipo_id = NEW.equipo_id
    ORDER BY fase.orden DESC
    LIMIT 1;
    IF FOUND AND anterior.codigo NOT IN {APROBADOS} THEN
        RAISE check_violation
        USING
            COLUMN = 'fase_id',
            MESSAGE = 'El equipo no ha aprobado su fase anterior.';
    END IF;
    SELECT min(siguiente.orden)
    INTO orden_esperado
    FROM {ActividadFase._meta.db_table} AS siguiente
    WHERE siguiente.actividad_id = (
        SELECT actividad_id
        FROM {ActividadFase._meta.db_table}
        WHERE id = NEW.fase_id
    )
    AND siguiente.is_active
    AND (anterior.orden IS NULL OR siguiente.orden > anterior.orden);
    IF orden_nuevo IS DISTINCT FROM orden_esperado THEN
        RAISE check_violation
        USING
            COLUMN = 'fase_id',
            MESSAGE = 'El equipo solo avanza a la siguiente fase.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

CIERRE_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    terminal boolean;
BEGIN
    SELECT estado.terminal
    INTO terminal
    FROM {EstadoEquipoFase._meta.db_table} AS estado
    WHERE estado.id = NEW.estado_id;
    IF terminal AND NEW.cerrada_at IS NULL THEN
        NEW.cerrada_at = clock_timestamp();
    ELSIF NOT terminal THEN
        NEW.cerrada_at = NULL;
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

########################################################################################


@track_table()
class EquipoFase(ApiProtectedModel):
    equipo = ForeignKey(
        on_delete=RESTRICT,
        related_name="fases",
        to=Equipo,
    )

    fase = ForeignKey(
        on_delete=RESTRICT,
        related_name="equipos",
        to=ActividadFase,
    )

    estado = ForeignKey(
        on_delete=RESTRICT,
        related_name="equipo_fases",
        to=EstadoEquipoFase,
    )

    cerrada_at = DateTimeField(null=True)

    plazo = DateField(null=True)
    revision_el = DateField(null=True)

    observacion_mentor = TextField(db_default="", default="")
    mentor_observo_at = DateTimeField(null=True)

    observacion = TextField(db_default="", default="")
    decidida_por = ForeignKey(
        null=True,
        on_delete=RESTRICT,
        related_name="fases_decididas",
        to=settings.AUTH_USER_MODEL,
    )
    decidida_at = DateTimeField(null=True)

    condiciones = TextField(db_default="", default="")
    condiciones_vencen = DateField(null=True)

    motivo = ForeignKey(
        null=True,
        on_delete=RESTRICT,
        related_name="equipo_fases",
        to=Motivo,
    )
    motivo_descripcion = TextField(db_default="", default="")

    class Meta(ApiProtectedModel.Meta):  # ty: ignore[invalid-attribute-override]
        constraints: Sequence[CheckConstraint | UniqueConstraint] = (
            CheckConstraint(
                condition=(
                    Q(condiciones="", condiciones_vencen__isnull=True)
                    | ~Q(condiciones="")
                ),
                name="chk_%(class)s_condiciones",
            ),
            UniqueConstraint(
                fields=["equipo", "fase"],
                name="unq_%(class)s_par",
            ),
            UniqueConstraint(
                condition=Q(cerrada_at__isnull=True),
                fields=["equipo"],
                name="unq_%(class)s_abierta",
            ),
        )

        triggers: Sequence[Trigger] = (
            *ApiProtectedModel.Meta.triggers,
            *estado_lifecycle_triggers(
                entidad="equipofase",
                model=EstadoEquipoFase,
                transicion_model=TransicionEstadoEquipoFase,
            ),
            motivo_ambito_trigger(
                ambitos=(
                    MotivoAmbitoTypes.EXCEPCION_FASE,
                    MotivoAmbitoTypes.NO_CONTINUA_EQUIPO,
                    MotivoAmbitoTypes.PAUSA_FASE,
                ),
                descripcion_field="motivo_descripcion",
                entidad="equipofase",
                motivo_table=Motivo._meta.db_table,  # ruff: ignore[private-member-access]
            ),
            Trigger(
                func=COHERENTE_TRIGGER,
                name="trg_equipofase_actividad_coherente",
                operation=(Insert | UpdateOf("equipo_id", "fase_id")),
                when=Before,
            ),
            Trigger(
                func=VIGENTE_TRIGGER,
                name="trg_equipofase_actividad_vigente",
                operation=Insert,
                when=Before,
            ),
            Trigger(
                func=Func(SECUENCIA_TRIGGER),
                name="trg_equipofase_secuencia",
                operation=Insert,
                when=Before,
            ),
            Trigger(
                func=CIERRE_TRIGGER,
                name="trg_equipofase_cierre",
                operation=(Insert | UpdateOf("estado_id")),
                when=Before,
            ),
        )

    @property
    def vigentes(self) -> list:
        return [
            entrega
            for entrega in self.entregas.all()  # ty: ignore[unresolved-attribute]
            if entrega.entregable.is_active
            and entrega.estado != EntregaEstadoTypes.NO_APLICA
        ]

    @property
    def total(self) -> int:
        return len(self.vigentes)

    @property
    def entregados(self) -> int:
        return sum(e.estado != EntregaEstadoTypes.PENDIENTE for e in self.vigentes)

    @property
    def aprobados(self) -> int:
        return sum(e.estado == EntregaEstadoTypes.APROBADO for e in self.vigentes)

    @property
    def revision(self) -> EquipoFaseRevisionTypes:
        exigidas: list = [
            e
            for e in self.vigentes
            if e.entregable.is_obligatorio and e.dispensada_at is None
        ]

        if all(e.estado == EntregaEstadoTypes.APROBADO for e in exigidas):
            return EquipoFaseRevisionTypes.LISTA_DECISION

        if all(e.estado != EntregaEstadoTypes.PENDIENTE for e in exigidas):
            return EquipoFaseRevisionTypes.LISTA_REVISION

        return EquipoFaseRevisionTypes.EN_PROGRESO


########################################################################################

MIEMBRO_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM {EquipoMiembro._meta.db_table} AS miembro
        WHERE miembro.user_id = NEW.user_id
        AND miembro.equipo_id = (
            SELECT equipo_id
            FROM {EquipoFase._meta.db_table}
            WHERE id = NEW.equipo_fase_id
        )
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'user_id',
            MESSAGE = 'La persona no ha sido miembro del equipo.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

########################################################################################


@track_table()
class EquipoFaseIntegrante(ApiProtectedModel):
    equipo_fase = ForeignKey(
        on_delete=RESTRICT,
        related_name="integrantes",
        to=EquipoFase,
    )

    user = ForeignKey(
        on_delete=RESTRICT,
        related_name="fases_integradas",
        to=RudiUser,
    )

    participo = BooleanField(db_default=True, default=True)

    class Meta(ApiProtectedModel.Meta):  # ty: ignore[invalid-attribute-override]
        constraints: Sequence[UniqueConstraint] = (
            UniqueConstraint(
                fields=["equipo_fase", "user"],
                name="unq_%(class)s_par",
            ),
        )

        triggers: Sequence[Trigger] = (
            *ApiProtectedModel.Meta.triggers,
            Trigger(
                func=MIEMBRO_TRIGGER,
                name="trg_equipofaseintegrante_miembro",
                operation=(Insert | UpdateOf("user_id")),
                when=Before,
            ),
        )
