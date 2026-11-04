from django.db.models import TextChoices

########################################################################################


class MovimientoOrigenTypes(TextChoices):
    AUTO = "automatico"
    LEGACY = "importacion"
    MANUAL = "manual"
    REVERSO = "reverso"


########################################################################################


class PuntoEventoTypes(TextChoices):
    CULMINACION = "culminacion", "Culminación del programa"
    INGRESO_FASE = "ingreso_fase", "Ingreso a una fase"
    VALIDACION = "validacion", "Validación de la participación"
