"""Borrar una cuenta (o un cliente invitado) borra primero sus recetas.

Evaluación 4, prueba de integración: al borrar la cuenta de un cliente con
recetas, Django deja primero Receta.titular en NULL (MariaDB no puede postergar
la revisión de las restricciones) y la restricción receta_de_titular_o_invitado
lo rechaza: la cuenta no se podía borrar. Borrando antes las recetas, en la
misma transacción, se cumple el derecho de supresión (Ley N° 21.719) sin quitar
la restricción. Si el cliente tiene pedidos, el borrado se sigue impidiendo
(PROTECT): las boletas deben conservarse.
"""

from django.conf import settings
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from .models import ClienteInvitado, Receta


@receiver(pre_delete, sender=settings.AUTH_USER_MODEL)
def borrar_recetas_de_la_cuenta(sender, instance, **kwargs):
    Receta.objects.filter(titular=instance).delete()


@receiver(pre_delete, sender=ClienteInvitado)
def borrar_recetas_del_invitado(sender, instance, **kwargs):
    Receta.objects.filter(invitado=instance).delete()
