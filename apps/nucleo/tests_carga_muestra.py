"""La carga de ejemplo conserva datos existentes y revierte conflictos."""

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.recetas.models import Receta


class CargaMuestraPruebas(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_superuser(
            username="25.986.942-0", email="admin@example.com", password="prueba-local"
        )

    def test_simulacion_no_guarda(self):
        call_command("cargar_muestra", stdout=StringIO())
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertEqual(Receta.objects.count(), 0)

    def test_conserva_admin_remapea_relaciones_y_revierte_duplicados(self):
        call_command("cargar_muestra", aplicar=True, stdout=StringIO())
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("prueba-local"))
        self.assertEqual(self.usuario.email, "admin@example.com")
        receta = Receta.objects.get(archivo="recetas/13b0dbd280904d558e10388feb543c0e.pdf")
        self.assertEqual(receta.titular.username, "33.333.333-3")
        self.assertFalse(receta.titular.has_usable_password())
        with self.assertRaises(CommandError):
            call_command("cargar_muestra", aplicar=True, stdout=StringIO())
        self.assertEqual(get_user_model().objects.count(), 8)
        self.assertEqual(Receta.objects.count(), 8)
