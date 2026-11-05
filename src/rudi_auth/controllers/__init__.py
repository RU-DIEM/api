from typing import TYPE_CHECKING

from .base import RudiAuthController
from .duplicado import (
    FusionUsuarioDetailController,
    FusionUsuarioListController,
    FusionarController,
    MarcarDistintosController,
    PosibleDuplicadoDetailController,
    PosibleDuplicadoListController,
    PrevisualizarFusionController,
)
from .email import EmailConfirmController, EmailResendController
from .identificador import (
    IdentificadorUserDetailController,
    IdentificadorUserListController,
)
from .me import (
    MeDetailController,
    MeIdentificadoresController,
)
from .password import (
    InviteAcceptController,
    PasswordConfirmController,
    PasswordResetController,
)
from .register import (
    RudiInviteController,
    RudiRegisterController,
)
from .user import (
    RudiUserDetailController,
    RudiUserListAllController,
    RudiUserListController,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################

__all__: Sequence[str] = (
    "EmailConfirmController",
    "EmailResendController",
    "FusionUsuarioDetailController",
    "FusionUsuarioListController",
    "FusionarController",
    "IdentificadorUserDetailController",
    "IdentificadorUserListController",
    "InviteAcceptController",
    "MarcarDistintosController",
    "MeDetailController",
    "MeIdentificadoresController",
    "PasswordConfirmController",
    "PasswordResetController",
    "PosibleDuplicadoDetailController",
    "PosibleDuplicadoListController",
    "PrevisualizarFusionController",
    "RudiAuthController",
    "RudiInviteController",
    "RudiRegisterController",
    "RudiUserDetailController",
    "RudiUserListAllController",
    "RudiUserListController",
)
