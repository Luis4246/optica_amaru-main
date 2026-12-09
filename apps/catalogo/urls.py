"""Rutas del catálogo."""

from django.urls import path

from . import views

app_name = "catalogo"

urlpatterns = [
    path("", views.listado, name="listado"),
    path("administrar/", views.administrar, name="administrar"),
    path("administrar/nuevo/", views.formulario_armazon, name="nuevo"),
    path("administrar/<int:pk>/editar/", views.formulario_armazon, name="editar"),
    path("administrar/<int:pk>/estado/", views.cambiar_estado, name="estado"),
    # Certificaciones que se eligen al crear un armazón (solo gerencia)
    path("administrar/certificaciones/", views.certificaciones, name="certificaciones"),
    path("administrar/certificaciones/<int:pk>/editar/", views.editar_certificacion, name="certificacion_editar"),
    path("administrar/certificaciones/<int:pk>/estado/", views.estado_certificacion, name="certificacion_estado"),
    path("administrar/certificaciones/<int:pk>/eliminar/", views.eliminar_certificacion, name="certificacion_eliminar"),
    # Banners de publicidad que ven los clientes (solo gerencia)
    path("administrar/banners/", views.banners, name="banners"),
    path("administrar/banners/<int:pk>/editar/", views.editar_banner, name="banner_editar"),
    path("administrar/banners/<int:pk>/estado/", views.estado_banner, name="banner_estado"),
    path("administrar/banners/<int:pk>/eliminar/", views.eliminar_banner, name="banner_eliminar"),
]
