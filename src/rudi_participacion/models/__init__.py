# ruff: file-ignore[non-empty-init-module]

from typing import TYPE_CHECKING

from pgtrigger import (
    After,
    Before,
    Insert,
    Trigger,
    UpdateOf,
    register as register_trigger,
)

from api_utils.strings import normalize_trigger
from rudi_actividades.enums import EntregableSujetoTypes
from rudi_actividades.models import Actividad, ActividadEntregable, ActividadFase
from rudi_core.triggers import como_actor
from rudi_estados.enums import ActorTypes
from rudi_estados.models import (
    EstadoActividad,
    EstadoEquipoFase,
    EstadoInscripcion,
    TransicionEstadoInscripcion,
)
from rudi_participacion.enums import EntregaEstadoTypes

from .asignacion import AsignacionMentor
from .entrega import Entrega, EntregaVersion
from .equipo import VIVO, Equipo, EquipoMiembro
from .fase import EquipoFase, EquipoFaseIntegrante
from .inscripcion import Inscripcion
from .participacion import Participacion, Reconocimiento

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Final

########################################################################################

__all__: Sequence[str] = (
    "AsignacionMentor",
    "Entrega",
    "EntregaVersion",
    "Equipo",
    "EquipoFase",
    "EquipoFaseIntegrante",
    "EquipoMiembro",
    "Inscripcion",
    "Participacion",
    "Reconocimiento",
)

########################################################################################

