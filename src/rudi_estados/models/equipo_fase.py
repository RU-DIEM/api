from api_utils.db import track_table

from .base import RudiEstado, build_concrete_transicion

########################################################################################


@track_table()
class EstadoEquipoFase(RudiEstado):
    pass


########################################################################################


@track_table()
class TransicionEstadoEquipoFase(
    build_concrete_transicion(EstadoEquipoFase),  # ty: ignore[unsupported-base]
):
    pass
