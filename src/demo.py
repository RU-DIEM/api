import os
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from random import Random
from string import ascii_letters, ascii_uppercase, digits
from unicodedata import combining, normalize

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "api_core.settings")
sys.path.insert(0, os.getcwd())

import django

django.setup()

from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.db.backends.postgresql.psycopg_any import DateRange
from django.db.models import Count, Max, OuterRef, Subquery
from django.db.transaction import atomic
from django.utils.timezone import localdate, make_aware, now
from pgtrigger import ignore
from phonenumbers import is_valid_number, parse

from api_auth.enums import ApiUserTypes
from api_auth.models import ApiUser, ApiUserGroups
from rudi_actividades.models import (
    Actividad,
    ActividadEntregable,
    ActividadFase,
    ActividadResponsable,
    Programa,
)
from rudi_analitica.models import IndicadorPeriodo
from rudi_analitica.services import cerrar_periodo
from rudi_auth.models import IdentificadorUser, PosibleDuplicado, RudiUser
from rudi_auth.services.duplicados import registrar_candidatos
from rudi_catalogos.models import (
    AreaExperiencia,
    Motivo,
    Municipio,
    Parametro,
    RolParticipacion,
    TipoActividad,
    TipoIdentificador,
    TipoMentor,
    TipoReconocimiento,
)
from rudi_estados.enums import ActorTypes
from rudi_estados.services.actor import set_actor
from rudi_estados.services.catalogo import ESTADOS
from rudi_participacion.models import (
    AsignacionMentor,
    Entrega,
    EntregaVersion,
    Equipo,
    EquipoFase,
    EquipoFaseIntegrante,
    EquipoMiembro,
    Inscripcion,
    Participacion,
    Reconocimiento,
)
from rudi_portafolio.models import Propuesta, PropuestaActividad, PropuestaIntegrante
from rudi_profiles.models import (
    Carrera,
    DocenteProfile,
    EstudianteCarrera,
    EstudianteProfile,
    ExternoProfile,
    Facultad,
    Institucion,
    MentorAreaExperiencia,
    MentorCertificacion,
    MentorProfile,
)
from rudi_puntos.models import MovimientoPunto, ReglaPuntuacion

########################################################################################
# Configuración (variables de entorno)
#   RUDI_DEMO_PASSWORD   contraseña de todas las cuentas creadas (default: RudiDemo2026!)
#   RUDI_DEMO_SEED       semilla del generador aleatorio (default: 2026)
#   RUDI_DEMO_CONFIRMAR  "si" para no preguntar antes de escribir
########################################################################################

PASSWORD = os.environ.get("RUDI_DEMO_PASSWORD", "RudiDemo2026!")
SEMILLA = int(os.environ.get("RUDI_DEMO_SEED", "2026"))
MARCADOR = "coordinacion.diem"

VENTANA = "rudiparticipacion.Inscripcion:trg_inscripcion_ventana_abierta"
PROTECT_USER = "apiauth.ApiUser:trg_apiuser_protect_insert"
READONLY_ASIENTO = "rudipuntos.MovimientoPunto:trg_readonly_asiento"

########################################################################################
# Datos base
########################################################################################

NOMBRES_F = (
    "María José", "Ana Lucía", "Valeria", "Camila", "Sofía", "Daniela", "Gabriela",
    "Andrea", "Fernanda", "Isabella", "Mariana", "Paola", "Karla", "Alejandra",
    "Melissa", "Nicole", "Natalia", "Carolina", "Ximena", "Michelle", "Lucía",
    "Regina", "Jimena", "Ana Gabriela", "Katherine", "Fátima", "Rebeca", "Elena",
    "Silvia", "Raquel", "Tatiana", "Diana", "Paula", "Mónica", "Claudia", "Hazel",
    "Ivania", "Scarleth", "Yahoska", "Lesbia",
)

NOMBRES_M = (
    "José Luis", "Carlos", "Diego", "Juan Pablo", "Luis Fernando", "Andrés", "Gabriel",
    "Sebastián", "Mateo", "Daniel", "Alejandro", "Ricardo", "Fernando", "Eduardo",
    "Javier", "Rodrigo", "Marcelo", "Álvaro", "Emilio", "Francisco", "Jorge",
    "Miguel Ángel", "Santiago", "Óscar", "Kevin", "Bryan", "Erick", "Henry", "Roberto",
    "Mauricio", "Adrián", "Pablo", "Ernesto", "Iván", "Julio César", "Leonardo",
    "Rafael", "Hugo", "Néstor", "Elías",
)

APELLIDOS = (
    "López", "García", "Martínez", "Rodríguez", "Hernández", "González", "Pérez",
    "Sánchez", "Ramírez", "Torres", "Flores", "Rivera", "Gómez", "Díaz", "Cruz",
    "Morales", "Reyes", "Gutiérrez", "Ortiz", "Castillo", "Chávez", "Ruiz", "Mendoza",
    "Aguilar", "Vargas", "Castro", "Romero", "Jarquín", "Membreño", "Solórzano",
    "Chamorro", "Pallais", "Lacayo", "Somarriba", "Cuadra", "Arana", "Bermúdez",
    "Zeledón", "Baltodano", "Espinoza", "Obando", "Úbeda", "Talavera", "Rocha",
    "Urbina", "Navarro", "Matus", "Largaespada", "Tijerino", "Montenegro", "Sequeira",
    "Blandón", "Altamirano", "Guevara", "Pastora", "Mairena", "Sandino", "Delgado",
    "Escobar", "Valle",
)

DOMINIOS_PERSONALES = ("gmail.com", "gmail.com", "gmail.com", "hotmail.com", "outlook.com", "yahoo.com")

ETNIAS = ("mestizo",) * 14 + ("creole", "miskitu", "garifuna", "mayangna", "sin_declara", "sin_declara", "")
TALLAS = ("s", "m", "m", "m", "l", "l", "xl", "xs", "")
CARRERAS_EXTERNAS = (
    "Ingeniería Civil", "Medicina", "Administración de Empresas", "Ingeniería en Computación",
    "Agronomía", "Economía", "Arquitectura",
)

PERSONAL = (
    ("coordinacion.diem", "Mariela", "Rocha Pallais"),
    ("analista.diem", "Hugo", "Membreño Castillo"),
    ("asistente.diem", "Valeria", "Cuadra Somarriba"),
)

DOCENTES = (
    ("Roberto", "Chamorro Lacayo", "masculino", "fia", "maestria", "Coordinador de Ingeniería en Sistemas"),
    ("Claudia", "Bermúdez Arana", "femenino", "fcae", "doctorado", "Decana de Ciencias Administrativas"),
    ("Ernesto", "Zeledón Matus", "masculino", "fia", "maestria", "Docente de Ingeniería Industrial"),
    ("Silvia", "Baltodano Rivera", "femenino", "fmdcc", "maestria", "Docente de Diseño y Comunicación Visual"),
    ("Javier", "Obando Úbeda", "masculino", "fcae", "maestria", "Docente de Finanzas"),
    ("Raquel", "Talavera Mendoza", "femenino", "fcm", "especializacion", "Docente de Psicología"),
    ("Óscar", "Largaespada Guevara", "masculino", "fcjhri", "doctorado", "Docente de Derecho Mercantil"),
    ("Mónica", "Sequeira Blandón", "femenino", "fmdcc", "maestria", "Coordinadora de Marketing y Publicidad"),
    ("Leonardo", "Altamirano Pastora", "masculino", "fia", "doctorado", "Docente de Arquitectura"),
    ("Diana", "Mairena Delgado", "femenino", "uamc", "maestria", "Docente de Global Management"),
    ("Pablo", "Escobar Valle", "masculino", "fcae", "licenciatura", "Docente de Economía Empresarial"),
    ("Hazel", "Tijerino Montenegro", "femenino", "fo", "especializacion", "Docente de Odontología"),
)

DOCENTES_MENTORES = (
    (0, "tecnologia_digital", "Docente investigador en ingeniería de software y metodologías ágiles."),
    (1, "modelo_negocio", "Investigadora en emprendimiento e innovación empresarial."),
    (3, "diseno", "Docente de diseño estratégico y comunicación visual."),
    (4, "finanzas", "Docente de finanzas para emprendedores y evaluación de proyectos."),
)

INSTITUCIONES = (
    ("Universidad Nacional de Ingeniería", "universidad"),
    ("Universidad Centroamericana", "universidad"),
    ("UNAN-Managua", "universidad"),
    ("Colegio Teresiano", "colegio"),
    ("Instituto Nacional Tecnológico", "centro_tecnico"),
    ("Banco LAFISE", "empresa"),
    ("Claro Nicaragua", "empresa"),
    ("Grupo Pellas", "empresa"),
    ("Fundación Zamora Terán", "organizacion"),
    ("Alcaldía de Managua", "gobierno"),
    ("Cámara de Comercio Americana de Nicaragua", "organizacion"),
)

MENTORES = (
    ("Fernando", "Pellas Gutiérrez", "masculino", "modelo_negocio", "Grupo Pellas", "colaborador_empresa", "Gerente de nuevos negocios con 15 años de experiencia en agroindustria y expansión regional."),
    ("Carolina", "Lacayo Ruiz", "femenino", "finanzas", "Banco LAFISE", "colaborador_empresa", "Analista de banca pyme; acompaña a emprendimientos en proyecciones financieras y acceso a crédito."),
    ("Andrés", "Somarriba Cruz", "masculino", "tecnologia_digital", "Claro Nicaragua", "colaborador_empresa", "Arquitecto de soluciones en la nube; ha mentoreado más de 30 equipos en hackatones de la región."),
    ("Natalia", "Arana Flores", "femenino", "marketing", "Cámara de Comercio Americana de Nicaragua", "colaborador_empresa", "Especialista en marketing digital y posicionamiento de marca para startups."),
    ("Rodrigo", "Castro Reyes", "masculino", "modelo_negocio", "Fundación Zamora Terán", "emprendedor", "Fundador de dos empresas de impacto social; experto en validación de mercado."),
    ("Paola", "Guevara Torres", "femenino", "diseno", "Universidad Centroamericana", "profesional_independiente", "Diseñadora de servicios y experiencia de usuario; facilitadora certificada en design thinking."),
    ("Mauricio", "Urbina Navarro", "masculino", "finanzas", "Banco LAFISE", "profesional_independiente", "Consultor en finanzas corporativas y levantamiento de capital semilla."),
    ("Elena", "Montenegro Díaz", "femenino", "tecnologia_digital", "Universidad Nacional de Ingeniería", "colaborador_empresa", "Ingeniera de datos; lidera proyectos de inteligencia artificial aplicada a la salud."),
    ("Santiago", "Vargas Ortiz", "masculino", "marketing", "Alcaldía de Managua", "colaborador_empresa", "Responsable de innovación pública; acompaña proyectos de gobierno digital."),
    ("Isabella", "Romero Sandino", "femenino", "diseno", "Instituto Nacional Tecnológico", "emprendedor", "Fundadora de un estudio de diseño industrial especializado en prototipado rápido."),
)

MENTORES_SIN_CONFIRMAR = (
    ("Gabriel", "Solórzano Matus", "masculino", "tecnologia_digital", "Claro Nicaragua", "colaborador_empresa", "Desarrollador móvil interesado en acompañar equipos universitarios."),
    ("Fátima", "Jarquín Rocha", "femenino", "marketing", "Grupo Pellas", "colaborador_empresa", "Gerente de marca con experiencia en consumo masivo."),
)

AREAS_EXPERIENCIA = (
    ("validacion_mercado", "Validación de mercado"),
    ("finanzas_costos", "Finanzas y costos"),
    ("desarrollo_software", "Desarrollo de software"),
    ("diseno_ux", "Diseño UX/UI"),
    ("propiedad_intelectual", "Propiedad intelectual"),
    ("marketing_digital", "Marketing digital"),
    ("operaciones_logistica", "Operaciones y logística"),
    ("sostenibilidad", "Sostenibilidad e impacto social"),
)

CERTIFICACIONES = (
    ("Design Thinking Practitioner", "IDEO U"),
    ("Lean Startup Coach", "Lean Startup Co."),
    ("Scrum Master Certificado", "Scrum Alliance"),
    ("Mentoría de Emprendimientos de Impacto", "INCAE Business School"),
    ("Google Project Management", "Google"),
    ("Finanzas para no financieros", "INCAE Business School"),
    ("AWS Certified Solutions Architect", "Amazon Web Services"),
)

TIPOS_RECONOCIMIENTO = (
    ("primer_lugar", "Primer lugar"),
    ("segundo_lugar", "Segundo lugar"),
    ("tercer_lugar", "Tercer lugar"),
    ("mencion_honorifica", "Mención honorífica"),
)

