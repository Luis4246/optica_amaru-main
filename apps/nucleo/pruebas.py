"""Ejecutor de pruebas: los archivos que suben las pruebas no quedan en el proyecto.

Las recetas, fotos y firmas de prueba se guardan en una carpeta temporal que
se borra al terminar (antes se acumulaban en multimedia/ y privado/firmas/).
Se activa con TEST_RUNNER en settings.py.
"""

import tempfile
from pathlib import Path

from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.test.runner import DiscoverRunner


class EjecutorPruebas(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self.carpeta = tempfile.TemporaryDirectory()
        base = Path(self.carpeta.name)
        self.ajuste = override_settings(
            USAR_S3=False, CARPETA_PRIVADA=base / "privado",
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


class ConcurrenciaTestCase(TransactionTestCase):
    """
    Para las pruebas de "muchos a la vez" (hilos con su propia conexión a la
    base, que necesitan cambios confirmados de verdad).

    TransactionTestCase vacía la base al terminar, y con --keepdb se perdían
    los datos que dejan las migraciones (cristales, banners): las pruebas
    siguientes fallaban. Esta clase los vuelve a cargar al terminar.
    """

    serialized_rollback = True

    def _fixture_teardown(self):
        super()._fixture_teardown()
        contenido = getattr(connection, "_test_serialized_contents", None)
        if contenido:
            connection.creation.deserialize_db_from_string(contenido)
