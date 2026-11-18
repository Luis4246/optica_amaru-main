"""Rutas principales del proyecto Óptica Amaru."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Panel de administración de Django (solo para el equipo)
    path("administracion/", admin.site.urls),

    # Módulos del sistema
    path("", include("apps.usuarios.urls")),
    path("", include("apps.nucleo.urls")),
    path("personal/cuentas/", include("apps.personal.urls")),
    path("catalogo/", include("apps.catalogo.urls")),
    path("convenios/", include("apps.convenios.urls")),
    path("contacto/", include("apps.contacto.urls")),
    path("pedidos/", include("apps.pedidos.urls")),
    path("receta/", include("apps.recetas.urls")),
    path("lotes/", include("apps.lotes.urls")),
    path("pagos/", include("apps.pagos.urls")),
]

# En desarrollo, Django sirve los archivos subidos (recetas, fotos, etc.)
if settings.DEBUG and not settings.USAR_S3:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
