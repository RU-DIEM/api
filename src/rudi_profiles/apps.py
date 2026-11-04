from typing import override

from django.apps import AppConfig

########################################################################################


class RudiProfiles(AppConfig):
    name = "rudi_profiles"
    label = "rudiprofiles"

    @override
    def ready(self) -> None:
        import rudi_profiles.seeders  # ruff: ignore[import-outside-top-level, unused-import]