MOTIVOS = (
    ("cancelacion_inscripcion", "cambio_horario", "Cambio de horario personal", "participante"),
    ("cancelacion_inscripcion", "motivos_salud", "Motivos de salud", "participante"),
    ("cancelacion_inscripcion", "cierre_lista_espera", "Cierre de la lista de espera", "global"),
    ("cancelacion_inscripcion", "no_cumple_requisitos", "No cumple los requisitos de la actividad", "global"),
    ("cancelacion_actividad", "baja_demanda", "Baja cantidad de inscritos", "global"),
    ("cancelacion_actividad", "fuerza_mayor", "Caso fortuito o fuerza mayor", "global"),
    ("anulacion_participacion", "registro_erroneo", "Registro erróneo", "administracion"),
    ("cierre_propuesta", "objetivos_cumplidos", "Objetivos cumplidos", "global"),
    ("cierre_propuesta", "equipo_disuelto", "El equipo se disolvió", "global"),
    ("cierre_propuesta", "implementada_aliado", "Implementada con un aliado", "global"),
    ("cierre_propuesta", "fusion_propuestas", "Fusión con otra propuesta", "global"),
    ("excepcion_fase", "entregable_dispensado", "Entregable dispensado por coordinación", "global"),
    ("no_continua_equipo", "abandono", "Abandono del equipo", "global"),
    ("no_continua_equipo", "bajo_desempeno", "No alcanzó los criterios de la fase", "global"),
    ("pausa_fase", "pausa_academica", "Pausa por periodo de exámenes", "global"),
    ("rechazo_mentoria", "sin_disponibilidad", "Sin disponibilidad de agenda", "global"),
    ("rechazo_mentoria", "conflicto_interes", "Conflicto de interés", "global"),
    ("ajuste_puntos", "apoyo_extraordinario", "Apoyo extraordinario a la DIEM", "global"),
    ("ajuste_puntos", "correccion_registro", "Corrección de registro", "administracion"),
)

PROGRAMAS = (
    ("reto_innovacion_uam", "Reto de Innovación UAM", "Reto UAM", "concurso", "Concurso anual en el que equipos multidisciplinarios resuelven retos reales de la industria y la sociedad, desde la idea hasta el prototipo."),
    ("emprende_diem", "Programa de Emprendimiento DIEM", "Emprende DIEM", "programa", "Programa de preincubación para los equipos con mayor potencial, con mentoría especializada y validación comercial."),
    ("semana_innovacion", "Semana de la Innovación y el Emprendimiento", "Semana DIEM", "evento", "Encuentro anual con conferencias, talleres y exposición de proyectos estudiantiles."),
    ("bootcamp_design_thinking", "Bootcamp de Design Thinking", "Bootcamp DT", "formacion", "Formación intensiva de cinco días en metodologías centradas en las personas."),
)

FASES = {
    "reto": (
        ("Ideación", "Definición del problema, del usuario y de la propuesta de valor.", False,
         (("Ficha de la idea", True, "equipo"), ("Video pitch de dos minutos", True, "equipo"))),
        ("Validación", "Entrevistas con usuarios y ajuste del modelo de negocio con el mentor.", True,
         (("Informe de entrevistas", True, "equipo"), ("Lean Canvas", True, "equipo"), ("Bitácora individual", False, "persona"))),
        ("Prototipo y pitch final", "Construcción del prototipo y presentación ante el jurado.", False,
         (("Prototipo funcional", True, "equipo"), ("Pitch deck final", True, "equipo"))),
    ),
    "emprende": (
        ("Modelo de negocio", "Consolidación del modelo de negocio y de la estructura de costos.", True,
         (("Plan de negocio", True, "equipo"), ("Proyección financiera", True, "equipo"))),
        ("Validación comercial", "Ventas piloto y preparación para inversionistas.", False,
         (("Reporte de ventas piloto", True, "equipo"), ("Pitch para inversionistas", True, "equipo"))),
    ),
}

PROYECTOS = (
    ("AgroSense", "Los pequeños productores de café no saben cuándo regar y pierden cosechas por estrés hídrico.", "Sensores de humedad de bajo costo con alertas por SMS.", "Pequeños productores de café de Jinotega", "Cooperativas cafetaleras", "agtech", "cuaen_a", "empresa", "ods_2", "ods_13", "desempeno"),
    ("MediTurno", "Los pacientes esperan horas para ser atendidos en los centros de salud.", "Citas y fila virtual con notificaciones por WhatsApp.", "Pacientes de centros de salud", "Ministerio de Salud y clínicas privadas", "healthtech", "cuaen_q", "gobierno", "ods_3", "ods_10", "servicio"),
    ("EcoBloque", "El plástico de un solo uso termina en cauces y vertederos de Managua.", "Bloques de construcción fabricados con plástico reciclado.", "Familias de bajos ingresos", "Constructoras y alcaldías", "economia_circular", "cuaen_f", "ambiente", "ods_12", "ods_11", "proceso"),
    ("Aula Viva", "Los estudiantes rurales no tienen conectividad para reforzar sus clases.", "Plataforma de refuerzo escolar que funciona sin conexión.", "Estudiantes de secundaria rural", "Colegios y fundaciones educativas", "edtech", "cuaen_p", "academia", "ods_4", "ods_10", "sistema"),
    ("PagoFácil Mercados", "Los comerciantes de los mercados solo aceptan efectivo y pierden ventas.", "Billetera con pagos QR para comerciantes informales.", "Comerciantes de mercados populares", "Bancos y emisores de tarjetas", "fintech", "cuaen_k", "empresa", "ods_8", "ods_1", "canal"),
    ("AquaPura", "Muchas comunidades consumen agua sin tratar.", "Filtros cerámicos con plata coloidal fabricados localmente.", "Comunidades rurales sin agua potable", "ONG y alcaldías", "watertech", "cuaen_e", "sociedad", "ods_6", "ods_3", "desempeno"),
    ("Ruta Segura", "Los usuarios del transporte colectivo no saben cuándo llega su bus.", "Aplicación con rutas y tiempos de llegada en tiempo real.", "Usuarios del transporte colectivo", "Cooperativas de transporte", "movilidad", "cuaen_h", "gobierno", "ods_11", "ods_9", "servicio"),
    ("SolarKit Comunitario", "Las familias fuera de la red eléctrica dependen de candelas y queroseno.", "Kits solares con modelo de pago por uso.", "Familias sin acceso a la red eléctrica", "Distribuidoras de energía", "energytech", "cuaen_d", "sociedad", "ods_7", "ods_13", "modelo"),
    ("Señas Conecta", "Las personas sordas tienen dificultades para comunicarse en servicios públicos.", "Traductor de lengua de señas nicaragüense con inteligencia artificial.", "Comunidad sorda de Nicaragua", "Instituciones públicas y bancos", "inclusion", "cuaen_j", "sociedad", "ods_10", "ods_4", "desempeno"),
    ("Cacao Trace", "Los compradores internacionales exigen trazabilidad del cacao fino.", "Registro de trazabilidad desde la finca hasta la exportación.", "Productores de cacao fino de aroma", "Exportadores de cacao", "agtech", "cuaen_a", "empresa", "ods_8", "ods_12", "red"),
    ("BioEmpaque", "Los empaques de estereofón contaminan ríos y lagos.", "Empaques compostables elaborados con cáscara de plátano.", "Restaurantes y comedores", "Distribuidores de empaques", "cleantech", "cuaen_c", "ambiente", "ods_12", "ods_14", "desempeno"),
    ("LegalBot Pyme", "Constituir una pyme exige trámites confusos y costosos.", "Asistente conversacional que guía los trámites de constitución.", "Emprendedores formales e informales", "Bufetes y cámaras empresariales", "legaltech", "cuaen_m", "empresa", "ods_8", "ods_16", "servicio"),
    ("NutriLonchera", "Las loncheras escolares son poco nutritivas.", "Menús escolares balanceados con proveedores locales.", "Estudiantes de primaria", "Colegios privados", "foodtech", "cuaen_i", "academia", "ods_2", "ods_3", "red"),
    ("CiberEscudo Pyme", "Las pequeñas empresas no saben si están expuestas a ataques.", "Diagnóstico automatizado de ciberseguridad con plan de acción.", "Pequeñas y medianas empresas", "Gremios empresariales", "ciberseguridad", "cuaen_j", "empresa", "ods_9", "ods_8", "servicio"),
    ("Turismo Vivo Ometepe", "Las familias de Ometepe no llegan a los turistas sin intermediarios.", "Mercado digital de experiencias de turismo comunitario.", "Familias anfitrionas de Ometepe", "Turistas nacionales e internacionales", "otra", "cuaen_i", "sociedad", "ods_8", "ods_11", "canal"),
    ("Reciclatón App", "Los estudiantes no tienen incentivos para reciclar en el campus.", "Puntos canjeables por reciclar en estaciones inteligentes.", "Comunidad universitaria", "Universidades y patrocinadores", "economia_circular", "cuaen_e", "academia", "ods_12", "ods_13", "compromiso"),
    ("TalentoMatch", "Las empresas no encuentran pasantes con el perfil adecuado.", "Vinculación de pasantías con análisis de perfiles.", "Estudiantes de último año", "Departamentos de recursos humanos", "ia", "cuaen_n", "academia", "ods_8", "ods_4", "red"),
    ("DentiCheck", "Las caries infantiles se detectan demasiado tarde.", "Tamizaje odontológico a partir de fotografías del celular.", "Niños de comunidades rurales", "Clínicas odontológicas", "healthtech", "cuaen_q", "sociedad", "ods_3", "ods_10", "servicio"),
    ("Huerto Urbano 360", "Las familias urbanas no tienen espacio para cultivar.", "Kits de hidroponía vertical para hogares.", "Familias urbanas", "Supermercados y viveros", "foodtech", "cuaen_a", "sociedad", "ods_2", "ods_11", "sistema"),
    ("Gobierno a un Clic", "Los trámites municipales exigen varias visitas presenciales.", "Ventanilla digital municipal con seguimiento de trámites.", "Ciudadanos de municipios medianos", "Alcaldías", "govtech", "cuaen_o", "gobierno", "ods_16", "ods_9", "proceso"),
    ("ClimaAlerta", "Las comunidades ribereñas reciben tarde las alertas de inundación.", "Alertas tempranas por SMS con sensores de nivel de agua.", "Comunidades ribereñas", "Sistema de prevención de desastres", "climatetech", "cuaen_o", "gobierno", "ods_13", "ods_11", "servicio"),
    ("ArteNica Store", "Los artesanos de Masaya dependen de intermediarios para vender.", "Tienda en línea con logística para artesanos.", "Artesanos de Masaya", "Compradores nacionales y diáspora", "otra", "cuaen_g", "empresa", "ods_8", "ods_5", "canal"),
    ("MotoFix", "Los motociclistas pierden días de trabajo por mantenimiento.", "Mantenimiento preventivo de motos a domicilio.", "Repartidores y mototaxistas", "Empresas de reparto", "movilidad", "cuaen_g", "empresa", "ods_8", "ods_9", "servicio"),
    ("PsicoApoyo U", "Los universitarios no buscan ayuda emocional a tiempo.", "Acompañamiento emocional entre pares con supervisión profesional.", "Estudiantes universitarios", "Universidades", "healthtech", "cuaen_q", "academia", "ods_3", "ods_4", "servicio"),
    ("Kilómetro Cero", "La entrega de última milla congestiona la ciudad.", "Logística de última milla con bicicletas eléctricas.", "Comercios del centro de Managua", "Tiendas en línea", "movilidad", "cuaen_h", "empresa", "ods_11", "ods_13", "modelo"),
    ("FinanzasClaras", "Los jóvenes no saben administrar su primer salario.", "Educación financiera gamificada en el celular.", "Jóvenes de 18 a 25 años", "Cooperativas de ahorro", "fintech", "cuaen_p", "sociedad", "ods_4", "ods_1", "compromiso"),
    ("Tinte Natural", "Los tintes sintéticos contaminan las fuentes de agua.", "Tintes textiles elaborados con añil y plantas locales.", "Talleres textiles artesanales", "Marcas de moda sostenible", "cleantech", "cuaen_c", "empresa", "ods_12", "ods_5", "proceso"),
    ("Biblioteca Abierta", "Los libros de texto son caros para muchos estudiantes.", "Red de préstamo de libros entre estudiantes.", "Estudiantes universitarios", "Universidades y editoriales", "edtech", "cuaen_p", "academia", "ods_4", "ods_12", "red"),
    ("Café Circular", "La pulpa de café se desecha y contamina ríos.", "Harina alimenticia elaborada a partir de pulpa de café.", "Beneficios de café", "Panaderías e industria alimentaria", "economia_circular", "cuaen_c", "empresa", "ods_12", "ods_8", "proceso"),
    ("VoluntApp", "Las organizaciones no logran convocar voluntarios a tiempo.", "Plataforma de gestión de voluntariado universitario.", "Organizaciones sin fines de lucro", "Universidades y ONG", "civictech", "cuaen_s", "sociedad", "ods_17", "ods_4", "red"),
    ("ParqueoYa", "Encontrar parqueo en zonas comerciales toma demasiado tiempo.", "Ocupación de parqueos en tiempo real con sensores.", "Conductores urbanos", "Centros comerciales", "movilidad", "cuaen_h", "empresa", "ods_11", "ods_9", "servicio"),
    ("MamáSegura", "Muchas embarazadas abandonan sus controles prenatales.", "Seguimiento prenatal y recordatorios por WhatsApp.", "Mujeres embarazadas de zonas rurales", "Centros de salud", "healthtech", "cuaen_q", "sociedad", "ods_3", "ods_5", "servicio"),
    ("Agua para Todos", "Los pozos comunitarios fallan sin aviso.", "Monitoreo remoto del nivel y la calidad de los pozos.", "Comités de agua potable", "Alcaldías y ONG", "watertech", "cuaen_e", "gobierno", "ods_6", "ods_17", "sistema"),
    ("RoboLab Kids", "Los colegios públicos no tienen acceso a robótica educativa.", "Kits de robótica con materiales reciclados.", "Estudiantes de primaria", "Colegios públicos y fundaciones", "robotica", "cuaen_p", "academia", "ods_4", "ods_12", "sistema"),
    ("PescaJusta", "Los pescadores artesanales venden a precios muy bajos.", "Venta directa de pescado fresco a restaurantes.", "Pescadores artesanales de San Juan del Sur", "Restaurantes y hoteles", "foodtech", "cuaen_a", "empresa", "ods_14", "ods_8", "canal"),
    ("Casa Eficiente", "Las facturas eléctricas consumen gran parte del ingreso familiar.", "Auditorías energéticas residenciales con recomendaciones.", "Familias urbanas", "Distribuidoras de energía", "energytech", "cuaen_m", "sociedad", "ods_7", "ods_11", "servicio"),
    ("Ruta del Reciclaje", "Los recicladores informales no tienen rutas fijas ni precios justos.", "Plataforma que conecta hogares con recicladores organizados.", "Recicladores informales", "Empresas de reciclaje", "economia_circular", "cuaen_e", "sociedad", "ods_12", "ods_1", "red"),
    ("SaludMental Rural", "En las zonas rurales casi no hay psicólogos.", "Teleconsulta psicológica de bajo costo por llamada.", "Familias rurales", "Centros de salud y ONG", "healthtech", "cuaen_q", "sociedad", "ods_3", "ods_10", "servicio"),
    ("Granja Inteligente", "Los avicultores pierden aves por cambios de temperatura.", "Control automático de ventilación en galeras.", "Pequeños avicultores", "Distribuidores de insumos", "agtech", "cuaen_a", "empresa", "ods_2", "ods_9", "desempeno"),
    ("Trámite Joven", "Los jóvenes desconocen cómo obtener su primer empleo formal.", "Guía digital de documentos y entrevistas de trabajo.", "Jóvenes que buscan su primer empleo", "Ministerio del Trabajo y empresas", "civictech", "cuaen_n", "gobierno", "ods_8", "ods_4", "servicio"),
)

