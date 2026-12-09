"""Ejecutor de pruebas: los archivos que suben las pruebas no quedan en el proyecto.

Las recetas, fotos y firmas de prueba se guardan en una carpeta temporal que
se borra al terminar (antes se acumulaban en multimedia/ y privado/firmas/).
Se activa con TEST_RUNNER en settings.py.
"""

import tempfile
from pathlib import Path

from django.test import override_settings
from django.test.runner import DiscoverRunner


class EjecutorPruebas(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self.carpeta = tempfile.TemporaryDirectory()
        base = Path(self.carpeta.name)
        self.ajuste = override_settings(
            MEDIA_ROOT=base / "multimedia", CARPETA_FIRMAS=base / "firmas",
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        )
        self.ajuste.enable()

    def teardown_test_environment(self, **kwargs):
        self.ajuste.disable()
        self.carpeta.cleanup()
        super().teardown_test_environment(**kwargs)
