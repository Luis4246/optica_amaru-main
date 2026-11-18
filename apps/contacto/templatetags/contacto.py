"""Etiquetas de plantilla de los datos de contacto de la óptica.

Uso:  {% load contacto %}
      {% whatsapp_consulta "Hola, quiero saber..." as enlace %}
      <a href="{{ enlace }}">Consultar</a>
"""

from urllib.parse import quote

from django import template

from apps.contacto.models import DatosContacto

register = template.Library()


@register.simple_tag
def whatsapp_consulta(mensaje):
    """Enlace a WhatsApp de la óptica con el mensaje ya escrito (el número lo edita la gerente)."""
    return f"{DatosContacto.obtener().whatsapp_enlace}?text={quote(mensaje)}"
