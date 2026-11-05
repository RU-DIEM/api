from typing import TYPE_CHECKING, Final

from api_core.seeding import register_structural
from rudi_catalogos.enums import ParametroGrupoTypes, ParametroTypes
from rudi_catalogos.models import (
    Departamento,
    Municipio,
    Parametro,
    RolParticipacion,
    TipoActividad,
    TipoIdentificador,
    TipoMentor,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rudi_catalogos.models.base import RudiCatalogo

########################################################################################

DEPARTAMENTOS_MUNICIPIOS: Final[dict[str, list[str]]] = {
    "Boaco": [
        "Boaco",
        "Camoapa",
        "San José de Los Remates",
        "San Lorenzo",
        "Santa Lucía",
        "Tuestepe",
    ],
    "Carazo": [
        "Diriamba",
        "Dolores",
        "El Rosario",
        "Jinotepe",
        "La Conquista",
        "La Paz de Carazo",
        "San Marcos",
        "Santa Teresa",
    ],
    "Chinandega": [
        "Chichigalpa",
        "Chinandega",
        "Cinco Pinos",
        "Corinto",
        "El Realejo",
        "El Viejo",
        "Posoltega",
        "Puerto Morazán",
        "San Francisco del Norte",
        "San Pedro del Norte",
        "Santo Tomás del Norte",
        "Somotillo",
        "Villanueva",
    ],
    "Chontales": [
        "Acoyapa",
        "Comalapa",
        "El Coral",
        "Juigalpa",
        "La Libertad",
        "San Francisco de Cuapa",
        "San Pedro de Lóvago",
        "Santo Domingo",
        "Santo Tomás",
        "Villa Sandino",
    ],
    "Costa Caribe Norte": [
        "Bonanza",
        "Guaslala",
        "Guaspán",
        "Mulukukú",
        "Prinzapolka",
        "Puerto Cabezas",
        "Rosita",
        "Siuna",
    ],
    "Costa Caribe Sur": [
        "Bluefields",
        "Corn Island",
        "Desembocadura de Río Grande",
        "El Ayote",
        "El Rama",
        "El Tortuguero",
        "Kukra Hill",
        "La Cruz de Río Grande",
        "Laguna de Perlas",
        "Muelle de los Bueyes",
        "Nueva Guinea",
        "Paiguás",
    ],
    "Estelí": [
        "Condega",
        "Estelí",
        "La Trinidad",
        "Pueblo Nuevo",
        "San Juan de Limay",
        "San Nicolás",
    ],
    "Granada": [
        "Diriá",
        "Diriomo",
        "Granada",
        "Nandaime",
    ],
    "Jinotega": [
        "El Cua",
        "Güigüilí de Jinotega",
        "Jinotega",
        "La Concordia",
        "San José de Bocay",
        "San Rafael del Norte",
        "San Sebastián de Yalí",
        "Santa María de Pantasma",
    ],
    "León": [
        "Achuapa",
        "El Jicaral",
        "El Sauce",
        "La Paz Centro",
        "Larreynaga",
        "León",
        "Nagarote",
        "Quezalguaque",
        "Santa Rosa del Peñón",
        "Telica",
    ],
    "Madriz": [
        "Las Sabanas",
        "Palacagüina",
        "San José de Cusmapa",
        "San Juan de Río Coco",
        "San Lucas",
        "Somoto",
        "Telpaneca",
        "Totogalpa",
        "Yalagüina",
    ],
    "Managua": [
        "Ciudad Sandino",
        "El Crucero",
        "Managua",
        "Mateare",
        "San Francisco Libre",
        "San Rafael del Sur",
        "Ticuantepe",
        "Tipitapa",
        "Villa Carlos Fonseca",
    ],
    "Masaya": [
        "Catarina",
        "La Concepción",
        "Masatepe",
        "Masaya",
        "Nandasmo",
        "Nindirí",
        "Niquinohomo",
        "San Juan de Oriente",
        "Tisma",
    ],
    "Matagalpa": [
        "Ciudad Darío",
        "El Tuma - La Dalia",
        "Esquipulas",
        "Matagalpa",
        "Matiguás",
        "Muy Muy",
        "Rancho Grande",
        "Río Blanco",
        "San Dionisio",
        "San Isidro",
        "San Ramón",
        "Sébaco",
        "Terrabona",
    ],
    "Nueva Segovia": [
        "Ciudad Antigua",
        "Dipilto",
        "El Jícaro",
        "Güigüilí de Nueva Segovia",
        "Jalapa",
        "Macuelizo",
        "Mozonte",
        "Murra",
        "Ocotal",
        "Quilalí",
        "San Fernando",
        "Santa María",
    ],
    "Río San Juan": [
        "El Almendro",
        "El Castillo",
        "Morrito",
        "San Carlos",
        "San Juan del Norte",
        "San Miguelito",
    ],
    "Rivas": [
        "Altagracia",
        "Belén",
        "Buenos Aires",
        "Cárdenas",
        "Moyogalpa",
        "Potosí",
        "Rivas",
        "San Jorge",
        "San Juan del Sur",
        "Tola",
    ],
}

DOMINIO_INSTITUCIONAL: Final[str] = "uamv.edu.ni"

PARAMETROS: Final[Sequence[dict]] = (
    {
        "codigo": "vigencia.recuperacion",
        "descripcion": "Vigencia del enlace de recuperación de contraseña.",
        "grupo": ParametroGrupoTypes.VIGENCIA,
        "tipo": ParametroTypes.TIME,
        "valor": "PT2H",
    },
    {
        "codigo": "vigencia.invitacion",
        "descripcion": "Vigencia del enlace de invitación administrativa.",
        "grupo": ParametroGrupoTypes.VIGENCIA,
        "tipo": ParametroTypes.TIME,
        "valor": "P7D",
    },
    {
        "codigo": "vigencia.propuesta_mentoria",
        "descripcion": "Plazo para responder una propuesta de mentoría.",
        "grupo": ParametroGrupoTypes.VIGENCIA,
        "tipo": ParametroTypes.TIME,
        "valor": "P7D",
    },
    {
        "codigo": "registro.dominio_institucional",
        "descripcion": "Dominio de correo exigido a los estudiantes de la UAM.",
        "grupo": ParametroGrupoTypes.REGISTRO,
        "tipo": ParametroTypes.STR,
        "valor": DOMINIO_INSTITUCIONAL,
    },
    {
        "codigo": "duplicados.umbral_similitud",
        "descripcion": "Similitud mínima de nombres, en porcentaje, para proponer "
        "un posible duplicado.",
        "grupo": ParametroGrupoTypes.REGISTRO,
        "restricciones": {"max": 100, "min": 1},
        "tipo": ParametroTypes.INT,
        "valor": 60,
    },
)

TIPOS_IDENTIFICADOR: Final[Sequence[dict]] = (
    {
        "codigo": "cedula",
        "etiqueta": "Cédula",
        "regex": r"^[0-9]{3}[0-9]{6}[0-9]{4}[A-Z]$",
    },
    {
        "codigo": "pasaporte",
        "etiqueta": "Pasaporte",
    },
    {
        "codigo": "carnet_uam",
        "etiqueta": "Carné UAM",
        "is_institucional": True,
    },
)

TIPOS_ACTIVIDAD: Final[Sequence[dict]] = (
    {"codigo": "formacion", "etiqueta": "Formación"},
    {"codigo": "concurso", "etiqueta": "Concurso"},
    {"codigo": "programa", "etiqueta": "Programa"},
    {"codigo": "evento", "etiqueta": "Evento"},
    {"codigo": "proyecto_innovacion", "etiqueta": "Proyecto de innovación"},
    {"codigo": "comunidad_voluntariado", "etiqueta": "Comunidad o voluntariado DIEM"},
    {"codigo": "otra", "etiqueta": "Otra actividad"},
)

ROLES_PARTICIPACION: Final[Sequence[dict]] = (
    {"codigo": "participante", "etiqueta": "Participante"},
    {"codigo": "integrante_equipo", "etiqueta": "Integrante de equipo"},
    {"codigo": "lider_equipo", "etiqueta": "Líder de equipo"},
    {"codigo": "responsable_proyecto", "etiqueta": "Responsable de proyecto"},
    {"codigo": "monitor", "etiqueta": "Estudiante monitor/a"},
    {"codigo": "voluntario", "etiqueta": "Voluntario/a"},
    {"codigo": "representante_uam", "etiqueta": "Representante UAM"},
    {"codigo": "expositor", "etiqueta": "Expositor/a o ponente"},
    {"codigo": "mentor_estudiantil", "etiqueta": "Mentor/a estudiantil"},
    {"codigo": "facilitador_estudiantil", "etiqueta": "Facilitador/a estudiantil"},
    {"codigo": "otro", "etiqueta": "Otro rol"},
)

TIPOS_MENTOR: Final[Sequence[dict]] = (
    {"codigo": "diseno", "etiqueta": "Diseño"},
    {"codigo": "finanzas", "etiqueta": "Finanzas"},
    {"codigo": "marketing", "etiqueta": "Marketing"},
    {"codigo": "modelo_negocio", "etiqueta": "Modelo de negocio"},
    {"codigo": "tecnologia_digital", "etiqueta": "Tecnología digital"},
)

CATALOGOS: Final[Sequence[tuple[type[RudiCatalogo], Sequence[dict]]]] = (
    (TipoIdentificador, TIPOS_IDENTIFICADOR),
    (TipoActividad, TIPOS_ACTIVIDAD),
    (RolParticipacion, ROLES_PARTICIPACION),
    (TipoMentor, TIPOS_MENTOR),
)

########################################################################################


@register_structural(app_label="rudicatalogos", name="catalogos")
def seed_catalogos() -> None:
    for dept, muns in DEPARTAMENTOS_MUNICIPIOS.items():
        d, _ = Departamento.objects.get_or_create(nombre=dept)

        for m in muns:
            Municipio.objects.get_or_create(departamento=d, nombre=m)

    for fields in PARAMETROS:
        Parametro.objects.get_or_create(codigo=fields["codigo"], defaults=fields)

    for model, rows in CATALOGOS:
        for fields in rows:
            model.objects.get_or_create(codigo=fields["codigo"], defaults=fields)
