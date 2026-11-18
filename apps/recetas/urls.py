"""Rutas de las recetas: la del cliente (HU05) y la revisión de la óptica (HU06)."""

from django.urls import path

from . import views

app_name = "recetas"

urlpatterns = [
    path("", views.mi_receta, name="mi_receta"),
    path("<int:pk>/archivo/", views.ver_receta, name="ver"),      # solo el titular y el personal

    # Panel del personal
    path("por-revisar/", views.por_revisar, name="por_revisar"),
    path("por-revisar/<int:pk>/", views.marcar_receta, name="marcar"),
    path("<int:pk>/graduacion/", views.guardar_graduacion, name="graduacion"),
]
