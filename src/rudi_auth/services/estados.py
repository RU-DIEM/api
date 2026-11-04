from api_exceptions.errors import NotFoundError
from rudi_estados.models import EstadoRudiUser

########################################################################################


async def initial_estado_user() -> EstadoRudiUser:
    estado: EstadoRudiUser | None = await EstadoRudiUser.objects.filter(
        initial=True,
        is_active=True,
    ).afirst()

    if estado is None:
        raise NotFoundError(detail="No hay un estado inicial de cuenta configurado.")

    return estado
