"""Reglas del Libro de Reclamaciones sin base de datos (RF-CLI-22, RNF-LEG-03, AV-09).

- **Dia habil:** de lunes a viernes, en la fecha de Lima. La especificacion no lo define y una lista
  de feriados seria un parametro nuevo de E02 §10: sin ella, se cuentan solo los fines de semana
  (duda 315).
- **Vencimiento:** ``registrado_en + n dias habiles`` (E06 §11): la misma hora de Lima del registro,
  en el n-esimo dia habil siguiente. Un reclamo de un sabado empieza a contar el lunes.
- **Proximo a vencer:** desde el dia habil anterior al vencimiento (duda 316).
- **Numero:** ``LR-<año>-<6 digitos>`` (E02 §14), correlativo por año de Lima.
- **Codigo de seguimiento:** aleatorio (``secrets``), se muestra una sola vez; en la base queda su
  HMAC atado al numero (E06 §11 ``codigo_seguimiento_hash``).
"""

import re
import secrets
from datetime import date, datetime, time, timedelta

from kuntur.plataforma.cripto import Firmador, iguales
from kuntur.plataforma.reloj import ZONA_LIMA

PERMISO = "reclamo.gestionar"
ESTADOS = ("registrado", "en_atencion", "respondido")
RESPUESTA_MIN = 20  # E07 §10
NUMERO = re.compile(r"^LR-(\d{4})-(\d{6})$")
NUMERO_MAX = 999_999
# Sin 0/O, 1/I/L ni U: se dicta por telefono sin confusiones. 12 simbolos de 30 son ~59 bits.
_ALFABETO = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
_GRUPOS, _LARGO_GRUPO = 3, 4


def es_habil(dia: date) -> bool:
    return dia.weekday() < 5


def sumar_dias_habiles(desde: date, n: int) -> date:
    """El n-esimo dia habil **despues** de ``desde`` (``desde`` no cuenta, sea habil o no)."""
    dia = desde
    while n > 0:
        dia += timedelta(days=1)
        if es_habil(dia):
            n -= 1
    return dia


def siguiente_dia_habil(dia: date) -> date:
    return sumar_dias_habiles(dia, 1)


def vence_en(registrado_en: datetime, dias_habiles: int) -> datetime:
    local = registrado_en.astimezone(ZONA_LIMA)
    dia = sumar_dias_habiles(local.date(), dias_habiles)
    return datetime.combine(dia, local.time(), ZONA_LIMA)


def limite_por_vencer(ahora: datetime) -> datetime:
    """Vencen "pronto" los que vencen antes del fin del siguiente dia habil (hora de Lima).

    Como el vencimiento siempre cae en dia habil, equivale a "hoy ya es el dia habil anterior al
    vencimiento, o despues": un sabado avisa de los que vencen el lunes (lo mismo que el viernes,
    y la clave del aviso evita repetirlo)."""
    hoy = ahora.astimezone(ZONA_LIMA).date()
    return datetime.combine(siguiente_dia_habil(hoy) + timedelta(days=1), time(0, 0), ZONA_LIMA)


def anio_lima(momento: datetime) -> int:
    return momento.astimezone(ZONA_LIMA).year


def formatear_numero(anio: int, correlativo: int) -> str:
    if not 1 <= correlativo <= NUMERO_MAX:
        raise ValueError("se agotaron los numeros de reclamo del año")
    return f"LR-{anio:04d}-{correlativo:06d}"


def nuevo_codigo_seguimiento() -> str:
    simbolos = "".join(secrets.choice(_ALFABETO) for _ in range(_GRUPOS * _LARGO_GRUPO))
    return "-".join(simbolos[i : i + _LARGO_GRUPO] for i in range(0, len(simbolos), _LARGO_GRUPO))


def _normalizar_codigo(codigo: str) -> str:
    # Los guiones y espacios son solo para leerlo; las mayusculas, no: el codigo se genera en
    # mayusculas y la pantalla puede convertirlas antes de enviar.
    return re.sub(r"[\s-]", "", codigo)


def hash_codigo(firmador: Firmador, numero: str, codigo: str) -> bytes:
    """HMAC con ``KC_CLAVE_SESION`` (como los codigos de acceso): con la base sola no se puede
    probar codigos. Atado al numero: el de un reclamo no sirve para otro."""
    return firmador.firmar(f"reclamo:{numero}:{_normalizar_codigo(codigo)}".encode())


def codigo_valido(firmador: Firmador, numero: str, codigo: str | None, guardado: bytes) -> bool:
    return iguales(hash_codigo(firmador, numero, codigo or ""), guardado)


# --- documentos del reclamante -----------------------------------------------------------

# E06 §11 no fija los valores de ``doc_tipo`` (duda 317): los documentos de identidad de uso comun
# en el Peru, y el RUC para una empresa que reclama.
FORMATOS_DOC = {
    "dni": re.compile(r"^\d{8}$"),
    "ce": re.compile(r"^[A-Za-z0-9]{8,12}$"),
    "pasaporte": re.compile(r"^[A-Za-z0-9]{6,12}$"),
    "ruc": re.compile(r"^\d{11}$"),
}
TELEFONO = re.compile(r"^\+?[0-9 ]{6,20}$")
