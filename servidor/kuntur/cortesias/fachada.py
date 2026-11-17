"""Cortesias: lo que ``principal`` y el ``worker`` usan de aqui (E03 §5: "solo HTTP").

El resolutor de ``cortesia_masiva`` (E03 §7.3) y el contexto del correo ``cortesia_emitida`` se
registran en los dos procesos: una aprobacion corre en la API, y el correo lo arma el ``worker``.
"""

from kuntur.cortesias.dominio import TIPO_SOLICITUD
from kuntur.cortesias.servicio import configurar, contexto_correo, resolver_masiva

__all__ = ["TIPO_SOLICITUD", "configurar", "contexto_correo", "resolver_masiva"]
