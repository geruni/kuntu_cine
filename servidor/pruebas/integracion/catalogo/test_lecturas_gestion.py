"""Lecturas que pide la web de gestion (T-045; dudas 298 y 299).

- El mapa de una funcion lo ve tambien quien bloquea asientos o emite cortesias en su sede: sin el
  mapa no tiene los ``asiento_ids``. Las sugerencias siguen siendo solo de venta.
- ``GET /admin/funciones`` lo lee tambien gerencia (``preventa.administrar``), para armar una
  preventa con funciones ``programada``; con la sede en la peticion.
"""

from sqlalchemy import text

from pruebas.integracion.cuentas.conftest import Sistema


async def _funcion(sistema: Sistema, sede: str, estado: str = "en_venta") -> str:
    r = await sistema.http.post(
        "/api/prueba/funciones",
        json={
            "pelicula": "andes",
            "sede_codigo": sede,
            "sala_numero": 2,
            "inicia_en_seg": 40 * 86400 + 3600,
            "estado": estado,
        },
    )
    assert r.status_code == 200, r.text
    funcion_id: str = r.json()["funcion_id"]
    return funcion_id


async def test_el_mapa_lo_ven_bloqueos_y_cortesias_de_su_sede(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    lol = await _funcion(sistema, "LOL")
    cus = await _funcion(sistema, "CUS")
    ruta = "/funciones/{}/mapa"
    for correo in ("operaciones.lol@prueba.kuntur", "supervisor.lol@prueba.kuntur"):
        n = await sistema.personal(correo)
        r = await n.pedir("GET", ruta.format(lol))
        assert r.status_code == 200, (correo, r.text)
        assert r.json()["asientos"], r.text
        r = await n.pedir("GET", ruta.format(cus))
        assert r.status_code == 403, (correo, r.text)
        assert r.json()["codigo"] == "SIN_PERMISO"
        # Las sugerencias son de venta: siguen cerradas para este personal.
        r = await n.pedir(
            "POST",
            f"/funciones/{lol}/sugerencias",
            json={"cantidad": 2, "preferencia": "centro"},
        )
        assert r.status_code == 403, (correo, r.text)
    gerente = await sistema.personal("gerente1@prueba.kuntur")  # cortesia.emitir en toda sede
    assert (await gerente.pedir("GET", ruta.format(cus))).status_code == 200
    finanzas = await sistema.personal("finanzas@prueba.kuntur")
    r = await finanzas.pedir("GET", ruta.format(lol))
    assert r.status_code == 403 and r.json()["codigo"] == "SIN_PERMISO"


async def test_gerencia_lee_las_funciones_de_una_sede(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    fid = await _funcion(sistema, "CUS", estado="programada")
    async with sistema.bd.transaccion() as s:
        fila = (
            await s.execute(
                text(
                    "SELECT f.sede_id, (f.inicia_en AT TIME ZONE 'America/Lima')::date AS dia "
                    "FROM funcion f WHERE f.id = :f"
                ),
                {"f": fid},
            )
        ).one()
    consulta = {"sede_id": str(fila.sede_id), "fecha": fila.dia.isoformat()}
    gerente = await sistema.personal("gerente1@prueba.kuntur")
    r = await gerente.pedir("GET", "/admin/funciones", params=consulta)
    assert r.status_code == 200, r.text
    vista = next(f for f in r.json()["items"] if f["id"] == fid)
    assert vista["estado"] == "programada"
    # Sin sede: gerencia no tiene una propia.
    r = await gerente.pedir("GET", "/admin/funciones")
    assert r.status_code == 422 and r.json()["codigo"] == "VALIDACION", r.text
    # Operaciones de otra sede sigue sin poder, y finanzas tampoco.
    for correo in ("operaciones.lol@prueba.kuntur", "finanzas@prueba.kuntur"):
        n = await sistema.personal(correo)
        r = await n.pedir("GET", "/admin/funciones", params=consulta)
        assert r.status_code == 403 and r.json()["codigo"] == "SIN_PERMISO", (correo, r.text)


async def test_un_reinicio_no_cambia_los_ids_de_las_sedes(sistema: Sistema) -> None:
    """Duda 301: el proxy guarda `GET /sedes` 300 s; tras un reinicio sus ids siguen valiendo."""

    async def ids() -> dict[str, str]:
        async with sistema.bd.transaccion() as s:
            filas = await s.execute(text("SELECT codigo, id::text FROM sede"))
            return {f.codigo: f.id for f in filas}

    await sistema.reinicio("base")
    antes = await ids()
    await sistema.reinicio("vacio")
    assert await ids() == antes
    assert len(antes) == 6
