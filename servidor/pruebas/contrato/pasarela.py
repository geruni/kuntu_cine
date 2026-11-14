"""Prueba de contrato del puerto ``PasarelaPagos`` (E03 §6, CA-RNF-COM-02-1).

**La misma bateria para cualquier adaptador.** Cada adaptador aporta un ``Preparador`` que sabe
crear tokens con un comportamiento dado y firmar avisos como lo haria su pasarela; los casos solo
usan el puerto. Corre contra:

- ``PasarelaFalsa`` (unitarias): asi el falso que usan las pruebas del servicio cumple el contrato;
- ``PasarelaSimulada`` contra el ``simulador`` real (integracion);
- ``PasarelaMercadoPago`` cuando exista (T-059), con ``KC_PASARELA=mercadopago``.
"""

import json
import uuid
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol

import pytest

from kuntur.pagos.puertos import FirmaInvalida, PasarelaPagos
from kuntur.plataforma.errores import ErrorDeProveedor

Comportamiento = Literal["aprobado", "fondos_insuficientes", "sospecha_fraude", "pendiente"]


class Preparador(Protocol):
    medio: str

    async def token(self, comportamiento: Comportamiento) -> str: ...

    def aviso(
        self, datos: Mapping[str, Any], *, edad_s: int = 0, secreto_ajeno: bool = False
    ) -> tuple[dict[str, str], bytes]:
        """Cabeceras y cuerpo de un aviso ``cargo.aprobado`` firmado hace ``edad_s`` segundos."""
        ...


Caso = Callable[[PasarelaPagos, Preparador], Awaitable[None]]


def _clave() -> str:
    return str(uuid.uuid4())


async def _cobrar(
    p: PasarelaPagos, prep: Preparador, comp: Comportamiento, clave: str, monto: int = 3750
) -> Any:
    return await p.crear_cargo(
        clave_idempotencia=clave,
        monto_centimos=monto,
        medio=prep.medio,
        token=await prep.token(comp),
        referencia="KC-CONTRATO",
    )


async def caso_cargo_aprobado(p: PasarelaPagos, prep: Preparador) -> None:
    clave = _clave()
    r = await _cobrar(p, prep, "aprobado", clave)
    assert r.estado == "aprobado"
    assert r.referencia_pasarela
    assert r.clave_idempotencia == clave
    assert r.monto_centimos == 3750
    assert r.motivo is None
    assert r.reintentable is False


async def caso_misma_clave_devuelve_el_mismo_cargo(p: PasarelaPagos, prep: Preparador) -> None:
    """Un reintento con la misma clave no cobra de nuevo, aunque traiga otro token."""
    clave = _clave()
    primero = await _cobrar(p, prep, "aprobado", clave)
    segundo = await _cobrar(p, prep, "aprobado", clave)
    assert segundo.referencia_pasarela == primero.referencia_pasarela
    assert segundo.estado == "aprobado"
    consultado = await p.consultar_cargo(clave_idempotencia=clave)
    assert consultado is not None
    assert consultado.referencia_pasarela == primero.referencia_pasarela


async def caso_rechazo_reintentable(p: PasarelaPagos, prep: Preparador) -> None:
    r = await _cobrar(p, prep, "fondos_insuficientes", _clave())
    assert (r.estado, r.motivo, r.reintentable) == ("rechazado", "fondos_insuficientes", True)


async def caso_rechazo_definitivo(p: PasarelaPagos, prep: Preparador) -> None:
    r = await _cobrar(p, prep, "sospecha_fraude", _clave())
    assert (r.estado, r.motivo, r.reintentable) == ("rechazado", "sospecha_fraude", False)


async def caso_pendiente(p: PasarelaPagos, prep: Preparador) -> None:
    clave = _clave()
    r = await _cobrar(p, prep, "pendiente", clave)
    assert r.estado == "pendiente"
    consultado = await p.consultar_cargo(clave_idempotencia=clave)
    assert consultado is not None
    assert consultado.estado in ("pendiente", "aprobado")


async def caso_token_usado_es_rechazo_sin_cobro(p: PasarelaPagos, prep: Preparador) -> None:
    """Un token sirve para un solo cargo (E08 §5.1): con otra clave es un rechazo, no una falla."""
    token = await prep.token("aprobado")
    await p.crear_cargo(
        clave_idempotencia=_clave(),
        monto_centimos=1000,
        medio=prep.medio,
        token=token,
        referencia="KC-CONTRATO",
    )
    otra = _clave()
    r = await p.crear_cargo(
        clave_idempotencia=otra,
        monto_centimos=1000,
        medio=prep.medio,
        token=token,
        referencia="KC-CONTRATO",
    )
    assert r.estado == "rechazado"
    assert await p.consultar_cargo(clave_idempotencia=otra) is None


async def caso_consultar_clave_desconocida(p: PasarelaPagos, prep: Preparador) -> None:
    assert await p.consultar_cargo(clave_idempotencia=_clave()) is None
    assert await p.consultar_reembolso(clave_idempotencia=_clave()) is None


async def caso_listar_cargos_por_ventana(p: PasarelaPagos, prep: Preparador) -> None:
    antes = datetime.now(UTC) - timedelta(seconds=5)
    r = await _cobrar(p, prep, "aprobado", _clave())
    despues = datetime.now(UTC) + timedelta(seconds=5)
    referencias = {c.referencia_pasarela for c in await p.listar_cargos(desde=antes, hasta=despues)}
    assert r.referencia_pasarela in referencias
    viejos = await p.listar_cargos(desde=antes - timedelta(days=2), hasta=antes - timedelta(days=1))
    assert r.referencia_pasarela not in {c.referencia_pasarela for c in viejos}


