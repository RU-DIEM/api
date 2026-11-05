from typing import TYPE_CHECKING

from .duplicado import FusionUsuario, PosibleDuplicado
from .identificador import IdentificadorUser
from .user import RudiUser

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################

__all__: Sequence[str] = (
    "FusionUsuario",
    "IdentificadorUser",
    "PosibleDuplicado",
    "RudiUser",
)
