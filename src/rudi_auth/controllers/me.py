from collections.abc import Sequence
from http import HTTPMethod
from typing import ClassVar, override

from django.db.models import QuerySet
from dmr import Body

from api_core.controllers.models import (
    ModelController,
    ModelReadOnlyListController,
)
from api_core.controllers.providers import QuerySetProvider
from api_core.controllers.serializers import CustomPydanticFastSerializer
from api_core.schemas.pagination import Paginated
from api_core.services.operations import (
    FlatRetrieveOperation,
    FlatUpdateOperation,
    RetrieveOperation,
    UpdateOperation,
)
from rudi_auth.filtersets.identificador import IdentificadorUserFilterSet
from rudi_auth.models import IdentificadorUser, RudiUser
from rudi_auth.schemas.identificador import (
    IdentificadorUserFilterQuery,
    IdentificadorUserGet,
    MiIdentificadorPost,
)
from rudi_auth.schemas.user import RudiUserGet, RudiUserPatch, UserPath
from rudi_auth.services.identificador import registrar_identificador
from rudi_core.services import ejecutar

########################################################################################


class SelfScopedMixin(QuerySetProvider):
    self_field: ClassVar[str] = "user"

    @override
    def build_qs(self) -> QuerySet:
        scope: dict = {
            self.__class__.self_field: self.request.user.pk,  # ty: ignore[unresolved-attribute]
        }

        return super().build_qs().filter(**scope)


########################################################################################


class MeDetailController(
    SelfScopedMixin,
    ModelController[
        CustomPydanticFastSerializer,
        RudiUser,
        RudiUserGet,
    ],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {
        HTTPMethod.GET: (),
        HTTPMethod.PATCH: (),
    }

    retrieve_operation: ClassVar[type[RetrieveOperation]] = FlatRetrieveOperation
    update_operation: ClassVar[type[UpdateOperation]] = FlatUpdateOperation

    async def get(self) -> RudiUserGet:
        return await self.build_operation(self.retrieve_operation).run(
            path=self.lookup(),  # ty: ignore[invalid-argument-type]
        )

    async def patch(self, parsed_body: Body[RudiUserPatch]) -> RudiUserGet:
        return await self.build_operation(
            self.update_operation,
            partial=True,
        ).run(
            body=parsed_body,
            path=self.lookup(),  # ty: ignore[invalid-argument-type]
        )

    def lookup(self) -> UserPath:
        return UserPath(user_id=self.request.user.pk)


########################################################################################


class MeIdentificadoresController(
    SelfScopedMixin,
    ModelReadOnlyListController[
        CustomPydanticFastSerializer,
        IdentificadorUser,
        IdentificadorUserFilterSet,
        IdentificadorUserFilterQuery,
        IdentificadorUserGet,
        Paginated[IdentificadorUserGet],
    ],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {
        HTTPMethod.GET: (),
        HTTPMethod.POST: (),
    }

    self_field: ClassVar[str] = "user__user"

    async def post(
        self, parsed_body: Body[MiIdentificadorPost]
    ) -> IdentificadorUserGet:
        identificador: IdentificadorUser = await ejecutar(
            registrar_identificador,
            cuenta=self.request.user,
            qs=self.qs,
            tipo_id=parsed_body.tipo,
            valor=parsed_body.valor,
        )

        return self.mapper(identificador, self.schema)
