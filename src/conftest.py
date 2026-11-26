from fcntl import LOCK_EX, flock
from typing import TYPE_CHECKING

from django.conf import settings
from django.db import connection
from django.db.backends.base.creation import TEST_DATABASE_PREFIX
from django.test.utils import setup_databases, teardown_databases
from pytest import fixture  # ruff: ignore[pytest-incorrect-pytest-import]

# applies to every suite under `src`, so the template tests that rudi replaces
# stay deselected however the run is scoped
from rudi_tests.deselect import pytest_collection_modifyitems

if TYPE_CHECKING:
    from collections.abc import Generator

    from pytest import (  # ruff: ignore[pytest-incorrect-pytest-import]
        FixtureRequest,
        TempPathFactory,
    )
    from pytest_django import DjangoDbBlocker

########################################################################################


def crear_plantilla(nombre: str, *, keepdb: bool, verbosity: int) -> None:
    db: dict = settings.DATABASES["default"]
    original: tuple[str, str | None] = (db["NAME"], db["TEST"].get("NAME"))

    db["TEST"]["NAME"] = nombre

    connection.creation.create_test_db(
        verbosity=verbosity,
        autoclobber=True,
        keepdb=keepdb,
    )

    connection.close()
    connection.close_pool()

    db["NAME"], db["TEST"]["NAME"] = original


########################################################################################


@fixture(scope="session")
def django_db_setup(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
    request: FixtureRequest,
    django_test_environment: None,  # ruff: ignore[unused-function-argument]
    django_db_blocker: DjangoDbBlocker,
    django_db_keepdb: bool,  # ruff: ignore[boolean-type-hint-positional-argument]
    django_db_createdb: bool,  # ruff: ignore[boolean-type-hint-positional-argument]
    django_db_modify_db_settings: None,  # ruff: ignore[unused-function-argument]
    tmp_path_factory: TempPathFactory,
    worker_id: str,
) -> Generator[None]:
    verbosity: int = request.config.option.verbose
    keepdb: bool = django_db_keepdb and not django_db_createdb

    with django_db_blocker.unblock():
        if worker_id == "master":
            db_cfg: list = setup_databases(
                verbosity=verbosity,
                interactive=False,
                keepdb=keepdb,
                serialized_aliases=frozenset(),
            )
        else:
            compartido = tmp_path_factory.getbasetemp().parent
            plantilla: str = (
                TEST_DATABASE_PREFIX + settings.DATABASES["default"]["NAME"]
            )

            with (compartido / "django_db.lock").open("w") as lock:
                flock(lock, LOCK_EX)

                if not (lista := compartido / "django_db.ready").exists():
                    crear_plantilla(plantilla, keepdb=keepdb, verbosity=verbosity)
                    lista.touch()

                settings.DATABASES["default"]["TEST"]["TEMPLATE"] = plantilla

                db_cfg = setup_databases(
                    verbosity=verbosity,
                    interactive=False,
                    serialized_aliases=frozenset(),
                )

    yield

    if not django_db_keepdb:
        with django_db_blocker.unblock():
            teardown_databases(db_cfg, verbosity=verbosity)


########################################################################################


########################################################################################

__all__ = ("django_db_setup", "pytest_collection_modifyitems")
