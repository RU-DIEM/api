from collections.abc import Sequence
from http import HTTPMethod, HTTPStatus
from typing import ClassVar, Final

from dmr import Body, modify

from api_auth.services.permissions import T_CHANGE_PERM
from api_core.controllers.models import (
    ModelController,
    ModelReadOnlyDetailController,
    ModelReadOnlyListController,
)
from api_core.controllers.serializers import CustomPydanticFastSerializer
from api_core.schemas.pagination import Paginated
from rudi_auth.filtersets.duplicado import (
    FusionUsuarioFilterSet,
    PosibleDuplicadoFilterSet,
)
from rudi_auth.models import FusionUsuario, PosibleDuplicado
from rudi_auth.schemas.duplicado import (
    FusionPost,
    FusionPreviewGet,
    FusionUsuarioFilterQuery,
    FusionUsuarioGet,
    MarcarDistintosPost,
    PosibleDuplicadoFilterQuery,
    PosibleDuplicadoGet,
)
from rudi_auth.services.duplicados import marcar_distintos
from rudi_auth.services.fusion import fusionar, previsualizar_fusion
from rudi_core.services import ejecutar

########################################################################################

MERGE_PERMISSIONS: Final[dict[HTTPMethod, Sequence[str]]] = {
    HTTPMethod.POST: ("rudiauth.merge_rudiuser",),
}

########################################################################################


class PosibleDuplicadoListController(
    ModelReadOnlyListController[
        CustomPydanticFastSerializer,
        PosibleDuplicado,
        PosibleDuplicadoFilterSet,
        PosibleDuplicadoFilterQuery,
        PosibleDuplicadoGet,
        Paginated[PosibleDuplicadoGet],
    ],
):
    pass


class PosibleDuplicadoDetailController(
    ModelReadOnlyDetailController[
        CustomPydanticFastSerializer,
        PosibleDuplicado,
        PosibleDuplicadoGet,
    ],
):
    pass


class MarcarDistintosController(
    ModelController[
        CustomPydanticFastSerializer, PosibleDuplicado, PosibleDuplicadoGet
    ],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {
        HTTPMethod.POST: (T_CHANGE_PERM,),
    }

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[MarcarDistintosPost]) -> PosibleDuplicadoGet:
        par: PosibleDuplicado = await ejecutar(
            marcar_distintos,
            cuenta=self.request.user,
            motivo=parsed_body.motivo,
            posible_duplicado_id=parsed_body.posible_duplicado_id,
            qs=self.qs,
        )

        return self.mapper(par, self.schema)


########################################################################################


class FusionUsuarioListController(
    ModelReadOnlyListController[
        CustomPydanticFastSerializer,
        FusionUsuario,
        FusionUsuarioFilterSet,
        FusionUsuarioFilterQuery,
        FusionUsuarioGet,
        Paginated[FusionUsuarioGet],
    ],
):
    pass


class FusionUsuarioDetailController(
    ModelReadOnlyDetailController[
        CustomPydanticFastSerializer,
        FusionUsuario,
        FusionUsuarioGet,
    ],
):
    pass


class FusionarController(
    ModelController[CustomPydanticFastSerializer, FusionUsuario, FusionUsuarioGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = MERGE_PERMISSIONS

    async def post(self, parsed_body: Body[FusionPost]) -> FusionUsuarioGet:
        fusion: FusionUsuario = await ejecutar(
            fusionar,
            absorbido_id=parsed_body.absorbido_id,
            conservado_id=parsed_body.conservado_id,
            cuenta=self.request.user,
            motivo=parsed_body.motivo,
            qs=self.qs,
        )

        return self.mapper(fusion, self.schema)


class PrevisualizarFusionController(
    ModelController[CustomPydanticFastSerializer, FusionUsuario, FusionUsuarioGet],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = MERGE_PERMISSIONS

    @modify(status_code=HTTPStatus.OK)
    async def post(self, parsed_body: Body[FusionPost]) -> FusionPreviewGet:
        detalle: dict = await ejecutar(
            previsualizar_fusion,
            absorbido_id=parsed_body.absorbido_id,
            conservado_id=parsed_body.conservado_id,
            cuenta=self.request.user,
            motivo=parsed_body.motivo,
            qs=self.qs,
        )

        return FusionPreviewGet(
            absorbido_id=parsed_body.absorbido_id,
            conservado_id=parsed_body.conservado_id,
            detalle=detalle,
        )
