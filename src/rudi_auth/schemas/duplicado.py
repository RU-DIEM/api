from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import StringConstraints

from api_core.schemas.base import DTO
from api_core.schemas.factories import build_filter_query
from api_core.schemas.filters import PaginatedFilterQuery
from api_core.schemas.get import BaseGet
from rudi_auth.enums import DuplicadoCriterioTypes, DuplicadoEstadoTypes
from rudi_auth.filtersets.duplicado import (
    FusionUsuarioFilterSet,
    PosibleDuplicadoFilterSet,
)
from rudi_auth.schemas.user import RudiUserInlineGet
from rudi_core.types import SinNul

########################################################################################

type MotivoFusion = Annotated[
    str,
    SinNul,
    StringConstraints(max_length=2_000, min_length=1, strip_whitespace=True),
]

########################################################################################


class PosibleDuplicadoGet(BaseGet):
    user_a: RudiUserInlineGet
    user_b: RudiUserInlineGet

    criterio: DuplicadoCriterioTypes
    similitud: int

    estado: DuplicadoEstadoTypes
    decidido_por_id: UUID | None
    decidido_at: datetime | None
    motivo: str

    created_at: datetime


class MarcarDistintosPost(DTO):
    posible_duplicado_id: UUID
    motivo: MotivoFusion


########################################################################################


class FusionUsuarioGet(BaseGet):
    conservado: RudiUserInlineGet
    absorbido: RudiUserInlineGet
    posible_duplicado_id: UUID | None

    motivo: str
    ejecutada_por_id: UUID
    detalle: dict

    created_at: datetime


class FusionPost(DTO):
    conservado_id: UUID
    absorbido_id: UUID
    motivo: MotivoFusion


class FusionPreviewGet(DTO):
    conservado_id: UUID
    absorbido_id: UUID
    detalle: dict


########################################################################################

PosibleDuplicadoFilterQuery = build_filter_query(
    PaginatedFilterQuery,
    PosibleDuplicadoFilterSet,
)

FusionUsuarioFilterQuery = build_filter_query(
    PaginatedFilterQuery,
    FusionUsuarioFilterSet,
)
