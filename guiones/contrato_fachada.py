"""Contrato de import-linter: entre modulos de kuntur solo se importa ``fachada.py``.

E03 §5 exige que un modulo no importe nada de otro salvo su fachada. import-linter no trae
ese contrato, asi que se declara aqui y se registra en ``[tool.importlinter]``.
"""

from __future__ import annotations

import grimp
from importlinter import Contract, ContractCheck, fields, output


class ContratoSoloFachada(Contract):
    """Prohibe ``kuntur.a.* -> kuntur.b.<algo que no sea fachada>`` cuando ``a != b``.

    - ``compartidos``: paquetes que cualquiera puede importar entero (``kuntur.plataforma``).
    - ``integradores``: modulos que arman la aplicacion y conectan routers y suscriptores.
    """

    type_name = "solo_fachada"

    contenedor = fields.StringField()
    compartidos = fields.ListField(subfield=fields.StringField(), required=False, default=[])
    integradores = fields.ListField(subfield=fields.StringField(), required=False, default=[])

    def _modulo_de(self, nombre: str) -> str | None:
        prefijo = f"{self.contenedor}."
        if not nombre.startswith(prefijo):
            return None
        return nombre[len(prefijo) :].split(".", 1)[0]

    def check(self, graph: grimp.ImportGraph, verbose: bool) -> ContractCheck:
        contenedor = str(self.contenedor)
        compartidos = [str(c) for c in self.compartidos]  # type: ignore[attr-defined]
        integradores = {str(i) for i in self.integradores}  # type: ignore[attr-defined]
        violaciones: list[dict[str, object]] = []
        for importador in sorted(graph.find_descendants(contenedor)):
            if importador in integradores:
                continue
            origen = self._modulo_de(importador)
            for importado in sorted(graph.find_modules_directly_imported_by(importador)):
                destino = self._modulo_de(importado)
                if destino is None or destino == origen:
                    continue
                if any(importado == c or importado.startswith(f"{c}.") for c in compartidos):
                    continue
                paquete = f"{contenedor}.{destino}"
                if importado in (paquete, f"{paquete}.fachada"):
                    continue
                detalles = graph.get_import_details(importer=importador, imported=importado)
                lineas = [d["line_number"] for d in detalles]
                violaciones.append(
                    {"importador": importador, "importado": importado, "lineas": lineas}
                )
        return ContractCheck(kept=not violaciones, metadata={"violaciones": violaciones})

    def render_broken_contract(self, check: ContractCheck) -> None:
        for v in check.metadata["violaciones"]:
            output.print_error(
                f"{v['importador']} importa {v['importado']} (lineas {v['lineas']}); "
                "use la fachada del modulo.",
                bold=False,
            )
            output.new_line()
