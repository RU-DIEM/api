from django.db.models import TextChoices

########################################################################################


class AcompanamientoTypes(TextChoices):
    CHARLA = "charla", "Charla"
    FACILITACION = "facilitacion", "Facilitación"
    JURADO = "jurado", "Jurado"
    NEGOCIO = "mentoria_negocio", "Mentoría de negocio"
    OTRO = "otro", "Otro"
    TECNICA = "mentoria_tecnica", "Mentoría técnica"


########################################################################################


class ParticipacionOrigenTypes(TextChoices):
    ADMIN = "administracion"
    BULK = "carga_masiva"
    LEGACY = "importacion"


########################################################################################


class EntregaEstadoTypes(TextChoices):
    APROBADO = "aprobado", "Aprobado"
    CORRECCION = "correccion", "Requiere corrección"
    EN_REVISION = "en_revision", "En revisión"
    ENTREGADO = "entregado", "Entregado"
    NO_APLICA = "no_aplica", "No aplica"
    NO_APROBADO = "no_aprobado", "No aprobado"
    PENDIENTE = "pendiente", "Pendiente de entrega"


class EntregaOrigenTypes(TextChoices):
    AUTOSERVICIO = "autoservicio", "Autoservicio"
    CORREO = "correo", "Correo electrónico"
    OTRO = "otro", "Otro medio"
    PRESENCIAL = "presencial", "Presencial"


class EntregaRevisionTypes(TextChoices):
    APROBADO = "aprobado", "Aprobado"
    CORRECCION = "correccion", "Requiere corrección"
    NO_APROBADO = "no_aprobado", "No aprobado"


class EquipoFaseRevisionTypes(TextChoices):
    EN_PROGRESO = "en_progreso", "En progreso"
    LISTA_DECISION = "listo_para_decision", "Listo para decisión"
    LISTA_REVISION = "listo_para_revision", "Listo para revisión"