CIERRE_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    IF OLD.cerrada_at IS NULL AND NEW.cerrada_at IS NOT NULL AND EXISTS (
        SELECT 1
        FROM {Participacion._meta.db_table}
        WHERE inscripcion_id = NEW.id
        AND validada_at IS NOT NULL
        AND anulada_at IS NULL
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'cerrada_at',
            MESSAGE = 'No se cierra una inscripción con una participación validada.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

PROMOVER_TRIGGER: Final[str] = normalize_trigger("""
BEGIN
    IF (NEW.cupo IS NULL AND OLD.cupo IS NOT NULL) OR NEW.cupo > OLD.cupo THEN
        PERFORM rudi_promover_espera(NEW.id);
    END IF;
    RETURN NULL;
END;
""")

CERRAR_INSCRIPCION: Final[str] = como_actor(
    ActorTypes.SYS.value,
    f"""
        UPDATE {Inscripcion._meta.db_table}
        SET
            estado_id = destino,
            cerrada_at = NEW.cancelada_at,
            motivo_id = NEW.motivo_id,
            motivo_descripcion = NEW.motivo_descripcion,
            posicion_espera = NULL
        WHERE id = inscripcion.id;
    """,  # ruff: ignore[hardcoded-sql-expression, private-member-access]
)

# a cancelled activity closes every live inscription through the transition the
# catalog declares for `sistema` into a terminal state that frees the seat; with
# none declared, the cancellation fails instead of leaving inscriptions alive
CANCELAR_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    inscripcion RECORD;
    destino uuid;
    actor_previo text;
BEGIN
    IF OLD.cancelada_at IS NOT NULL OR NEW.cancelada_at IS NULL THEN
        RETURN NULL;
    END IF;
    FOR inscripcion IN
        SELECT id, estado_id
        FROM {Inscripcion._meta.db_table}
        WHERE actividad_id = NEW.id
        AND cerrada_at IS NULL
        ORDER BY posicion_espera NULLS FIRST
    LOOP
        SELECT transicion.to_estado_id
        INTO destino
        FROM {TransicionEstadoInscripcion._meta.db_table}
        AS transicion
        JOIN {EstadoInscripcion._meta.db_table}
        AS estado
        ON estado.id = transicion.to_estado_id
        WHERE transicion.from_estado_id = inscripcion.estado_id
        AND transicion.actor = '{ActorTypes.SYS.value}'
        AND transicion.is_active
        AND estado.is_active
        AND estado.terminal
        AND NOT estado.consume_cupo
        ORDER BY estado.codigo
        LIMIT 1;
        IF NOT FOUND THEN
            RAISE check_violation
            USING
                COLUMN = 'cancelada_at',
                MESSAGE = 'No hay una transición de sistema que cierre las inscripciones.';
        END IF;
        {CERRAR_INSCRIPCION}
    END LOOP;
    RETURN NULL;
END;
""")  # ruff: ignore[hardcoded-sql-expression, line-too-long, private-member-access]

########################################################################################

register_trigger(
    Trigger(
        func=CIERRE_TRIGGER,
        name="trg_inscripcion_cierre_bloqueado",
        operation=UpdateOf("cerrada_at"),
        when=Before,
    ),
)(Inscripcion)

register_trigger(
    Trigger(
        func=CANCELAR_TRIGGER,
        name="trg_actividad_cancelar_inscripciones",
        operation=UpdateOf("cancelada_at"),
        when=After,
    ),
    Trigger(
        func=PROMOVER_TRIGGER,
        name="trg_actividad_promover_espera",
        operation=UpdateOf("cupo"),
        when=After,
    ),
)(Actividad)


########################################################################################


def crear_entregas(equipo_fase: str, filtro: str) -> str:
    return f"""
        INSERT INTO {Entrega._meta.db_table} (equipo_fase_id, entregable_id, user_id)
        SELECT abierta.id, entregable.id, NULL
        FROM {equipo_fase} AS abierta
        JOIN {ActividadEntregable._meta.db_table} AS entregable
        ON entregable.fase_id = abierta.fase_id
        WHERE entregable.is_active
        AND entregable.sujeto = '{EntregableSujetoTypes.EQUIPO.value}'
        AND {filtro}
        UNION ALL
        SELECT abierta.id, entregable.id, miembro.user_id
        FROM {equipo_fase} AS abierta
        JOIN {ActividadEntregable._meta.db_table} AS entregable
        ON entregable.fase_id = abierta.fase_id
        JOIN {EquipoMiembro._meta.db_table} AS miembro
        ON miembro.equipo_id = abierta.equipo_id
        AND miembro.retirado_at IS NULL
        WHERE entregable.is_active
        AND entregable.sujeto = '{EntregableSujetoTypes.PERSONA.value}'
        AND {filtro}
        ON CONFLICT DO NOTHING;
    """  # ruff: ignore[hardcoded-sql-expression, private-member-access]


ENTREGAS_FASE_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    {crear_entregas("(SELECT NEW.id AS id, NEW.fase_id AS fase_id, NEW.equipo_id AS equipo_id)", "true")}
    RETURN NULL;
END;
""")  # ruff: ignore[line-too-long]

ENTREGAS_ENTREGABLE_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    {crear_entregas(f"(SELECT id, fase_id, equipo_id FROM {EquipoFase._meta.db_table} WHERE cerrada_at IS NULL AND fase_id = NEW.fase_id)", "entregable.id = NEW.id")}
    RETURN NULL;
