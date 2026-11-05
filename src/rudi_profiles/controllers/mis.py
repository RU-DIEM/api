from collections.abc import Sequence
from http import HTTPMethod
from typing import ClassVar

from asgiref.sync import sync_to_async
from dmr import Body
from dmr.serializer import BaseSerializer

from api_core.controllers.models import ModelController
from api_core.controllers.serializers import CustomPydanticFastSerializer
from api_core.schemas.base import DTO
from api_core.services.operations import CreateOperation
from api_exceptions.errors import NotFoundError
from api_utils.types import DatabaseModel
from rudi_auth.controllers.me import SelfScopedMixin
from rudi_auth.models import RudiUser
from rudi_auth.services.persona import persona_de
from rudi_profiles.models import (
    DocenteProfile,
    EstudianteProfile,
    ExternoProfile,
    MentorProfile,
)
from rudi_profiles.schemas.docente import DocenteProfileGet, DocenteProfileWrite
from rudi_profiles.schemas.estudiante import (
    EstudianteProfileGet,
    EstudianteProfileWrite,
)
from rudi_profiles.schemas.externo import ExternoProfileGet, ExternoProfileWrite
from rudi_profiles.schemas.mentor import MentorProfileGet, MentorProfileWrite
from rudi_profiles.services.base import ProfileCreateOperation
from rudi_profiles.services.estudiante import EstudianteProfileCreateOperation

########################################################################################


class MiProfileController[
    Serializer: BaseSerializer,
    Model: DatabaseModel,
    Get: DTO,
    Post: DTO,
](
    SelfScopedMixin,
    ModelController[Serializer, Model, Get],
):
    permissions: ClassVar[dict[HTTPMethod, Sequence[str]]] = {
        HTTPMethod.GET: (),
        HTTPMethod.POST: (),
    }

    self_field: ClassVar[str] = "user__user"

    create_operation: ClassVar[type[CreateOperation]] = ProfileCreateOperation

    async def get(self) -> Get:
        profile: Model | None = await self.qs.afirst()

        if profile is None:
            raise NotFoundError(detail="No has declarado este perfil.")

        return self.mapper(profile, self.schema)

    async def post(self, parsed_body: Body[Post]) -> Get:
        persona: RudiUser = await sync_to_async(func=persona_de)(self.request.user)

        return await self.build_operation(
            self.create_operation,
            defaults={"user": persona.pk},
        ).run(body=parsed_body)


########################################################################################


class MiDocenteProfileController(
    MiProfileController[
        CustomPydanticFastSerializer,
        DocenteProfile,
        DocenteProfileGet,
        DocenteProfileWrite,
    ],
):
    pass


########################################################################################


class MiEstudianteProfileController(
    MiProfileController[
        CustomPydanticFastSerializer,
        EstudianteProfile,
        EstudianteProfileGet,
        EstudianteProfileWrite,
    ],
):
    create_operation: ClassVar[type[CreateOperation]] = EstudianteProfileCreateOperation


########################################################################################


class MiExternoProfileController(
    MiProfileController[
        CustomPydanticFastSerializer,
        ExternoProfile,
        ExternoProfileGet,
        ExternoProfileWrite,
    ],
):
    pass


########################################################################################


class MiMentorProfileController(
    MiProfileController[
        CustomPydanticFastSerializer,
        MentorProfile,
        MentorProfileGet,
        MentorProfileWrite,
    ],
):
    pass
