from django.db.models import TextChoices

########################################################################################


class DuplicadoCriterioTypes(TextChoices):
    IDENTIFICADOR = "identificador", "Mismo documento con otro tipo"
    NOMBRE_NACIMIENTO = (
        "nombre_nacimiento",
        "Nombre parecido y misma fecha de nacimiento",
    )


class DuplicadoEstadoTypes(TextChoices):
    DISTINTOS = "distintos", "Personas distintas"
    FUSIONADOS = "fusionados", "Fusionados"
    PENDIENTE = "pendiente", "Pendiente"
