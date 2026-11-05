from typing import TYPE_CHECKING, Final

from django.conf import settings
from django.db.models import (
    RESTRICT,
    CharField,
    CheckConstraint,
    DateField,
    F,
    ForeignKey,
    Index,
    OneToOneField,
    Q,
    UniqueConstraint,
)
from pgtrigger import After, Before, Insert, ReadOnly, Trigger, Update
from phonenumber_field.modelfields import PhoneNumberField

from api_core.models.base import ApiProtectedModel
from api_utils.db import track_table
from api_utils.strings import normalize_trigger
from rudi_catalogos.enums import Etnias, Generos, TallasCamisa
from rudi_estados.enums import InputSourceTypes
from rudi_estados.models import EstadoRudiUser
from rudi_estados.triggers import estado_lifecycle_triggers

if TYPE_CHECKING:
    from collections.abc import Sequence


########################################################################################

INGRESO_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    active boolean;
BEGIN
    SELECT allow_ingreso
    INTO active
    FROM {EstadoRudiUser._meta.db_table}
    WHERE id = NEW.estado_id;
    UPDATE {settings.AUTH_USER_MODEL.replace(".", "_").lower()}
    SET is_active = active
    WHERE id = NEW.user_id
    AND is_active IS DISTINCT FROM active;
    RETURN NULL;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

FECHA_NACIMIENTO_TRIGGER: Final[str] = normalize_trigger("""
BEGIN
    IF NEW.fecha_nacimiento IS NOT NULL AND (
        NEW.fecha_nacimiento < DATE '1930-01-01'
        OR
        NEW.fecha_nacimiento > CURRENT_DATE - INTERVAL '14 years'
    ) THEN
        RAISE check_violation
        USING
            COLUMN = 'fecha_nacimiento',
            MESSAGE = 'La fecha de nacimiento está fuera del rango admitido.';
    END IF;
    RETURN NEW;
END;
""")

FUSION_TRIGGER: Final[str] = normalize_trigger(f"""
DECLARE
    fusionada boolean;
BEGIN
    SELECT codigo = 'fusionada'
    INTO fusionada
    FROM {EstadoRudiUser._meta.db_table}
    WHERE id = NEW.estado_id;
    IF fusionada IS DISTINCT FROM (NEW.fusionado_en_id IS NOT NULL) THEN
        RAISE check_violation
        USING
            COLUMN = 'fusionado_en_id',
            MESSAGE = 'Solo una persona fusionada apunta a la que la conserva.';
    END IF;
    RETURN NEW;
END;
""")  # ruff: ignore[hardcoded-sql-expression, private-member-access]

########################################################################################


@track_table()
class RudiUser(ApiProtectedModel):
    user = OneToOneField(
        on_delete=RESTRICT,
        related_name="rudi",
        to=settings.AUTH_USER_MODEL,
    )

    estado = ForeignKey(
        on_delete=RESTRICT,
        related_name="users",
        to=EstadoRudiUser,
    )

    origen = CharField(max_length=20)

    fecha_nacimiento = DateField(null=True)

    telefono = PhoneNumberField(db_default="", default="", region="NI")

    genero = CharField(db_default="", default="", max_length=20)
    etnia = CharField(db_default="", default="", max_length=20)
    talla = CharField(db_default="", default="", max_length=10)

    fusionado_en = ForeignKey(
        null=True,
        on_delete=RESTRICT,
        related_name="absorbidos",
        to="self",
    )

    class Meta(ApiProtectedModel.Meta):  # ty: ignore[invalid-attribute-override]
        permissions: Sequence[tuple[str, str]] = (
            ("merge_rudiuser", "Fusionar personas duplicadas"),
        )

        constraints: Sequence[CheckConstraint | UniqueConstraint] = (
            CheckConstraint(
                condition=Q(origen__in=InputSourceTypes.values),
                name="chk_%(class)s_origen",
            ),
            CheckConstraint(
                condition=Q(genero__in=(*Generos.values, "")),
                name="chk_%(class)s_genero",
            ),
            CheckConstraint(
                condition=Q(etnia__in=(*Etnias.values, "")),
                name="chk_%(class)s_etnia",
            ),
            CheckConstraint(
                condition=Q(talla__in=(*TallasCamisa.values, "")),
                name="chk_%(class)s_talla",
            ),
            CheckConstraint(
                condition=Q(telefono="") | Q(telefono__regex=r"^\+[1-9]\d{1,14}$"),
                name="chk_%(class)s_telefono_e164",
            ),
            CheckConstraint(
                condition=~Q(fusionado_en=F("id")),
                name="chk_%(class)s_fusion_propia",
            ),
            UniqueConstraint(
                condition=(~Q(telefono="")),
                fields=["telefono"],
                name="unq_%(class)s_telefono",
            ),
        )

        indexes: Sequence[Index] = (
            *ApiProtectedModel.Meta.indexes,
            Index(fields=["estado"], name="idx_%(class)s_estado"),
            Index(
                condition=Q(fecha_nacimiento__isnull=False),
                fields=["fecha_nacimiento"],
                name="idx_%(class)s_nacimiento",
            ),
        )

        triggers: Sequence[Trigger] = (
            *ApiProtectedModel.Meta.triggers,
            ReadOnly(fields=["origen", "user"], name="trg_readonly_origen_user"),
            *estado_lifecycle_triggers(entidad="rudiuser", model=EstadoRudiUser),
            Trigger(
                name="trg_rudiuser_fechanacimiento",
                operation=(Insert | Update),
                when=Before,
                func=FECHA_NACIMIENTO_TRIGGER,
            ),
            Trigger(
                func=FUSION_TRIGGER,
                name="trg_rudiuser_fusion",
                operation=(Insert | Update),
                when=Before,
            ),
            Trigger(
                name="trg_rudiuser_sync_active",
                operation=(Insert | Update),
                when=After,
                func=INGRESO_TRIGGER,
            ),
        )