async def caso_reembolso_idempotente(p: PasarelaPagos, prep: Preparador) -> None:
    cargo = await _cobrar(p, prep, "aprobado", _clave(), monto=3000)
    clave = f"contrato:{_clave()}"
    r = await p.crear_reembolso(
        clave_idempotencia=clave, referencia_pasarela=cargo.referencia_pasarela, monto_centimos=1000
    )
    assert (r.estado, r.monto_centimos, r.clave_idempotencia) == ("completado", 1000, clave)
    assert r.referencia_cargo == cargo.referencia_pasarela
    otra_vez = await p.crear_reembolso(
        clave_idempotencia=clave, referencia_pasarela=cargo.referencia_pasarela, monto_centimos=1000
    )
    assert otra_vez.referencia_pasarela == r.referencia_pasarela
    consultado = await p.consultar_reembolso(clave_idempotencia=clave)
    assert consultado is not None
    assert consultado.referencia_pasarela == r.referencia_pasarela
    # Quedan 2000: pedir 2500 no se arregla reintentando.
    with pytest.raises(ErrorDeProveedor) as exc:
        await p.crear_reembolso(
            clave_idempotencia=f"contrato:{_clave()}",
            referencia_pasarela=cargo.referencia_pasarela,
            monto_centimos=2500,
        )
    assert exc.value.reintentable is False


def _datos_cargo(referencia: str, clave: str) -> dict[str, Any]:
    return {
        "id": referencia,
        "estado": "aprobado",
        "motivo": None,
        "reintentable": False,
        "monto_centimos": 3750,
        "moneda": "PEN",
        "medio": "yape",
        "referencia": "KC-CONTRATO",
        "clave_idempotencia": clave,
        "reembolsado_centimos": 0,
        "creado_en": datetime.now(UTC).isoformat(),
    }


async def caso_aviso_valido(p: PasarelaPagos, prep: Preparador) -> None:
    clave = _clave()
    cabeceras, cuerpo = prep.aviso(_datos_cargo("car_contrato", clave))
    aviso = p.verificar_aviso(cabeceras=cabeceras, cuerpo=cuerpo)
    assert aviso.tipo == "cargo.aprobado"
    assert aviso.evento_id
    assert aviso.cargo is not None
    assert (aviso.cargo.estado, aviso.cargo.clave_idempotencia) == ("aprobado", clave)
    assert aviso.cargo.referencia_pasarela == "car_contrato"


async def caso_aviso_alterado_no_verifica(p: PasarelaPagos, prep: Preparador) -> None:
    cabeceras, cuerpo = prep.aviso(_datos_cargo("car_contrato", _clave()))
    alterado = cuerpo.replace(b"3750", b"3751")
    assert alterado != cuerpo
    with pytest.raises(FirmaInvalida):
        p.verificar_aviso(cabeceras=cabeceras, cuerpo=alterado)
    # Mismo contenido con otro espaciado: la firma es del cuerpo exacto, no del JSON.
    reformateado = json.dumps(json.loads(cuerpo), indent=1).encode()
    with pytest.raises(FirmaInvalida):
        p.verificar_aviso(cabeceras=cabeceras, cuerpo=reformateado)


async def caso_aviso_con_otro_secreto_no_verifica(p: PasarelaPagos, prep: Preparador) -> None:
    cabeceras, cuerpo = prep.aviso(_datos_cargo("car_contrato", _clave()), secreto_ajeno=True)
    with pytest.raises(FirmaInvalida):
        p.verificar_aviso(cabeceras=cabeceras, cuerpo=cuerpo)


async def caso_aviso_viejo_no_verifica(p: PasarelaPagos, prep: Preparador) -> None:
    """``|ahora − t| > 300 s`` → ``FIRMA_INVALIDA`` (RF-SIS-02); 290 s todavia vale."""
    datos = _datos_cargo("car_contrato", _clave())
    cabeceras, cuerpo = prep.aviso(datos, edad_s=290)
    p.verificar_aviso(cabeceras=cabeceras, cuerpo=cuerpo)
    cabeceras, cuerpo = prep.aviso(datos, edad_s=301)
    with pytest.raises(FirmaInvalida):
        p.verificar_aviso(cabeceras=cabeceras, cuerpo=cuerpo)


async def caso_aviso_sin_firma_no_verifica(p: PasarelaPagos, prep: Preparador) -> None:
    _, cuerpo = prep.aviso(_datos_cargo("car_contrato", _clave()))
    with pytest.raises(FirmaInvalida):
        p.verificar_aviso(cabeceras={"content-type": "application/json"}, cuerpo=cuerpo)


CASOS: list[Caso] = [
    caso_cargo_aprobado,
    caso_misma_clave_devuelve_el_mismo_cargo,
    caso_rechazo_reintentable,
    caso_rechazo_definitivo,
    caso_pendiente,
    caso_token_usado_es_rechazo_sin_cobro,
    caso_consultar_clave_desconocida,
    caso_listar_cargos_por_ventana,
    caso_reembolso_idempotente,
    caso_aviso_valido,
    caso_aviso_alterado_no_verifica,
    caso_aviso_con_otro_secreto_no_verifica,
    caso_aviso_viejo_no_verifica,
    caso_aviso_sin_firma_no_verifica,
]
IDS = [c.__name__.removeprefix("caso_") for c in CASOS]
