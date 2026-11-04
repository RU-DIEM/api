from string import Template
from typing import TYPE_CHECKING

from asgiref.sync import sync_to_async
from django.core.mail import send_mail
from django.db.transaction import on_commit

from api_auth.enums import VerificationPurposes
from api_auth.services.mail import MailTemplate

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Final

########################################################################################

# `api_auth` only carries the email verification message;
# rudi's own flows bring theirs, sent the same way
MAIL_TEMPLATES: Final[dict[VerificationPurposes, MailTemplate]] = {
    VerificationPurposes.INVITATION: MailTemplate(
        body=Template(
            """
Hola:

La administración de RUDI creó una cuenta a tu nombre.
Abrí este enlace para elegir tu contraseña y activarla:

${link}

Si tu cliente no admite enlaces, ingresá este código: ${token}

El enlace vence en ${hours} horas.
""".strip()
        ),
        subject=Template("Te invitaron a RUDI"),
    ),
    VerificationPurposes.PASSWORD_RESET: MailTemplate(
        body=Template(
            """
Hola:

Recibimos una solicitud para restablecer tu contraseña.
Abrí este enlace para elegir una nueva:

${link}

Si tu cliente no admite enlaces, ingresá este código: ${token}

El enlace vence en ${hours} horas.
Si no pediste este cambio, ignorá este mensaje.
""".strip()
        ),
        subject=Template("Recuperá tu contraseña de RUDI"),
    ),
}

########################################################################################


def render_template(
    purpose: VerificationPurposes,
    context: Mapping[str, object],
) -> tuple[str, str]:
    template: MailTemplate = MAIL_TEMPLATES[purpose]

    return (
        template.subject.substitute(context),
        template.body.substitute(context),
    )


########################################################################################


async def send_template(
    purpose: VerificationPurposes,
    context: Mapping[str, object],
    to: str,
) -> None:
    subject, body = render_template(purpose, context)

    # deferred like `api_auth`'s: a rolled back transaction never sends
    await sync_to_async(func=on_commit)(
        lambda: send_mail(
            from_email=None,
            message=body,
            recipient_list=[to],
            subject=subject,
        ),
    )
