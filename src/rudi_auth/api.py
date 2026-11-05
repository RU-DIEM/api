from typing import TYPE_CHECKING

from dmr.routing import Router

from api_core.controllers.routers import route_controller
from rudi_auth.controllers import (
    EmailConfirmController,
    EmailResendController,
    FusionUsuarioDetailController,
    FusionUsuarioListController,
    FusionarController,
    IdentificadorUserDetailController,
    IdentificadorUserListController,
    InviteAcceptController,
    MarcarDistintosController,
    MeDetailController,
    MeIdentificadoresController,
    PasswordConfirmController,
    PasswordResetController,
    PosibleDuplicadoDetailController,
    PosibleDuplicadoListController,
    PrevisualizarFusionController,
    RudiInviteController,
    RudiRegisterController,
    RudiUserDetailController,
    RudiUserListAllController,
    RudiUserListController,
)

if TYPE_CHECKING:
    from typing import Final

########################################################################################

router: Final[Router] = Router(
    prefix="",
    tags=["rudi-auth"],
    urls=(
        route_controller(ctrl=EmailConfirmController, endpoint="auth/email/confirm"),
        route_controller(ctrl=EmailResendController, endpoint="auth/email/resend"),
        route_controller(ctrl=RudiRegisterController, endpoint="auth/register"),
        route_controller(ctrl=RudiInviteController, endpoint="auth/register/invite"),
        route_controller(
            ctrl=InviteAcceptController,
            endpoint="auth/register/invite/accept",
        ),
        route_controller(
            ctrl=PasswordResetController, endpoint="auth/register/recover"
        ),
        route_controller(
            ctrl=PasswordConfirmController,
            endpoint="auth/register/recover/confirm",
        ),
        route_controller(ctrl=MeDetailController, endpoint="me"),
        route_controller(
            ctrl=MeIdentificadoresController,
            endpoint="me/identificadores",
        ),
        route_controller(
            ctrl=RudiUserListController,
            endpoint="usuarios",
            suffix="list",
        ),
        route_controller(
            ctrl=RudiUserDetailController,
            endpoint="usuarios",
            instance_param=("uuid", "id"),
            suffix="detail",
        ),
        route_controller(ctrl=RudiUserListAllController, endpoint="usuarios/all"),
        route_controller(
            ctrl=PosibleDuplicadoListController,
            endpoint="usuarios/duplicados",
            suffix="list",
        ),
        route_controller(
            ctrl=PosibleDuplicadoDetailController,
            endpoint="usuarios/duplicados",
            instance_param=("uuid", "id"),
            suffix="detail",
        ),
        route_controller(
            ctrl=MarcarDistintosController,
            endpoint="usuarios/marcar-distintos",
        ),
        route_controller(
            ctrl=PrevisualizarFusionController,
            endpoint="usuarios/previsualizar-fusion",
        ),
        route_controller(ctrl=FusionarController, endpoint="usuarios/fusionar"),
        route_controller(
            ctrl=FusionUsuarioListController,
            endpoint="usuarios/fusiones",
            suffix="list",
        ),
        route_controller(
            ctrl=FusionUsuarioDetailController,
            endpoint="usuarios/fusiones",
            instance_param=("uuid", "id"),
            suffix="detail",
        ),
        route_controller(
            ctrl=IdentificadorUserListController,
            endpoint="usuarios",
            instance_param=("uuid", "user_id"),
            suffix="identificadores-list",
            tail="identificadores",
        ),
        route_controller(
            ctrl=IdentificadorUserDetailController,
            endpoint="usuarios",
            instance_param=("uuid", "user_id"),
            related_param=("uuid", "id"),
            suffix="identificadores-detail",
            tail="identificadores",
        ),
    ),
)