EQUIPOS_HACKATHON = (
    "Byte Rebels", "Pinoleros Digitales", "Code & Gallo Pinto", "Smart Managua", "Lago Data",
    "Volcán Labs", "Los Cuadrados", "Nica Hackers", "Agro Coders", "Semilla Tech",
)

EQUIPOS_EMPRENDE = ("Raíces", "Impulso Verde", "Norte Creativo", "Colibrí", "Brújula")

OBS_ENTREGA = (
    "", "", "Adjuntamos la versión final.", "Incluye los anexos solicitados.",
    "Corregimos los comentarios de la revisión anterior.", "Enlace con permisos de lectura.",
)
OBS_APROBADO = (
    "Cumple con todos los criterios.", "Muy buen trabajo, bien documentado.",
    "Aprobado. Buena profundidad en el análisis.", "Aprobado sin observaciones.",
)
OBS_CORRECCION = (
    "Falta evidencia de las entrevistas con usuarios.", "El análisis financiero no cuadra con el modelo.",
    "Revisar la segmentación de clientes.", "El video supera el tiempo permitido.",
)
OBS_MENTOR = (
    "El equipo mostró buena capacidad de pivotar tras las entrevistas.",
    "Recomiendo profundizar en el segmento de clientes que paga.",
    "La propuesta de valor está clara; falta validar el precio.",
    "Equipo comprometido; asistió a todas las sesiones de mentoría.",
    "Deben priorizar el prototipo mínimo antes de agregar funciones.",
)
OBS_DECISION = (
    "El equipo cumple con los entregables de la fase.", "Avanza a la siguiente fase.",
    "Buen desempeño general; avanza.", "Aprobado por el comité de evaluación.",
)
OBS_MENTORIA = (
    "Se realizaron seis sesiones de mentoría; el equipo cumplió los acuerdos.",
    "Acompañamiento completo; el equipo presentó un prototipo sólido.",
    "Sesiones quincenales; buen avance en validación de mercado.",
    "El equipo aprovechó la mentoría para ajustar su modelo de ingresos.",
)

REGLAS = (
    ("val_formacion", "Validación en formación", {"tipo_actividad": "formacion"}, "validacion", None, 10),
    ("val_evento", "Asistencia a eventos", {"tipo_actividad": "evento"}, "validacion", None, 5),
    ("val_voluntariado", "Voluntariado DIEM", {"tipo_actividad": "comunidad_voluntariado"}, "validacion", None, 15),
    ("val_programa", "Programa de emprendimiento", {"tipo_actividad": "programa"}, "validacion", None, 30),
    ("val_proyecto", "Proyecto de innovación", {"tipo_actividad": "proyecto_innovacion"}, "validacion", None, 20),
    ("val_concurso", "Participación en concursos", {"tipo_actividad": "concurso"}, "validacion", None, 20),
    ("val_otra", "Otras actividades", {"tipo_actividad": "otra"}, "validacion", None, 5),
    ("val_primer_lugar", "Primer lugar en concurso", {"tipo_actividad": "concurso", "tipo_reconocimiento": "primer_lugar"}, "validacion", None, 60),
    ("val_segundo_lugar", "Segundo lugar en concurso", {"tipo_actividad": "concurso", "tipo_reconocimiento": "segundo_lugar"}, "validacion", None, 45),
    ("val_tercer_lugar", "Tercer lugar en concurso", {"tipo_actividad": "concurso", "tipo_reconocimiento": "tercer_lugar"}, "validacion", None, 35),
    ("val_mencion", "Mención honorífica en concurso", {"tipo_actividad": "concurso", "tipo_reconocimiento": "mencion_honorifica"}, "validacion", None, 25),
    ("val_formacion_parcial", "Formación no completada", {"tipo_actividad": "formacion", "estado_participacion": "no_completo"}, "validacion", None, 3),
    ("fase_reto_validacion", "Ingreso a Validación del Reto UAM", {"programa": "reto_innovacion_uam"}, "ingreso_fase", 2, 10),
    ("fase_reto_prototipo", "Ingreso a Prototipo del Reto UAM", {"programa": "reto_innovacion_uam"}, "ingreso_fase", 3, 15),
    ("culmina_reto", "Culminación del Reto UAM", {"programa": "reto_innovacion_uam"}, "culminacion", None, 40),
    ("culmina_emprende", "Culminación de Emprende DIEM", {"programa": "emprende_diem"}, "culminacion", None, 50),
)


@dataclass(frozen=True)
class Plan:
    clave: str
    nombre: str
    tipo: str
    inicio: int
    duracion: int
    final: str
    inscritos: int
    programa: str = ""
    edicion: str = ""
    descripcion: str = ""
    cupo: int | None = None
    modalidad: str = "presencial"
    lugar: str = "Campus UAM, Managua"
    alcance: str = "institucional"
    externos: bool = False
    equipos: int = 0
    fases: str = ""
    continua: str = ""
    rol: str = "participante"
    puntos_base: int | None = None
    cancelada: int = 0


RETO = "Equipos multidisciplinarios resuelven retos propuestos por empresas aliadas."
SEMANA = "Conferencias, talleres y feria de proyectos estudiantiles."
BOOTCAMP = "Cinco días de inmersión en empatía, ideación y prototipado."

PLANES = (
    Plan("reto_a", "Reto de Innovación UAM", "concurso", -800, 70, "finalizada", 52, "reto_innovacion_uam", "anio", RETO, cupo=60, equipos=11, fases="reto"),
    Plan("semana_a", "Semana de la Innovación y el Emprendimiento", "evento", -775, 5, "finalizada", 130, "semana_innovacion", "anio", SEMANA, cupo=200, alcance="nacional", externos=True),
    Plan("bootcamp_1", "Bootcamp de Design Thinking", "formacion", -700, 5, "finalizada", 42, "bootcamp_design_thinking", "Cohorte 1", BOOTCAMP, cupo=35),
    Plan("lean_canvas", "Taller: Introducción al Lean Canvas", "formacion", -665, 1, "finalizada", 38, descripcion="Cómo describir un modelo de negocio en una sola página.", modalidad="virtual", lugar=""),
    Plan("reforestacion", "Jornada de reforestación en El Crucero", "comunidad_voluntariado", -640, 1, "finalizada", 28, descripcion="Siembra de 500 árboles nativos junto a la comunidad.", lugar="Reserva Natural El Crucero, Managua", alcance="local", rol="voluntario", puntos_base=20),
    Plan("mujeres_innovan", "Conferencia: Mujeres que innovan", "evento", -610, 1, "finalizada", 70, descripcion="Fundadoras nicaragüenses comparten su camino emprendedor.", modalidad="virtual", lugar="", alcance="nacional", externos=True),
    Plan("emprende_1", "Programa de Emprendimiento DIEM", "programa", -560, 110, "finalizada", 0, "emprende_diem", "Cohorte 1", "Preincubación de los equipos finalistas del Reto de Innovación.", fases="emprende", continua="reto_a"),
    Plan("hackathon", "Hackathon: Ciudades inteligentes", "concurso", -520, 2, "finalizada", 36, descripcion="48 horas para crear soluciones de movilidad y servicios urbanos.", cupo=40, alcance="nacional", externos=True, equipos=8),
    Plan("finanzas", "Taller: Finanzas para emprendedores", "formacion", -480, 3, "finalizada", 40, descripcion="Costos, punto de equilibrio y flujo de caja para emprendimientos.", modalidad="hibrida"),
    Plan("reto_b", "Reto de Innovación UAM", "concurso", -430, 75, "finalizada", 62, "reto_innovacion_uam", "anio", RETO, cupo=70, equipos=13, fases="reto"),
    Plan("semana_b", "Semana de la Innovación y el Emprendimiento", "evento", -405, 5, "finalizada", 150, "semana_innovacion", "anio", SEMANA, cupo=220, alcance="nacional", externos=True),
    Plan("bootcamp_2", "Bootcamp de Design Thinking", "formacion", -340, 5, "finalizada", 40, "bootcamp_design_thinking", "Cohorte 2", BOOTCAMP, cupo=35),
    Plan("feria_ciencias", "Feria de ciencias en colegios públicos", "comunidad_voluntariado", -300, 1, "finalizada", 24, descripcion="Estudiantes UAM acompañan a colegios públicos en sus proyectos de ciencias.", lugar="Colegio Público República de Cuba, Managua", alcance="local", rol="voluntario"),
    Plan("foro_ia", "Foro: Inteligencia artificial aplicada a los negocios", "evento", -260, 1, "finalizada", 90, descripcion="Casos reales de adopción de inteligencia artificial en empresas de la región.", modalidad="hibrida", lugar="Auditorio UAM, Managua", alcance="nacional", externos=True),
    Plan("emprende_2", "Programa de Emprendimiento DIEM", "programa", -230, 110, "finalizada", 0, "emprende_diem", "Cohorte 2", "Preincubación de los equipos finalistas del Reto de Innovación.", fases="emprende", continua="reto_b"),
    Plan("laboratorio", "Laboratorio de prototipado rápido", "proyecto_innovacion", -200, 30, "finalizada", 20, descripcion="Proyecto de innovación abierta con el Fab Lab de la UAM.", cupo=20, lugar="Fab Lab UAM, Managua"),
    Plan("visita_tecnica", "Visita técnica a parque industrial", "otra", -180, 1, "cancelada", 18, descripcion="Recorrido por plantas de manufactura de exportación.", cupo=30, lugar="Zona Franca Las Mercedes, Managua", alcance="local", cancelada=10),
    Plan("pitch", "Taller: Pitch efectivo", "formacion", -150, 1, "finalizada", 45, descripcion="Estructura, narrativa y práctica de un pitch de tres minutos."),
    Plan("bootcamp_3", "Bootcamp de Design Thinking", "formacion", -120, 5, "finalizada", 35, "bootcamp_design_thinking", "Cohorte 3", BOOTCAMP, cupo=35),
    Plan("alfabetizacion", "Alfabetización digital para adultos mayores", "comunidad_voluntariado", -95, 14, "finalizada", 22, descripcion="Voluntarios enseñan el uso básico del celular y la banca en línea.", lugar="Centro Comunitario Altagracia, Managua", alcance="local", rol="voluntario"),
    Plan("reto_c", "Reto de Innovación UAM", "concurso", -75, 90, "en_curso", 68, "reto_innovacion_uam", "anio", RETO, cupo=75, equipos=14, fases="reto"),
    Plan("diplomado", "Diplomado en Gestión de la Innovación", "formacion", -40, 75, "en_curso", 34, descripcion="Diplomado de diez semanas sobre estrategia, portafolio y cultura de innovación.", cupo=35, modalidad="hibrida"),
    Plan("economia_circular", "Charla: Economía circular en la industria", "evento", -15, 1, "cancelada", 26, descripcion="Experiencias de empresas nicaragüenses que aprovechan sus residuos.", lugar="Auditorio UAM, Managua", cancelada=5),
    Plan("webinar_pi", "Webinar: Propiedad intelectual para startups", "evento", 12, 1, "publicada", 48, descripcion="Marcas, patentes y derechos de autor para proteger tu emprendimiento.", modalidad="virtual", lugar="", alcance="nacional", externos=True, puntos_base=3),
    Plan("bootcamp_4", "Bootcamp de Design Thinking", "formacion", 30, 5, "publicada", 36, "bootcamp_design_thinking", "Cohorte 4", BOOTCAMP, cupo=30),
    Plan("semana_c", "Semana de la Innovación y el Emprendimiento", "evento", 45, 5, "publicada", 85, "semana_innovacion", "anio", SEMANA, cupo=250, alcance="nacional", externos=True),
    Plan("emprende_3", "Programa de Emprendimiento DIEM", "programa", 60, 110, "publicada", 18, "emprende_diem", "Cohorte 3", "Preincubación para equipos con un prototipo validado.", cupo=30, equipos=4, fases="emprende"),
    Plan("hackathon_agro", "Hackathon AgroTech", "concurso", 90, 2, "borrador", 0, descripcion="Soluciones digitales para productores agropecuarios.", cupo=48, alcance="nacional", externos=True, equipos=1),
    Plan("impresion_3d", "Taller de prototipado con impresión 3D", "formacion", 75, 2, "borrador", 0, descripcion="Del modelo digital a la pieza física en dos sesiones.", cupo=20, lugar="Fab Lab UAM, Managua"),
)