END;
""")  # ruff: ignore[hardcoded-sql-expression, line-too-long, private-member-access]

APROBABLE_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    destino text;
    requiere boolean;
BEGIN
    SELECT codigo
    INTO destino
    FROM {EstadoEquipoFase._meta.db_table}
    WHERE id = NEW.estado_id;
    IF destino <> 'aprobada' THEN
        RETURN NEW;
    END IF;
    IF EXISTS (
        SELECT 1
        FROM {Entrega._meta.db_table} AS entrega
        JOIN {ActividadEntregable._meta.db_table} AS entregable
        ON entregable.id = entrega.entregable_id
        WHERE entrega.equipo_fase_id = NEW.id
        AND entregable.is_active
        AND entregable.is_obligatorio
        AND entrega.dispensada_at IS NULL
        AND entrega.estado NOT IN (
            '{EntregaEstadoTypes.APROBADO.value}',
            '{EntregaEstadoTypes.NO_APLICA.value}'
        )
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'estado_id',
            MESSAGE = 'La fase tiene entregables obligatorios sin aprobar.';
    END IF;
    SELECT requiere_observacion_mentor
    INTO requiere
    FROM {ActividadFase._meta.db_table}
    WHERE id = NEW.fase_id;
    IF requiere AND NEW.observacion_mentor = '' THEN
        RAISE check_violation
        USING
            COLUMN = 'observacion_mentor',
            MESSAGE = 'La fase exige la observación del mentor.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

FASE_EN_USO_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    IF OLD.is_active AND NOT NEW.is_active AND EXISTS (
        SELECT 1
        FROM {EquipoFase._meta.db_table}
        WHERE fase_id = NEW.id
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'is_active',
            MESSAGE = 'La fase ya tiene equipos; no se desactiva.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

ENTREGABLE_EN_USO_TRIGGER: Final[str] = normalize_trigger(f"""
BEGIN
    IF OLD.is_active AND NOT NEW.is_active AND EXISTS (
        SELECT 1
        FROM {EntregaVersion._meta.db_table} AS version
        JOIN {Entrega._meta.db_table} AS entrega
        ON entrega.id = version.entrega_id
        WHERE entrega.entregable_id = NEW.id
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'is_active',
            MESSAGE = 'El entregable ya tiene entregas; no se desactiva.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

########################################################################################

register_trigger(
    Trigger(
        func=ENTREGAS_FASE_TRIGGER,
        name="trg_equipofase_crear_entregas",
        operation=Insert,
        when=After,
    ),
    Trigger(
        func=APROBABLE_TRIGGER,
        name="trg_equipofase_aprobable",
        operation=UpdateOf("estado_id"),
        when=Before,
    ),
)(EquipoFase)

register_trigger(
    Trigger(
        func=FASE_EN_USO_TRIGGER,
        name="trg_actividadfase_en_uso",
        operation=UpdateOf("is_active"),
        when=Before,
    ),
)(ActividadFase)

register_trigger(
    Trigger(
        func=ENTREGAS_ENTREGABLE_TRIGGER,
        name="trg_actividadentregable_crear_entregas",
        operation=Insert,
        when=After,
    ),
    Trigger(
        func=ENTREGABLE_EN_USO_TRIGGER,
        name="trg_actividadentregable_en_uso",
        operation=UpdateOf("is_active"),
        when=Before,
    ),
)(ActividadEntregable)


########################################################################################

UNIRSE_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    actividad_equipo uuid;
BEGIN
    IF NOT ({VIVO})
    OR rudi_actor() IS DISTINCT FROM '{ActorTypes.USER.value}' THEN
        RETURN NEW;
    END IF;
    SELECT equipo.actividad_id
    INTO actividad_equipo
    FROM {Equipo._meta.db_table} AS equipo
    JOIN {Actividad._meta.db_table} AS actividad
    ON actividad.id = equipo.actividad_id
    JOIN {EstadoActividad._meta.db_table} AS estado
    ON estado.id = actividad.estado_id
    WHERE equipo.id = NEW.equipo_id
    AND estado.codigo IN ('en_curso', 'publicada');
    IF NOT FOUND THEN
        RAISE check_violation
        USING
            COLUMN = 'equipo_id',
            MESSAGE = 'La actividad del equipo no está publicada ni en curso.';
    END IF;
    IF NOT EXISTS (
        SELECT 1
        FROM {Inscripcion._meta.db_table}
        WHERE user_id = NEW.user_id
        AND actividad_id = actividad_equipo
        AND cerrada_at IS NULL
    ) AND NOT EXISTS (
        SELECT 1
        FROM {Participacion._meta.db_table}
        WHERE user_id = NEW.user_id
        AND actividad_id = actividad_equipo
        AND anulada_at IS NULL
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'user_id',
            MESSAGE = 'La persona no está inscrita en la actividad.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

########################################################################################

register_trigger(
    Trigger(
        func=UNIRSE_TRIGGER,
        name="trg_equipomiembro_unirse",
        operation=(Insert | UpdateOf("retirado_at")),
        when=Before,
    ),
)(EquipoMiembro)
