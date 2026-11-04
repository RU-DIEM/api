from datetime import timedelta

import pytest

# conftest fixtures only reach the tests below them, so rudi's suite pulls in
# the template's (database settings, autouse setup, accounts) explicitly
from api_tests.conftest import *  # ruff: ignore[undefined-local-with-import-star]
from rudi_estados.models import EstadoRudiUser
from rudi_tests.test_db.conftest import mundo  # ruff: ignore[unused-import]

########################################################################################


@pytest.fixture
def sent_mails(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    # capture both senders: `api_auth`'s (email verification) and rudi's own
    captured: list[dict] = []

    async def fake_send_template(*, purpose: str, context: dict, to: str) -> None:  # ruff: ignore[unused-async]
        captured.append({"context": context, "purpose": purpose, "to": to})

    async def fake_read_duracion(codigo: str) -> timedelta:  # ruff: ignore[unused-async]
        return timedelta(hours=2)

    monkeypatch.setattr(
        "api_auth.services.verification.send_template",
        fake_send_template,
    )

    monkeypatch.setattr(
        "rudi_auth.services.verificacion.send_template",
        fake_send_template,
    )

    monkeypatch.setattr(
        "rudi_auth.services.verificacion.read_duracion",
        fake_read_duracion,
    )

    return captured


# the estados are structural seeds (`rudi_estados/seeders.py`), present after `migrate`


@pytest.fixture
def estado_inicial(db: None) -> EstadoRudiUser:
    return EstadoRudiUser.objects.get(codigo="pendiente_verificacion")


@pytest.fixture
def estado_activo(db: None) -> EstadoRudiUser:
    return EstadoRudiUser.objects.get(codigo="verificada")


@pytest.fixture
def estado_suspendido(db: None) -> EstadoRudiUser:
    return EstadoRudiUser.objects.get(codigo="suspendida")
