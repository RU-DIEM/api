from typing import TYPE_CHECKING

from .actividad import EstadoActividad, TransicionEstadoActividad
from .asignacion import EstadoAsignacionMentor
from .constancia import EstadoConstancia
from .equipo_fase import EstadoEquipoFase, TransicionEstadoEquipoFase
from .inscripcion import EstadoInscripcion, TransicionEstadoInscripcion
from .participacion import EstadoParticipacion, TransicionEstadoParticipacion
from .propuesta import EstadoPropuesta, TransicionEstadoPropuesta
from .user import EstadoRudiUser

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################

__all__: Sequence[str] = (
    "EstadoActividad",
    "EstadoAsignacionMentor",
    "EstadoConstancia",
    "EstadoEquipoFase",
    "EstadoInscripcion",
    "EstadoParticipacion",
    "EstadoPropuesta",
    "EstadoRudiUser",
    "TransicionEstadoActividad",
    "TransicionEstadoEquipoFase",
    "TransicionEstadoInscripcion",
    "TransicionEstadoParticipacion",
    "TransicionEstadoPropuesta",
)
