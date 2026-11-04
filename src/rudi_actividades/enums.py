from django.db.models import TextChoices

########################################################################################


class AlcanceTypes(TextChoices):
    INSTITUCIONAL = "institucional", "Institucional"
    INTERNACIONAL = "internacional", "Internacional"
    LOCAL = "local", "Local"
    NACIONAL = "nacional", "Nacional"


########################################################################################


class EntregableSujetoTypes(TextChoices):
    EQUIPO = "equipo", "Equipo"
    PERSONA = "persona", "Persona"


########################################################################################


class ModalidadTypes(TextChoices):
    HIBRIDA = "hibrida", "Híbrida"
    PRESENCIAL = "presencial", "Presencial"
    VIRTUAL = "virtual", "Virtual"


########################################################################################


class ResponsableRolTypes(TextChoices):
    APOYO = "apoyo", "Apoyo"
    COORDINACION = "coordinacion", "Coordinación"
    FACILITACION = "facilitacion", "Facilitación"
    LOGISTICA = "logistica", "Logística"
