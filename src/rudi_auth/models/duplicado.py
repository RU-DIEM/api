from typing import TYPE_CHECKING

from django.conf import settings
from django.db.models import (
    RESTRICT,
    CharField,
    CheckConstraint,
    DateTimeField,
    F,
    ForeignKey,
    JSONField,
    PositiveSmallIntegerField,
    Q,
    TextField,
    UniqueConstraint,
)
from pgtrigger import ReadOnly, Trigger

from api_core.models.base import ApiProtectedModel
from api_utils.db import track_table
from rudi_auth.enums import DuplicadoCriterioTypes, DuplicadoEstadoTypes

from .user import RudiUser

if TYPE_CHECKING:
    from collections.abc import Sequence

########################################################################################


@track_table()
class PosibleDuplicado(ApiProtectedModel):
    user_a = ForeignKey(
        on_delete=RESTRICT,
        related_name="duplicados_a",
        to=RudiUser,
    )
    user_b = ForeignKey(
        on_delete=RESTRICT,
        related_name="duplicados_b",
        to=RudiUser,
    )

    criterio = CharField(max_length=30)
    similitud = PositiveSmallIntegerField()

    estado = CharField(
        db_default=DuplicadoEstadoTypes.PENDIENTE,
        default=DuplicadoEstadoTypes.PENDIENTE,
        max_length=20,
    )

    decidido_por = ForeignKey(
        null=True,
        on_delete=RESTRICT,
        related_name="duplicados_decididos",
        to=settings.AUTH_USER_MODEL,
    )
    decidido_at = DateTimeField(null=True)

    motivo = TextField(db_default="", default="")

    class Meta(ApiProtectedModel.Meta):  # ty: ignore[invalid-attribute-override]
        constraints: Sequence[CheckConstraint | UniqueConstraint] = (
            CheckConstraint(
                condition=Q(user_a__lt=F("user_b")),
                name="chk_%(class)s_orden",
            ),
            CheckConstraint(
                condition=Q(criterio__in=DuplicadoCriterioTypes.values),
                name="chk_%(class)s_criterio",
            ),
            CheckConstraint(
                condition=Q(estado__in=DuplicadoEstadoTypes.values),
                name="chk_%(class)s_estado",
            ),
            CheckConstraint(
                condition=Q(similitud__lte=100),
                name="chk_%(class)s_similitud",
            ),
            CheckConstraint(
                condition=(
                    Q(estado=DuplicadoEstadoTypes.PENDIENTE, decidido_at__isnull=True)
                    | (
                        ~Q(estado=DuplicadoEstadoTypes.PENDIENTE)
                        & Q(decidido_at__isnull=False)
                    )
                ),
                name="chk_%(class)s_decision",
            ),
            UniqueConstraint(
                fields=["user_a", "user_b"],
                name="unq_%(class)s_par",
            ),
        )


########################################################################################


@track_table()
class FusionUsuario(ApiProtectedModel):
    conservado = ForeignKey(
        on_delete=RESTRICT,
        related_name="fusiones_conservado",
        to=RudiUser,
    )
    absorbido = ForeignKey(
        on_delete=RESTRICT,
        related_name="fusiones_absorbido",
        to=RudiUser,
    )
    posible_duplicado = ForeignKey(
        null=True,
        on_delete=RESTRICT,
        related_name="fusiones",
        to=PosibleDuplicado,
    )

    motivo = TextField()

    ejecutada_por = ForeignKey(
        on_delete=RESTRICT,
        related_name="fusiones_ejecutadas",
        to=settings.AUTH_USER_MODEL,
    )

    detalle = JSONField(db_default={}, default=dict)

    class Meta(ApiProtectedModel.Meta):  # ty: ignore[invalid-attribute-override]
        constraints: Sequence[CheckConstraint | UniqueConstraint] = (
            CheckConstraint(
                condition=~Q(conservado=F("absorbido")),
                name="chk_%(class)s_distintos",
            ),
            CheckConstraint(
                condition=Q(motivo__regex=r"\S"),
                name="chk_%(class)s_motivo",
            ),
            UniqueConstraint(fields=["absorbido"], name="unq_%(class)s_absorbido"),
        )

        triggers: Sequence[Trigger] = (
            *ApiProtectedModel.Meta.triggers,
            ReadOnly(exclude=["updated_at"], name="trg_readonly_fusion"),
        )