ESTADOS_RETO_EN_CURSO = (
    ("en_curso", 2), ("listo", 2), ("en_curso", 2), ("revision_manual", 1), ("en_curso", 2),
    ("no_continua", 0), ("en_pausa", 1), ("en_curso", 2), ("listo", 2), ("atrasado", 1),
    ("en_curso", 2), ("no_continua", 1), ("en_curso", 1), ("en_curso", 2),
)


@dataclass
class EquipoDemo:
    equipo: Equipo
    lider: RudiUser
    miembros: list
    propuesta: Propuesta | None = None
    mentor: MentorProfile | None = None
    asignaciones: list = field(default_factory=list)
    retirados: list = field(default_factory=list)
    completo: bool = False


########################################################################################


def slug(texto):
    plano = "".join(c for c in normalize("NFD", texto) if not combining(c))
    return "".join(c for c in plano.lower() if c.isalnum() or c == ".")


class Demo:
    def __init__(self):
        self.rng = Random(SEMILLA)
        self.ahora = now()
        self.hoy = localdate()
        self.clave = make_password(PASSWORD)
        self.usados = set()
        self.alta = {}
        self.propension = {}
        self.cuenta_de = {}
        self.finalistas = {}
        self.ediciones = set()
        self.proyecto = 0
        self.estudiantes = []
        self.externos = []
        self.docentes = []
        self.mentores = []
        self.conteo = {}

    # ------------------------------------------------------------------ tiempo

    def dia(self, offset):
        return self.hoy + timedelta(days=offset)

    def momento(self, d, hora=None):
        h = self.rng.randint(8, 17) if hora is None else hora
        return make_aware(datetime.combine(d, time(h, self.rng.randint(0, 59))))

    def pasado(self, valor):
        return min(valor, self.ahora - timedelta(minutes=30))

    def entre(self, a, b):
        b = self.pasado(b)
        if b <= a:
            return a
        return a + (b - a) * self.rng.random()

    # ------------------------------------------------------------------ utilidades

    def unico(self, base, existe):
        n = 1
        valor = base
        while valor in self.usados or existe(valor):
            n += 1
            valor = f"{base}{n}"
        self.usados.add(valor)
        return valor

    def staff(self):
        return self.rng.choice(self.personal)

    def enlace(self):
        token = "".join(self.rng.choice(ascii_letters + digits) for _ in range(33))
        return f"https://drive.google.com/file/d/{token}/view"

    def codigo_union(self):
        while True:
            codigo = "".join(self.rng.choice(ascii_uppercase + digits) for _ in range(8))
            if codigo not in self.usados and not Equipo.objects.filter(codigo_union=codigo).exists():
                self.usados.add(codigo)
                return codigo

    def telefono(self):
        while True:
            numero = f"+505{self.rng.choice('578')}{self.rng.randint(1000000, 9999999)}"
            if not is_valid_number(parse(numero)):
                continue
            if numero not in self.usados and not RudiUser.objects.filter(telefono=numero).exists():
                self.usados.add(numero)
                return numero

    def cedula(self, nacimiento):
        while True:
            valor = (
                f"{self.rng.choice(('001', '081', '121', '161', '241', '281', '401', '441', '561', '601'))}"
                f"{nacimiento:%d%m%y}{self.rng.randint(0, 9999):04d}"
                f"{self.rng.choice('ABCDEFGHJKLMNPQRSTUVWXY')}"
            )
            if valor not in self.usados and not IdentificadorUser.objects.filter(valor_normalizado=valor).exists():
                self.usados.add(valor)
                return valor

    def carnet(self, anio):
        while True:
            valor = f"{anio % 100:02d}{self.rng.randint(0, 999999):06d}"
            if valor not in self.usados and not IdentificadorUser.objects.filter(valor_normalizado=valor).exists():
                self.usados.add(valor)
                return valor

    def e(self, entidad, codigo):
        return self.estados[entidad][codigo]

    def elegir(self, pool, k):
        orden = sorted(pool, key=lambda p: self.rng.random() ** (1 / self.propension.get(p.pk, 1.0)), reverse=True)
        return orden[:k]

    def contar(self, clave, n=1):
        self.conteo[clave] = self.conteo.get(clave, 0) + n

    # ------------------------------------------------------------------ catálogos

    def cargar_catalogos(self):
        self.estados = {
            entidad: dict(modelo.objects.values_list("codigo", "pk"))
            for entidad, modelo in ESTADOS.items()
        }
        self.tipos = dict(TipoActividad.objects.values_list("codigo", "pk"))
        self.roles = dict(RolParticipacion.objects.values_list("codigo", "pk"))
        self.tipos_id = dict(TipoIdentificador.objects.values_list("codigo", "pk"))
        self.carreras = list(Carrera.objects.filter(is_active=True))
        self.facultades = {f.codigo: f for f in Facultad.objects.all()}
        self.tipos_mentor = {t.codigo: t for t in TipoMentor.objects.all()}
        self.municipios = list(
            Municipio.objects.filter(nombre__in=("Managua", "León", "Granada", "Masaya", "Estelí", "Matagalpa", "Jinotepe", "Chinandega"))
        )
        valor = Parametro.objects.filter(codigo="registro.dominio_institucional").values_list("valor", flat=True).first()
        self.dominio = valor if isinstance(valor, str) and valor else "uamv.edu.ni"
        self.grupo_cliente = Group.objects.get(name=ApiUserTypes.CLIENT.value)
        self.grupo_personal = Group.objects.get(name=ApiUserTypes.STAFF.value)

        self.motivos = {}
        for ambito, codigo, etiqueta, visibilidad in MOTIVOS:
            self.motivos[codigo], _ = Motivo.objects.get_or_create(
                ambito=ambito, codigo=codigo, defaults={"etiqueta": etiqueta, "visibilidad": visibilidad}
            )

        self.reconocimientos = {}
        for codigo, etiqueta in TIPOS_RECONOCIMIENTO:
            self.reconocimientos[codigo], _ = TipoReconocimiento.objects.get_or_create(codigo=codigo, defaults={"etiqueta": etiqueta})

        self.areas = []
        for codigo, etiqueta in AREAS_EXPERIENCIA:
            area, _ = AreaExperiencia.objects.get_or_create(codigo=codigo, defaults={"etiqueta": etiqueta})
            self.areas.append(area)

        self.instituciones = {}
        for nombre, tipo in INSTITUCIONES:
            inst = Institucion.objects.filter(nombre__iexact=nombre).first()
            if inst is None:
                inst = Institucion.objects.create(nombre=nombre, tipo=tipo, normalizada_at=self.ahora)
            self.instituciones[nombre] = inst

        self.programas = {}
        for codigo, nombre, corto, tipo, descripcion in PROGRAMAS:
            self.programas[codigo], _ = Programa.objects.get_or_create(
                codigo=codigo,
                defaults={"nombre": nombre, "nombre_corto": corto, "descripcion": descripcion, "tipo_actividad_id": self.tipos[tipo]},
            )

        if ReglaPuntuacion.objects.filter(is_active=True).exists():
            print("  Ya existen reglas de puntuación activas; se usan las existentes.")
            return

        vigencia = DateRange(date(self.hoy.year - 4, 1, 1), None, bounds="[)")
        for codigo, etiqueta, criterios, evento, fase_orden, puntos in REGLAS:
            campos = {}
            for clave, valor in criterios.items():
                if clave == "tipo_actividad":
                    campos["tipo_actividad_id"] = self.tipos[valor]
                elif clave == "programa":
                    campos["programa"] = self.programas[valor]
                elif clave == "tipo_reconocimiento":
                    campos["tipo_reconocimiento"] = self.reconocimientos[valor]
                elif clave == "estado_participacion":
                    campos["estado_participacion_id"] = self.e("participacion", valor)
            ReglaPuntuacion.objects.create(
                codigo=codigo, etiqueta=etiqueta, evento=evento, fase_orden=fase_orden,
                puntos=puntos, vigencia=vigencia, **campos,
            )

    # ------------------------------------------------------------------ personas

    def crear_cuenta(self, *, username, correo, nombre, apellido, creada, verificada, grupo):
        with ignore(PROTECT_USER):
            cuenta = ApiUser.objects.create(
                created_at=creada,
                updated_at=creada,
                email=correo,
                email_verified_at=(creada + timedelta(minutes=12)) if verificada else None,
                first_name=nombre,
                is_active=True,
                last_name=apellido,
                password=self.clave,
                username=username,
            )
        ApiUserGroups.objects.create(api_user=cuenta, group=grupo)
        return cuenta

    def crear_personal(self):
        self.personal = []
        creada = self.momento(self.dia(-1000), 9)
        for username, nombre, apellido in PERSONAL:
            self.personal.append(
                self.crear_cuenta(
                    username=username, correo=f"{username}@{self.dominio}", nombre=nombre,
                    apellido=apellido, creada=creada, verificada=True, grupo=self.grupo_personal,
                )
            )

    def crear_persona(self, *, genero, creada, nacimiento, institucional=False, nombre=None,
                      apellido=None, estado="activa", origen="usuario"):
        sexo = genero if genero != "sin_declara" else self.rng.choice(("femenino", "masculino"))
        nombre = nombre or self.rng.choice(NOMBRES_F if sexo == "femenino" else NOMBRES_M)
        apellido = apellido or f"{self.rng.choice(APELLIDOS)} {self.rng.choice(APELLIDOS)}"
        base = slug(f"{nombre.split()[0]}.{apellido.split()[0]}")
        username = self.unico(
            base,
            lambda v: ApiUser.objects.filter(username__iexact=v).exists()
            or ApiUser.objects.filter(email__istartswith=f"{v}@").exists(),
        )
        dominio = self.dominio if institucional else self.rng.choice(DOMINIOS_PERSONALES)
        cuenta = self.crear_cuenta(
            username=username, correo=f"{username}@{dominio}", nombre=nombre, apellido=apellido,
            creada=creada, verificada=(estado != "pendiente_verificacion"), grupo=self.grupo_cliente,
        )
        persona = RudiUser.objects.create(
            created_at=creada,
            updated_at=creada,
            estado_id=self.e("usuario", estado),
            etnia=self.rng.choice(ETNIAS),
            fecha_nacimiento=nacimiento,
            genero=genero,
            origen=origen,
            talla=self.rng.choice(TALLAS),
            telefono=self.telefono() if self.rng.random() < 0.85 else "",
            user=cuenta,
        )
        self.cuenta_de[persona.pk] = cuenta
        self.alta[persona.pk] = creada
        self.propension[persona.pk] = self.rng.lognormvariate(0, 0.7)
        return persona

    def identificar(self, persona, tipo, valor, creada, *, verificado=False, main=True):
        IdentificadorUser.objects.create(
            created_at=creada,
            is_main=main,
            tipo_id=self.tipos_id[tipo],
            user=persona,
            valor=valor,
            verificado_at=(creada + timedelta(days=2)) if verificado else None,
            verificado_por=self.personal[0] if verificado else None,
        )

    def genero(self):
        r = self.rng.random()
        return "femenino" if r < 0.53 else "masculino" if r < 0.97 else "sin_declara"

    def crear_estudiantes(self, n):
        niveles = ("primero", "segundo", "tercero", "cuarto", "quinto", "sexto")
        for _ in range(n):
            iniciada = self.rng.randint(self.hoy.year - 5, self.hoy.year)
            nacimiento = date(iniciada - 18 - self.rng.randint(0, 2), self.rng.randint(1, 12), self.rng.randint(1, 28))
            desde = max(date(iniciada, 2, 1), self.dia(-900))
            creada = self.pasado(self.momento(min(desde + timedelta(days=self.rng.randint(0, 60)), self.dia(-20))))
            persona = self.crear_persona(genero=self.genero(), creada=creada, nacimiento=nacimiento, institucional=True)
            self.identificar(persona, "carnet_uam", self.carnet(iniciada), creada, verificado=self.rng.random() < 0.7)
            if self.rng.random() < 0.3:
                self.identificar(persona, "cedula", self.cedula(nacimiento), creada, main=False)
            profile = EstudianteProfile.objects.create(user=persona, verificado_at=creada, created_at=creada, updated_at=creada)
            carrera = self.rng.choice(self.carreras)
            ordinal = self.hoy.year - iniciada + 1
            nivel = niveles[ordinal - 1] if ordinal <= (carrera.duracion or 5) else "egresado"
            EstudianteCarrera.objects.create(
                carrera=carrera, created_at=creada, is_main=True, iniciada_en=iniciada, nivel=nivel, profile=profile,
            )
            if self.rng.random() < 0.08:
                otra = self.rng.choice([c for c in self.carreras if c.pk != carrera.pk])
                EstudianteCarrera.objects.create(
                    carrera=otra, cerrada_at=creada + timedelta(days=200), created_at=creada,
                    is_main=False, iniciada_en=max(iniciada - 1, 2000), profile=profile,
                )
            self.estudiantes.append(persona)

    def crear_externos(self, n):
        for _ in range(n):
            nacimiento = date(self.rng.randint(1985, 2006), self.rng.randint(1, 12), self.rng.randint(1, 28))
            creada = self.pasado(self.momento(self.dia(self.rng.randint(-850, -20))))
            persona = self.crear_persona(genero=self.genero(), creada=creada, nacimiento=nacimiento)
            self.identificar(persona, "cedula", self.cedula(nacimiento), creada, verificado=self.rng.random() < 0.5)
            ocupacion = self.rng.choice(("estudiante", "estudiante", "colaborador_empresa", "emprendedor", "profesional_independiente"))
            institucion = self.rng.choice(list(self.instituciones.values()))
            ExternoProfile.objects.create(
                carrera_externa=self.rng.choice(CARRERAS_EXTERNAS) if ocupacion == "estudiante" else "",
                created_at=creada,
                institucion=institucion,
                ocupacion=ocupacion,
                user=persona,
                verificado_at=creada,
            )
            self.externos.append(persona)

    def crear_docentes(self):
        creada = self.momento(self.dia(-980), 10)
        for nombre, apellido, genero, facultad, nivel, cargo in DOCENTES:
            nacimiento = date(self.rng.randint(1962, 1988), self.rng.randint(1, 12), self.rng.randint(1, 28))
            persona = self.crear_persona(
                genero=genero, creada=creada, nacimiento=nacimiento, institucional=True,
                nombre=nombre, apellido=apellido, origen="sistema",
            )
            self.identificar(persona, "cedula", self.cedula(nacimiento), creada, verificado=True)
            DocenteProfile.objects.create(
                cargo=cargo, created_at=creada, facultad=self.facultades.get(facultad),
                nivel_academico=nivel, user=persona, verificado_at=creada,
            )
            self.propension[persona.pk] = 0.0001
            self.docentes.append(persona)

    def perfil_mentor(self, persona, tipo, descripcion, creada, *, confirmado=True):
        mentor = MentorProfile.objects.create(
            confirmado_at=(creada + timedelta(days=3)) if confirmado else None,
            confirmado_por=self.personal[0] if confirmado else None,
            created_at=creada,
            descripcion_profesional=descripcion,
            municipio=self.rng.choice(self.municipios) if self.municipios else None,
            nivel_academico=self.rng.choice(("licenciatura", "maestria", "maestria", "doctorado")),
            necesidades_formacion=self.rng.choice(("", "Herramientas de mentoría remota.", "Metodologías ágiles aplicadas a la mentoría.")),
            tipo_mentor=self.tipos_mentor.get(tipo),
            user=persona,
            verificado_at=creada,
        )
        for i, area in enumerate(self.rng.sample(self.areas, 2)):
            MentorAreaExperiencia.objects.create(area=area, created_at=creada, is_main=(i == 0), profile=mentor)
        for nombre, institucion in self.rng.sample(CERTIFICACIONES, self.rng.randint(1, 2)):
            MentorCertificacion.objects.create(
                created_at=creada, institucion=institucion, nombre=nombre, profile=mentor,
                year=self.rng.randint(2015, self.hoy.year),
            )
        return mentor

    def crear_mentores(self):
        for indice, tipo, descripcion in DOCENTES_MENTORES:
            persona = self.docentes[indice]
            self.mentores.append(self.perfil_mentor(persona, tipo, descripcion, self.alta[persona.pk]))
        for grupo, confirmado in ((MENTORES, True), (MENTORES_SIN_CONFIRMAR, False)):
            for nombre, apellido, genero, tipo, institucion, ocupacion, descripcion in grupo:
                nacimiento = date(self.rng.randint(1970, 1992), self.rng.randint(1, 12), self.rng.randint(1, 28))
                creada = self.momento(self.dia(-960 if confirmado else -self.rng.randint(4, 12)), 11)
                persona = self.crear_persona(
                    genero=genero, creada=creada, nacimiento=nacimiento, nombre=nombre,
                    apellido=apellido, origen="sistema" if confirmado else "usuario",
                )
                self.identificar(persona, "cedula", self.cedula(nacimiento), creada, verificado=confirmado)
                ExternoProfile.objects.create(
                    created_at=creada, institucion=self.instituciones[institucion],
                    ocupacion=ocupacion, user=persona, verificado_at=creada,
                )
                self.propension[persona.pk] = 0.0001
                mentor = self.perfil_mentor(persona, tipo, descripcion, creada, confirmado=confirmado)
                if confirmado:
                    self.mentores.append(mentor)

    def crear_sin_perfil(self):
        for estado, rango, n in (("pendiente_verificacion", (-6, -1), 6), ("verificada", (-15, -2), 4)):
            for _ in range(n):
                creada = self.pasado(self.momento(self.dia(self.rng.randint(*rango))))
                nacimiento = date(self.rng.randint(2000, 2007), self.rng.randint(1, 12), self.rng.randint(1, 28))
                self.crear_persona(genero=self.genero(), creada=creada, nacimiento=nacimiento, estado=estado)
                self.contar("personas sin perfil")

    # ------------------------------------------------------------------ inscripciones

    def inscribir(self, act, persona, cuando, *, propia):
        ocupados, cupo, espera = Actividad.objects.values_list("inscritos_activos", "cupo", "admite_lista_espera").get(pk=act.pk)
        datos = {
            "actividad": act,
            "created_at": cuando,
            "updated_at": cuando,
            "creada_por": None if propia else self.staff(),
            "origen": "usuario" if propia else "sistema",
            "user": persona,
        }
        if cupo is not None and ocupados >= cupo:
            if not espera:
                return None
            ultima = Inscripcion.objects.filter(actividad=act).aggregate(m=Max("posicion_espera"))["m"]
            datos |= {"estado_id": self.e("inscripcion", "en_espera"), "posicion_espera": (ultima or 0) + 1}
        elif propia:
            datos["estado_id"] = self.e("inscripcion", "pendiente")
        else:
            datos |= {"estado_id": self.e("inscripcion", "confirmada"), "confirmada_at": cuando}
        with ignore(VENTANA):
            inscripcion = Inscripcion.objects.create(**datos)
        self.contar("inscripciones")
        return inscripcion

    def cerrar_inscripcion(self, inscripcion, codigo, motivo, cuando):
        Inscripcion.objects.filter(pk=inscripcion.pk).update(
            cerrada_at=cuando, estado_id=self.e("inscripcion", codigo), motivo=self.motivos[motivo], posicion_espera=None,
        )

    def confirmar_pendientes(self, act, limite, fraccion=1.0):
        for inscripcion in Inscripcion.objects.filter(actividad=act, estado_id=self.e("inscripcion", "pendiente")):
            if self.rng.random() > fraccion:
                continue
            cuando = self.pasado(min(inscripcion.created_at + timedelta(days=self.rng.randint(1, 4)), limite))
            Inscripcion.objects.filter(pk=inscripcion.pk).update(
                confirmada_at=max(cuando, inscripcion.created_at), estado_id=self.e("inscripcion", "confirmada"),
            )

    def gestionar_inscripciones(self, act, plan, cierre):
        abiertas = list(Inscripcion.objects.filter(actividad=act, cerrada_at__isnull=True, posicion_espera__isnull=True))
        pendientes = [i for i in abiertas if i.estado_id == self.e("inscripcion", "pendiente")]
        if len(pendientes) > 15:
            rechazada = self.rng.choice(pendientes)
            self.cerrar_inscripcion(rechazada, "rechazada", "no_cumple_requisitos", self.pasado(rechazada.created_at + timedelta(days=2)))
            abiertas.remove(rechazada)
        for inscripcion in self.rng.sample(abiertas, max(1, len(abiertas) // 25)) if abiertas else ():
            cuando = self.pasado(min(inscripcion.created_at + timedelta(days=self.rng.randint(1, 6)), cierre))
            self.cerrar_inscripcion(
                inscripcion, "cancelada", self.rng.choice(("cambio_horario", "motivos_salud")),
                max(cuando, inscripcion.created_at),
            )
        if plan.final == "publicada":
            self.confirmar_pendientes(act, cierre, 0.6)
            return
        self.confirmar_pendientes(act, cierre)
        for inscripcion in Inscripcion.objects.filter(actividad=act, cerrada_at__isnull=True, posicion_espera__isnull=False):
            self.cerrar_inscripcion(inscripcion, "cancelada", "cierre_lista_espera", self.pasado(cierre))

    # ------------------------------------------------------------------ actividades

    def etiqueta_edicion(self, plan, inicio):
        if not plan.programa:
            return ""
        etiqueta = str(inicio.year) if plan.edicion == "anio" else plan.edicion
        while (plan.programa, etiqueta) in self.ediciones or Actividad.objects.filter(
            programa=self.programas[plan.programa], etiqueta_edicion__iexact=etiqueta
        ).exists():
            etiqueta += " B"
        self.ediciones.add((plan.programa, etiqueta))
        return etiqueta

    def ejecutar(self, plan):
        inicio = self.dia(plan.inicio)
        fin = inicio + timedelta(days=plan.duracion - 1)
        publicacion = min(self.momento(inicio - timedelta(days=35), 9), self.momento(self.dia(-12), 9))
        creada = min(self.momento(inicio - timedelta(days=50), 10), publicacion - timedelta(days=5))
        cierra = self.momento(inicio - timedelta(days=2), 23)
        cancelacion = self.momento(inicio - timedelta(days=plan.cancelada), 11) if plan.final == "cancelada" else None
        limite = min(cierra, cancelacion - timedelta(days=1)) if cancelacion else cierra
        edicion = self.etiqueta_edicion(plan, inicio)
        con_equipos = plan.equipos > 0 or bool(plan.fases)

        act = Actividad.objects.create(
            admite_equipos=con_equipos,
            alcance=plan.alcance,
            anio=inicio.year,
            created_at=creada,
            updated_at=creada,
            cupo=plan.cupo,
            descripcion=plan.descripcion,
            enlace_evidencia="",
            equipo_max=5 if con_equipos else None,
            equipo_min=3 if con_equipos else None,
            estado_id=self.e("actividad", "borrador"),
            etiqueta_edicion=edicion,
            fecha_fin=fin,
            fecha_inicio=inicio,
            inscripcion_abre_at=publicacion,
            inscripcion_cierra_at=cierra,
            lugar=plan.lugar,
            modalidad=plan.modalidad,
            nombre=plan.nombre,
            programa=self.programas.get(plan.programa),
            puntos_base=plan.puntos_base,
            tipo_actividad_id=self.tipos[plan.tipo],
        )
        self.contar("actividades")
        responsables = self.rng.sample(self.docentes, 2)
        ActividadResponsable.objects.create(actividad=act, created_at=creada, rol="coordinacion", user=responsables[0])
        if self.rng.random() < 0.6:
            ActividadResponsable.objects.create(
                actividad=act, created_at=creada, rol=self.rng.choice(("facilitacion", "apoyo", "logistica")), user=responsables[1],
            )
        fases = self.crear_fases(act, plan, inicio, fin, creada) if plan.fases else []

        if plan.final == "borrador":
            return

        Actividad.objects.filter(pk=act.pk).update(estado_id=self.e("actividad", "publicada"), publicada_at=publicacion)

        equipos = []
        if plan.continua:
            equipos = self.continuar_equipos(act, plan, publicacion)
        else:
            pool = [p for p in self.estudiantes + (self.externos if plan.externos else []) if self.alta[p.pk] < publicacion]
            personas = self.elegir(pool, min(plan.inscritos, len(pool)))
            momentos = sorted(self.entre(publicacion, limite) for _ in personas)
            for persona, cuando in zip(personas, momentos, strict=True):
                self.inscribir(act, persona, cuando, propia=self.rng.random() < 0.7)
            self.gestionar_inscripciones(act, plan, limite)

        if plan.final == "cancelada":
            Actividad.objects.filter(pk=act.pk).update(
                cancelada_at=cancelacion,
                estado_id=self.e("actividad", "cancelada"),
                motivo=self.motivos[self.rng.choice(("baja_demanda", "fuerza_mayor"))],
                motivo_descripcion="Se notificó a todas las personas inscritas por correo.",
            )
            return

        if not plan.continua and plan.equipos:
            equipos = self.formar_equipos(act, plan, publicacion, limite)

        if plan.final == "publicada":
            return

        Actividad.objects.filter(pk=act.pk).update(estado_id=self.e("actividad", "en_curso"))
        self.crear_participaciones(act, plan, inicio, equipos)

        if fases:
            arranque = self.momento(inicio, 9) - timedelta(days=self.rng.randint(1, 4))
            for ed in equipos:
                self.asignar_mentor(act, ed, arranque, declinar=self.rng.random() < 0.12)
            for _ in range(3):
                self.mentoria_actividad(act, "jurado", arranque)
            if plan.final == "en_curso":
                for ed, (modo, indice) in zip(equipos, ESTADOS_RETO_EN_CURSO, strict=False):
                    self.recorrer_en_curso(act, ed, fases, modo, indice)
                for ed in equipos[:3]:
                    if not ed.equipo.congelado_at:
                        self.asignar_mentor(act, ed, self.ahora - timedelta(days=self.rng.randint(1, 3)), tipo="mentoria_tecnica", pendiente=True)
            else:
                for ed in equipos:
                    self.recorrer_historico(act, ed, fases)
        elif plan.tipo == "evento":
            for _ in range(2):
                self.mentoria_actividad(act, "charla", self.momento(inicio - timedelta(days=20)))

        if plan.final == "en_curso":
            return

        if equipos:
            self.premiar(act, plan, edicion, fin, [ed for ed in equipos if ed.completo or not fases])
        self.validar(act, plan, inicio, fin, equipos)
        Actividad.objects.filter(pk=act.pk).update(estado_id=self.e("actividad", "finalizada"))
        cierre = self.pasado(self.momento(fin + timedelta(days=1), 17))
        for asignacion in AsignacionMentor.objects.filter(actividad=act, estado_id=self.e("asignacion_mentor", "confirmada")):
            AsignacionMentor.objects.filter(pk=asignacion.pk).update(
                estado_id=self.e("asignacion_mentor", "finalizada"),
                finalizada_at=max(cierre, asignacion.respondida_at),
                observaciones=self.rng.choice(OBS_MENTORIA),
            )
        if fases:
            self.cerrar_propuestas(plan, equipos, fin)

    def crear_fases(self, act, plan, inicio, fin, creada):
        plantilla = FASES[plan.fases]
        tramo = plan.duracion // len(plantilla)
        fases = []
        for i, (nombre, descripcion, observacion, entregables) in enumerate(plantilla):
            fi = inicio + timedelta(days=i * tramo)
            ff = fin if i == len(plantilla) - 1 else fi + timedelta(days=tramo - 1)
            fase = ActividadFase.objects.create(
                actividad=act, created_at=creada, descripcion=descripcion, fecha_fin=ff, fecha_inicio=fi,
                nombre=nombre, orden=i + 1, requiere_observacion_mentor=observacion,
            )
            for j, (nombre_e, obligatorio, sujeto) in enumerate(entregables):
                ActividadEntregable.objects.create(
                    created_at=creada,
                    criterio_revision="Se revisa la completitud, la claridad y la evidencia presentada.",
                    descripcion=f"{nombre_e} de la fase {nombre.lower()}.",
                    fase=fase,
                    fecha_limite=ff - timedelta(days=2),
                    is_obligatorio=obligatorio,
                    nombre=nombre_e,
                    orden=j + 1,
                    sujeto=sujeto,
                )
            fases.append(fase)
        return fases

    # ------------------------------------------------------------------ equipos

    def crear_propuesta(self, act, ed, cuando, *, clasificada=True):
        datos = PROYECTOS[self.proyecto % len(PROYECTOS)]
        self.proyecto += 1
        nombre, problema, solucion, beneficiario, cliente, vertical, sector, ambito, ods1, ods2, tipo = datos
        while Propuesta.objects.filter(nombre__iexact=nombre).exists():
            nombre += " II"
        campos = {}
        if clasificada:
            campos = {
                "etapa_desarrollo": self.rng.choice(("estructuracion", "preincubacion", "preincubacion", "incubacion")),
                "mrl": f"mrl_{self.rng.randint(1, 4)}",
                "nivel_formalizacion": self.rng.choice(("iniciativa", "proyecto")),
                "ods_principal": ods1,
                "ods_secundario": ods2,
                "sector_aplicacion": sector,
                "tipo_innovacion": tipo,
                "trl": f"trl_{self.rng.randint(2, 5)}",
                "vertical": vertical,
                "clasificada_at": self.pasado(cuando + timedelta(days=self.rng.randint(5, 15))),
            }
        else:
            campos = {"nivel_formalizacion": "idea"}
        propuesta = Propuesta.objects.create(
            actividad_origen=act,
            ambito_aplicacion=ambito,
            anio_ingreso=cuando.year,
            cliente_adoptante=cliente,
            created_at=cuando,
            updated_at=cuando,
            enlace_expediente=self.enlace(),
            estado_id=self.e("propuesta", "activa"),
            nombre=nombre,
            problema=problema,
            solucion=solucion,
            usuario_beneficiario=beneficiario,
            **campos,
        )
        for persona in ed.miembros:
            lider = persona.pk == ed.lider.pk
            PropuestaIntegrante.objects.create(
                created_at=cuando, desde=cuando.date(), is_contacto=lider, propuesta=propuesta,
                rol="responsable" if lider else "integrante", user=persona,
            )
        tutor = ActividadResponsable.objects.filter(actividad=act).values_list("user_id", flat=True).first()
        if tutor:
            PropuestaIntegrante.objects.create(created_at=cuando, desde=cuando.date(), propuesta=propuesta, rol="docente_tutor", user_id=tutor)
        self.contar("propuestas")
        return propuesta

    def nuevo_equipo(self, act, nombre, miembros, cuando, propuesta=None):
        lider = miembros[0]
        equipo = Equipo.objects.create(
            actividad=act, codigo_union=self.codigo_union(), created_at=cuando, updated_at=cuando,
            creado_por=lider, nombre=nombre, propuesta=propuesta,
        )
        for i, persona in enumerate(miembros):
            EquipoMiembro.objects.create(
                created_at=cuando + timedelta(hours=i * 3), equipo=equipo, is_lider=(i == 0), user=persona,
            )
        self.contar("equipos")
        return EquipoDemo(equipo=equipo, lider=lider, miembros=list(miembros), propuesta=propuesta)

    def formar_equipos(self, act, plan, desde, hasta):
        personas = [
            i.user for i in Inscripcion.objects.filter(actividad=act, cerrada_at__isnull=True, posicion_espera__isnull=True).select_related("user")
        ]
        self.rng.shuffle(personas)
        equipos = []
        nombres = EQUIPOS_HACKATHON if plan.tipo == "concurso" and not plan.fases else EQUIPOS_EMPRENDE
        for n in range(plan.equipos):
            tam = self.rng.choice((3, 4, 4, 5, 5))
            if len(personas) < 3:
                break
            miembros, personas = personas[:tam], personas[tam:]
            cuando = self.entre(desde, hasta)
            if plan.fases == "reto":
                ed = self.nuevo_equipo(act, PROYECTOS[self.proyecto % len(PROYECTOS)][0], miembros, cuando)
                propuesta = self.crear_propuesta(act, ed, cuando, clasificada=not (plan.final == "en_curso" and n % 3 == 2))
                Equipo.objects.filter(pk=ed.equipo.pk).update(propuesta=propuesta)
                ed.propuesta = propuesta
            else:
                ed = self.nuevo_equipo(act, nombres[n % len(nombres)], miembros, cuando)
            equipos.append(ed)
        return equipos

    def continuar_equipos(self, act, plan, publicacion):
        equipos = []
        for previo in self.finalistas.get(plan.continua, []):
            cuando = publicacion + timedelta(days=self.rng.randint(1, 5))
            miembros = [previo.lider, *[m for m in previo.miembros if m.pk != previo.lider.pk and m not in previo.retirados]]
            for persona in miembros:
                self.inscribir(act, persona, cuando, propia=False)
            ed = self.nuevo_equipo(act, previo.equipo.nombre, miembros, cuando + timedelta(days=1), previo.propuesta)
            PropuestaActividad.objects.create(
                actividad=act, created_at=cuando, propuesta=previo.propuesta, rol="participa",
                resultado="Admitido en la cohorte de preincubación.",
            )
            equipos.append(ed)
        return equipos

    def crear_participaciones(self, act, plan, inicio, equipos):
        de_equipo = {}
        for ed in equipos:
            for persona in ed.miembros:
                de_equipo[persona.pk] = (ed.equipo, persona.pk == ed.lider.pk)
        creada = self.momento(inicio, 8)
        ids = []
        inscritos = set()
        for inscripcion in Inscripcion.objects.filter(actividad=act, estado_id=self.e("inscripcion", "confirmada")):
            equipo, lider = de_equipo.get(inscripcion.user_id, (None, False))
            rol = "lider_equipo" if lider else "integrante_equipo" if equipo else plan.rol
            p = Participacion.objects.create(
                actividad=act, anio=inicio.year, created_at=creada, updated_at=creada, equipo=equipo,
                estado_id=self.e("participacion", "registrada"), inscripcion=inscripcion,
                rol_id=self.roles[rol], user_id=inscripcion.user_id,
            )
            ids.append(p.pk)
            inscritos.add(inscripcion.user_id)
        extras = []
        if plan.tipo == "evento":
            extras = [(p, "expositor") for p in self.rng.sample(self.docentes + [m.user for m in self.mentores], 2)]
        elif plan.tipo == "formacion":
            libres = [p for p in self.estudiantes if p.pk not in inscritos and self.alta[p.pk] < creada]
            extras = [(p, "monitor") for p in self.rng.sample(libres, min(1, len(libres)))]
        elif plan.tipo == "concurso":
            extras = [(self.rng.choice(self.estudiantes), "representante_uam")] if plan.alcance == "nacional" else []
        for persona, rol in extras:
            if persona.pk in inscritos:
                continue
            p = Participacion.objects.create(
                actividad=act, anio=inicio.year, created_at=creada, updated_at=creada,
                estado_id=self.e("participacion", "registrada"), rol_id=self.roles[rol], user=persona,
            )
            ids.append(p.pk)
        Participacion.objects.filter(pk__in=ids).update(estado_id=self.e("participacion", "en_curso"))
        self.contar("participaciones", len(ids))

    # ------------------------------------------------------------------ mentorías

    def asignar_mentor(self, act, ed, cuando, *, tipo="mentoria_negocio", declinar=False, pendiente=False):
        ocupados = set(AsignacionMentor.objects.filter(actividad=act, equipo=ed.equipo).values_list("mentor_id", flat=True))
        mentor = self.rng.choice([m for m in self.mentores if m.pk not in ocupados])
        asignacion = AsignacionMentor.objects.create(
            actividad=act, created_at=cuando, equipo=ed.equipo, estado_id=self.e("asignacion_mentor", "propuesta"),
            mentor=mentor, propuesta_at=cuando, tipo_acompanamiento=tipo,
        )
        self.contar("asignaciones de mentor")
        if pendiente:
            return
        respuesta = self.pasado(cuando + timedelta(days=self.rng.randint(1, 3)))
        if declinar:
            AsignacionMentor.objects.filter(pk=asignacion.pk).update(
                estado_id=self.e("asignacion_mentor", "declinada"), finalizada_at=respuesta,
                motivo=self.motivos[self.rng.choice(("sin_disponibilidad", "conflicto_interes"))],
                respondida_at=respuesta,
            )
            self.asignar_mentor(act, ed, respuesta, tipo=tipo)
            return
        AsignacionMentor.objects.filter(pk=asignacion.pk).update(
            estado_id=self.e("asignacion_mentor", "confirmada"), respondida_at=respuesta,
        )
        ed.mentor = mentor
        ed.asignaciones.append(asignacion.pk)
        if ed.propuesta and not PropuestaIntegrante.objects.filter(propuesta=ed.propuesta, user=mentor.user, hasta__isnull=True).exists():
            PropuestaIntegrante.objects.create(
                created_at=respuesta, desde=respuesta.date(), propuesta=ed.propuesta, rol="mentor", user=mentor.user,
            )

    def mentoria_actividad(self, act, tipo, cuando):
        ocupados = set(AsignacionMentor.objects.filter(actividad=act, equipo__isnull=True).values_list("mentor_id", flat=True))
        mentor = self.rng.choice([m for m in self.mentores if m.pk not in ocupados])
        cuando = self.pasado(cuando)
        asignacion = AsignacionMentor.objects.create(
            actividad=act, created_at=cuando, estado_id=self.e("asignacion_mentor", "propuesta"),
            mentor=mentor, propuesta_at=cuando, tipo_acompanamiento=tipo,
        )
        AsignacionMentor.objects.filter(pk=asignacion.pk).update(
            estado_id=self.e("asignacion_mentor", "confirmada"),
            respondida_at=self.pasado(cuando + timedelta(days=1)),
        )
        self.contar("asignaciones de mentor")

    # ------------------------------------------------------------------ fases

    def abrir_fase(self, ed, fase):
        cuando = self.pasado(self.momento(fase.fecha_inicio, 8))
        return EquipoFase.objects.create(
            created_at=cuando, updated_at=cuando, equipo=ed.equipo, estado_id=self.e("equipo_fase", "en_curso"), fase=fase,
        )

    def entregas(self, ef):
        return list(Entrega.objects.filter(equipo_fase=ef).select_related("entregable").order_by("entregable__orden", "user_id"))

    def version(self, ed, entrega, fecha, *, revision="", mentor=""):
        fecha = min(fecha, self.hoy)
        autor = self.cuenta_de[entrega.user_id or ed.lider.pk]
        creada = self.pasado(self.momento(fecha))
        version = EntregaVersion.objects.create(
            created_at=creada, enlace=self.enlace(), entrega=entrega, fecha_recepcion=fecha,
            observacion=self.rng.choice(OBS_ENTREGA), origen="autoservicio", registrada_por=autor,
        )
        self.contar("versiones de entregas")
        if mentor:
            EntregaVersion.objects.filter(pk=version.pk).update(observacion_mentor=mentor)
        if revision:
            EntregaVersion.objects.filter(pk=version.pk).update(
                observacion_revision=self.rng.choice(OBS_APROBADO if revision == "aprobado" else OBS_CORRECCION),
                revisada_at=max(creada, self.pasado(self.momento(fecha + timedelta(days=2)))),
                revisada_por=self.staff(),
                revision=revision,
            )

    def fecha_en(self, fase, a=0.3, b=0.85):
        largo = (fase.fecha_fin - fase.fecha_inicio).days
        return fase.fecha_inicio + timedelta(days=self.rng.randint(int(largo * a), max(int(largo * a), int(largo * b))))

    def completar_entregas(self, ed, ef, fase, dispensada=None):
        for entrega in self.entregas(ef):
            if not entrega.entregable.is_obligatorio and self.rng.random() < 0.3:
                continue
            fecha = self.fecha_en(fase, 0.3, 0.7)
            nota = self.rng.choice(OBS_MENTOR) if self.rng.random() < 0.3 else ""
            if dispensada is not None and entrega.pk == dispensada.pk:
                self.version(ed, entrega, fecha, revision="correccion")
            elif self.rng.random() < 0.25:
                self.version(ed, entrega, fecha, revision="correccion", mentor=nota)
                self.version(ed, entrega, fecha + timedelta(days=3), revision="aprobado")
            else:
                self.version(ed, entrega, fecha, revision="aprobado", mentor=nota)

    def observar(self, ed, ef, fase):
        if fase.requiere_observacion_mentor or self.rng.random() < 0.4:
            EquipoFase.objects.filter(pk=ef.pk).update(
                mentor_observo_at=self.pasado(self.momento(fase.fecha_fin - timedelta(days=2))),
                observacion_mentor=self.rng.choice(OBS_MENTOR),
            )

    def integrantes(self, ef, ed, cuando):
        vivos = list(EquipoMiembro.objects.filter(equipo=ed.equipo, retirado_at__isnull=True).values_list("user_id", flat=True))
        EquipoFaseIntegrante.objects.bulk_create(
            EquipoFaseIntegrante(created_at=cuando, equipo_fase=ef, participo=self.rng.random() > 0.04, user_id=u) for u in vivos
        )

    def aprobar(self, ed, ef, fase, *, excepcion=False):
        cuando = self.pasado(self.momento(fase.fecha_fin, 16))
        dispensada = None
        if excepcion:
            obligatorias = [e for e in self.entregas(ef) if e.entregable.is_obligatorio]
            dispensada = self.rng.choice(obligatorias)
        self.completar_entregas(ed, ef, fase, dispensada)
        self.observar(ed, ef, fase)
        self.integrantes(ef, ed, cuando)
        cambios = {
            "cerrada_at": cuando,
            "decidida_at": cuando,
            "decidida_por": self.staff(),
            "estado_id": self.e("equipo_fase", "aprobada"),
            "observacion": self.rng.choice(OBS_DECISION),
        }
        if dispensada is not None:
            Entrega.objects.filter(pk=dispensada.pk).update(dispensada_at=cuando)
            cambios |= {
                "condiciones": f"Presentar «{dispensada.entregable.nombre}» corregido en la siguiente fase.",
                "condiciones_vencen": fase.fecha_fin + timedelta(days=14),
                "estado_id": self.e("equipo_fase", "aprobada_excepcion"),
                "motivo": self.motivos["entregable_dispensado"],
                "motivo_descripcion": "El equipo presentó una versión parcial; se dispensa con condiciones.",
            }
        EquipoFase.objects.filter(pk=ef.pk).update(**cambios)

    def no_continua(self, ed, ef, fase):
        cuando = self.pasado(self.momento(fase.fecha_fin, 16))
        entregas = self.entregas(ef)
        if entregas and self.rng.random() < 0.6:
            self.version(ed, entregas[0], self.fecha_en(fase), revision="correccion")
        EquipoFase.objects.filter(pk=ef.pk).update(
            cerrada_at=cuando,
            decidida_at=cuando,
            decidida_por=self.staff(),
            estado_id=self.e("equipo_fase", "no_continua"),
            motivo=self.motivos[self.rng.choice(("abandono", "bajo_desempeno"))],
            motivo_descripcion="El equipo no presentó los entregables obligatorios de la fase.",
            observacion="Se agradece la participación del equipo.",
        )
        Equipo.objects.filter(pk=ed.equipo.pk).update(congelado_at=cuando)
        ed.equipo.congelado_at = cuando
        for pk in ed.asignaciones:
            AsignacionMentor.objects.filter(pk=pk, estado_id=self.e("asignacion_mentor", "confirmada")).update(
                estado_id=self.e("asignacion_mentor", "finalizada"), finalizada_at=cuando,
                observaciones="El equipo no continuó en el programa.",
            )

    def retirar(self, ed, cuando):
        candidatos = [m for m in ed.miembros if m.pk != ed.lider.pk]
        if len(ed.miembros) < 4 or not candidatos:
            return
        persona = self.rng.choice(candidatos)
        EquipoMiembro.objects.filter(equipo=ed.equipo, user=persona, retirado_at__isnull=True).update(retirado_at=cuando)
        if ed.propuesta:
            PropuestaIntegrante.objects.filter(propuesta=ed.propuesta, user=persona, hasta__isnull=True).update(hasta=cuando.date())
        ed.retirados.append(persona)

    def recorrer_historico(self, act, ed, fases):
        corte = len(fases) if self.rng.random() > 0.18 else self.rng.randint(0, len(fases) - 1)
        for i, fase in enumerate(fases):
            ef = self.abrir_fase(ed, fase)
            if i == corte:
                self.no_continua(ed, ef, fase)
                return
            self.aprobar(ed, ef, fase, excepcion=self.rng.random() < 0.1)
            if i == 0 and not ed.retirados and self.rng.random() < 0.15:
                self.retirar(ed, self.pasado(self.momento(fase.fecha_fin, 18)))
        ed.completo = True

    def recorrer_en_curso(self, act, ed, fases, modo, indice):
        for i, fase in enumerate(fases[:indice]):
            ef = self.abrir_fase(ed, fase)
            self.aprobar(ed, ef, fase, excepcion=(i == 0 and self.rng.random() < 0.1))
        fase = fases[indice]
        ef = self.abrir_fase(ed, fase)
        if modo == "no_continua":
            self.no_continua(ed, ef, fase)
            return
        hasta = min(fase.fecha_fin, self.hoy - timedelta(days=1))
        largo = max((hasta - fase.fecha_inicio).days, 1)
        for entrega in self.entregas(ef):
            fecha = fase.fecha_inicio + timedelta(days=self.rng.randint(max(1, largo // 3), largo))
            r = self.rng.random()
            if modo == "listo" or (modo == "revision_manual" and r < 0.7):
                if entrega.entregable.is_obligatorio or r < 0.5:
                    self.version(ed, entrega, fecha, revision="aprobado")
            elif modo == "revision_manual":
                self.version(ed, entrega, fecha, revision="correccion", mentor=self.rng.choice(OBS_MENTOR))
                self.version(ed, entrega, min(fecha + timedelta(days=2), self.hoy))
            elif modo in ("atrasado", "en_pausa"):
                if r < 0.35:
                    self.version(ed, entrega, fecha, revision="aprobado")
            elif r < 0.4:
                self.version(ed, entrega, fecha, revision="aprobado")
            elif r < 0.65:
                self.version(ed, entrega, fecha)
            elif r < 0.8:
                self.version(ed, entrega, fecha, mentor=self.rng.choice(OBS_MENTOR))
            elif r < 0.9:
                self.version(ed, entrega, fecha, revision="correccion")
        if modo in ("listo", "revision_manual") or self.rng.random() < 0.5:
            self.observar(ed, ef, fase)
        if modo == "revision_manual":
            EquipoFase.objects.filter(pk=ef.pk).update(
                estado_id=self.e("equipo_fase", "revision_manual"), revision_el=self.dia(3),
            )
        elif modo == "en_pausa":
            EquipoFase.objects.filter(pk=ef.pk).update(
                estado_id=self.e("equipo_fase", "en_pausa"), motivo=self.motivos["pausa_academica"],
                motivo_descripcion="Dos integrantes están en periodo de exámenes finales.",
            )
        elif modo == "atrasado":
            EquipoFase.objects.filter(pk=ef.pk).update(
                observacion="Completar las entregas pendientes antes del plazo indicado.", plazo=self.dia(5),
            )

    # ------------------------------------------------------------------ cierre de actividades

    def premiar(self, act, plan, edicion, fin, candidatos):
        tipos = ("primer_lugar", "segundo_lugar", "tercer_lugar", "mencion_honorifica")
        if plan.fases == "emprende":
            tipos = ("primer_lugar",)
        ganadores = self.rng.sample(candidatos, min(len(tipos), len(candidatos)))
        titulo = f"{act.nombre} {edicion}".strip()
        for posicion, (ed, tipo) in enumerate(zip(ganadores, tipos, strict=False), start=1):
            for p in Participacion.objects.filter(actividad=act, equipo=ed.equipo, anulada_at__isnull=True).exclude(user__in=ed.retirados):
                Reconocimiento.objects.create(
                    created_at=self.pasado(self.momento(fin, 18)),
                    descripcion=f"{self.reconocimientos[tipo].etiqueta} — {titulo}",
                    enlace_evidencia="",
                    otorgado_en=fin,
                    participacion=p,
                    posicion=posicion if tipo != "mencion_honorifica" else None,
                    tipo=self.reconocimientos[tipo],
                )
                self.contar("reconocimientos")
        completos = [ed for ed in candidatos if ed.propuesta]
        self.finalistas[plan.clave] = (ganadores + [ed for ed in completos if ed not in ganadores])[:5] if plan.fases == "reto" else []

    def validar(self, act, plan, inicio, fin, equipos):
        estado_equipo = {}
        retirados = set()
        for ed in equipos:
            estado_equipo[ed.equipo.pk] = ed.completo or not plan.fases
            retirados.update(p.pk for p in ed.retirados)
        grupos = {"finalizada": [], "no_completo": [], "retirada": []}
        for p in Participacion.objects.filter(actividad=act, anulada_at__isnull=True):
            if p.user_id in retirados:
                grupos["retirada"].append(p.pk)
            elif p.equipo_id and not estado_equipo.get(p.equipo_id, True):
                grupos["no_completo"].append(p.pk)
            elif plan.tipo == "formacion" and self.rng.random() < 0.08:
                grupos["no_completo"].append(p.pk)
            elif self.rng.random() < 0.03:
                grupos["retirada"].append(p.pk)
            else:
                grupos["finalizada"].append(p.pk)
        validada = self.pasado(self.momento(fin + timedelta(days=self.rng.randint(2, 6)), 10))
        for codigo, ids in grupos.items():
            cambios = {"estado_id": self.e("participacion", codigo), "fecha_fin": fin, "fecha_inicio": inicio}
            if codigo != "retirada":
                cambios |= {"validada_at": validada, "validada_por": self.staff()}
            Participacion.objects.filter(pk__in=ids).update(**cambios)

    def cerrar_propuestas(self, plan, equipos, fin):
        cuando = self.pasado(self.momento(fin + timedelta(days=10), 11))
        siguen = {ed.propuesta.pk for ed in self.finalistas.get(plan.clave, []) if ed.propuesta}
        for ed in equipos:
            if not ed.propuesta or ed.propuesta.pk in siguen:
                continue
            if not ed.completo:
                destino, motivo = "cerrada", "equipo_disuelto"
            elif plan.fases == "emprende":
                destino, motivo = self.rng.choice((
                    ("implementada", "implementada_aliado"), ("implementada", "implementada_aliado"),
                    ("activa", ""), ("en_pausa", ""), ("finalizada", "objetivos_cumplidos"), ("integrada", "fusion_propuestas"),
                ))
            else:
                destino, motivo = self.rng.choice((
                    ("finalizada", "objetivos_cumplidos"), ("activa", ""), ("en_pausa", ""), ("cerrada", "equipo_disuelto"),
                ))
            if destino == "activa":
                continue
            cambios = {"estado_id": self.e("propuesta", destino)}
            if motivo:
                cambios |= {"cerrada_at": cuando, "motivo": self.motivos[motivo], "motivo_descripcion": "Cierre registrado por la coordinación DIEM."}
            Propuesta.objects.filter(pk=ed.propuesta.pk).update(**cambios)

    # ------------------------------------------------------------------ extras

    def anular_participaciones(self):
        for clave in ("semana_a", "pitch"):
            p = (
                Participacion.objects.filter(actividad__nombre__in=[pl.nombre for pl in PLANES if pl.clave == clave],
                                             estado_id=self.e("participacion", "finalizada"), created_at__lt=self.ahora)
            )
            opciones = list(p)
            if not opciones:
                continue
            p = self.rng.choice(opciones)
            Participacion.objects.filter(pk=p.pk).update(
                anulada_at=self.pasado(p.validada_at + timedelta(days=6)),
                estado_id=self.e("participacion", "anulada"),
                motivo=self.motivos["registro_erroneo"],
                motivo_descripcion="La persona no asistió; se registró por error en la lista de asistencia.",
            )
            self.contar("participaciones anuladas")

    def ajustes_puntos(self):
        con_puntos = list(RudiUser.objects.filter(movimientos__isnull=False, pk__in=[p.pk for p in self.estudiantes]).distinct()[:60])
        if not con_puntos:
            return
        ajustes = (
            (15, "apoyo_extraordinario", "Apoyo en la logística de la Semana de la Innovación.", -380),
            (10, "apoyo_extraordinario", "Representó a la UAM en el encuentro nacional de emprendimiento.", -300),
            (20, "apoyo_extraordinario", "Facilitó un taller de introducción a Figma para estudiantes.", -140),
            (-5, "correccion_registro", "Corrección por puntos duplicados de una asistencia.", -120),
            (10, "apoyo_extraordinario", "Voluntariado en la feria vocacional UAM.", -60),
            (25, "apoyo_extraordinario", "Mentoría a estudiantes de primer ingreso.", -20),
            (5, "apoyo_extraordinario", "Apoyo en la difusión del Reto de Innovación.", -8),
        )
        creados = []
        for puntos, motivo, descripcion, offset in ajustes:
            cuando = self.pasado(self.momento(self.dia(offset)))
            creados.append(MovimientoPunto.objects.create(
                anio=cuando.year, created_at=cuando, descripcion=descripcion, motivo=self.motivos[motivo],
                origen="manual", puntos=puntos, registrado_por=self.personal[0], user=self.rng.choice(con_puntos),
            ))
            self.contar("ajustes manuales de puntos")
        original = creados[1]
        cuando = self.pasado(original.created_at + timedelta(days=9))
        MovimientoPunto.objects.create(
            anio=original.anio, created_at=cuando, descripcion="El ajuste se registró a la persona equivocada.",
            motivo=self.motivos["correccion_registro"], origen="reverso", puntos=-original.puntos,
            registrado_por=self.personal[1], revierte=original, user=original.user,
        )
        MovimientoPunto.objects.filter(pk=original.pk).update(revertido_at=cuando)

    def duplicados(self):
        con_cedula = list(
            RudiUser.objects.filter(pk__in=[p.pk for p in self.estudiantes], identificadores__tipo_id=self.tipos_id["cedula"])
            .select_related("user")[:3]
        )
        candidatos = []
        for i, original in enumerate(con_cedula):
            cuenta = original.user
            nombre = cuenta.first_name.split()[0]
            apellido = cuenta.last_name if i != 1 else cuenta.last_name.split()[0]
            if i == 2:
                nombre = f"{'María' if original.genero == 'femenino' else 'José'} {nombre}"
            creada = self.pasado(self.momento(self.dia(-self.rng.randint(2, 9))))
            copia = self.crear_persona(
                genero=original.genero, creada=creada, nacimiento=original.fecha_nacimiento,
                nombre=nombre, apellido=apellido, origen="sistema",
            )
            valor = IdentificadorUser.objects.filter(user=original, tipo_id=self.tipos_id["cedula"]).values_list("valor", flat=True).first()
            if i == 0 and valor:
                self.identificar(copia, "pasaporte", valor, creada)
            else:
                self.identificar(copia, "cedula", self.cedula(original.fecha_nacimiento), creada)
            ExternoProfile.objects.create(
                created_at=creada, institucion=self.rng.choice(list(self.instituciones.values())),
                ocupacion="colaborador_empresa", user=copia, verificado_at=creada,
            )
            registrar_candidatos(copia.pk)
            candidatos.append(copia)
        if len(candidatos) == 3:
            par = PosibleDuplicado.objects.filter(estado="pendiente", user_a=candidatos[2]).first() or (
                PosibleDuplicado.objects.filter(estado="pendiente", user_b=candidatos[2]).first()
            )
            if par:
                PosibleDuplicado.objects.filter(pk=par.pk).update(
                    decidido_at=self.pasado(self.momento(self.dia(-1))), decidido_por=self.personal[1], estado="distintos",
                    motivo="Se verificó con los documentos de identidad: son hermanos gemelos.",
                )
        self.contar("posibles duplicados", PosibleDuplicado.objects.filter(created_at__gte=self.ahora).count())

    def suspender(self):
        persona = self.rng.choice(self.estudiantes)
        RudiUser.objects.filter(pk=persona.pk).update(estado_id=self.e("usuario", "suspendida"))

    def retrofechar(self):
        participacion = Participacion.objects.filter(pk=OuterRef("participacion_id"))
        equipo_fase = EquipoFase.objects.filter(pk=OuterRef("equipo_fase_id"))
        nuevos = MovimientoPunto.objects.filter(created_at__gte=self.ahora)
        with ignore(READONLY_ASIENTO):
            nuevos.filter(origen="automatico", evento="validacion").update(created_at=Subquery(participacion.values("validada_at")[:1]))
            nuevos.filter(origen="automatico", evento="ingreso_fase").update(created_at=Subquery(equipo_fase.values("created_at")[:1]))
            nuevos.filter(origen="automatico", evento="culminacion").update(created_at=Subquery(equipo_fase.values("cerrada_at")[:1]))
            nuevos.filter(origen="reverso", participacion__isnull=False).update(created_at=Subquery(participacion.values("anulada_at")[:1]))
            MovimientoPunto.objects.filter(revertido_at__gte=self.ahora, participacion__isnull=False).update(
                revertido_at=Subquery(participacion.values("anulada_at")[:1])
            )
        Entrega.objects.filter(created_at__gte=self.ahora).update(created_at=Subquery(equipo_fase.values("created_at")[:1]))
        PropuestaActividad.objects.filter(created_at__gte=self.ahora, rol="origina").update(
            created_at=Subquery(Propuesta.objects.filter(pk=OuterRef("propuesta_id")).values("created_at")[:1])
        )

    def cerrar_periodos(self):
        anios = sorted(set(Participacion.objects.filter(anio__lt=self.hoy.year - 1).values_list("anio", flat=True)))
        for anio in anios:
            if not IndicadorPeriodo.objects.filter(anio=anio).exists():
                cerrar_periodo(anio=anio, cerrado_por=self.personal[0])
                self.contar("años cerrados")

    # ------------------------------------------------------------------ orquestación

    def correr(self):
        set_actor(ActorTypes.ADMIN)
        pasos = (
            ("Catálogos, programas y reglas de puntos", self.cargar_catalogos),
            ("Personal DIEM", self.crear_personal),
            ("Docentes", self.crear_docentes),
            ("Mentores", self.crear_mentores),
            ("Estudiantes UAM", lambda: self.crear_estudiantes(240)),
            ("Participantes externos", lambda: self.crear_externos(45)),
            ("Cuentas sin perfil", self.crear_sin_perfil),
        )
        for nombre, paso in pasos:
            print(f"- {nombre}...")
            paso()
        for plan in sorted(PLANES, key=lambda p: p.inicio):
            print(f"- Actividad: {plan.nombre} ({plan.final}, {self.dia(plan.inicio)})...")
            self.ejecutar(plan)
        for nombre, paso in (
            ("Anulaciones", self.anular_participaciones),
            ("Ajustes manuales de puntos", self.ajustes_puntos),
            ("Posibles duplicados", self.duplicados),
            ("Suspensión de una cuenta", self.suspender),
            ("Ajuste de fechas históricas", self.retrofechar),
            ("Cierre de periodos anteriores", self.cerrar_periodos),
        ):
            print(f"- {nombre}...")
            paso()


def main():
    if ApiUser.objects.filter(username__iexact=MARCADOR).exists():
        print(f"Ya existe la cuenta `{MARCADOR}`: los datos de demostración ya fueron cargados. Nada que hacer.")
        return
    if os.environ.get("RUDI_DEMO_CONFIRMAR", "").lower() != "si":
        print("Este script escribe cientos de personas, actividades, inscripciones y puntos en la base de datos")
        print("configurada. Las tablas son protegidas: los registros NO se pueden borrar después.")
        if input("Escribe `si` para continuar: ").strip().lower() != "si":
            print("Cancelado.")
            return
    demo = Demo()
    with atomic():
        demo.correr()
    print()
    print("Listo. Resumen:")
    for clave, valor in sorted(demo.conteo.items()):
        print(f"  {clave}: {valor}")
    print(f"  movimientos de puntos (total): {MovimientoPunto.objects.count()}")
    print()
    print(f"Contraseña de todas las cuentas creadas: {PASSWORD}")
    print("Cuentas del personal (portal /admin):", ", ".join(p[0] for p in PERSONAL))
    ejemplos = list(
        RudiUser.objects.filter(pk__in=[p.pk for p in demo.estudiantes], estado__codigo="activa")
        .annotate(n=Count("participaciones"))
        .order_by("-n")
        .values_list("user__username", flat=True)[:5]
    )
    print("Cuentas de estudiantes con historial (portal /estudiante):", ", ".join(ejemplos))
    mentor = demo.mentores[-1].user.user.username if demo.mentores else ""
    print(f"Cuenta de mentor: {mentor}")


main()
