from typing import TYPE_CHECKING

from django_filters import OrderingFilter, UUIDFilter

from api_core.filters import LoweredFilter
from api_core.filtersets import ApiFilterSet
from rudi_auth.models import FusionUsuario, PosibleDuplicado

if TYPE_CHECKING:
    from django.db.models import Model

########################################################################################


class PosibleDuplicadoFilterSet(ApiFilterSet):
    estado = LoweredFilter()
    criterio = LoweredFilter()

    order = OrderingFilter(fields=("created_at", "decidido_at", "similitud"))

    class Meta(ApiFilterSet.Meta):  # ty: ignore[invalid-attribute-override]
        model: type[Model] = PosibleDuplicado


class FusionUsuarioFilterSet(ApiFilterSet):
    conservado_id = UUIDFilter(field_name="conservado__id")
    absorbido_id = UUIDFilter(field_name="absorbido__id")

    order = OrderingFilter(fields=("created_at",))

    class Meta(ApiFilterSet.Meta):  # ty: ignore[invalid-attribute-override]
        model: type[Model] = FusionUsuario
