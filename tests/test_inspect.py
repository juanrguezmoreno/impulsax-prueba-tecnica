"""Tests de la lógica de inspección (stdlib unittest, sin dependencias).

Se centran en los cuatro puntos donde un error silencioso falsearía el
resultado de la prueba:

1. Un importe ausente debe ser None, nunca 0.
2. La fecha de publicación inicial debe salir del MÍNIMO de los IssueDate de
   los bloques ValidNoticeInfo con NoticeTypeCode = DOC_CN; ni atom:updated ni
   un DOC_CN cualquiera sirven.
3. El conteo diario debe deduplicar expedientes, porque cada snapshot diario
   reedita el expediente completo.
4. Un día laborable sin snapshot de sindicación debe detectarse.

Ejecutar:  .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import fetch_sources  # noqa: E402
import inspect_sources as insp  # noqa: E402

NS = (
    'xmlns="http://www.w3.org/2005/Atom" '
    'xmlns:cbc="urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2" '
    'xmlns:cac="urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2" '
    'xmlns:cac-place-ext="urn:dgpe:names:draft:codice-place-ext:schema:xsd:'
    'CommonAggregateComponents-2" '
    'xmlns:cbc-place-ext="urn:dgpe:names:draft:codice-place-ext:schema:xsd:'
    'CommonBasicComponents-2"'
)


def entry_xml(
    *,
    expediente: str = "EXP-1",
    tipo_anuncio: str = "DOC_CN",
    fechas_publicacion: tuple[str, ...] = ("2026-11-24",),
    updated: str = "2026-11-30T20:00:00.000+01:00",
    tax_exclusive: str | None = "1000.00",
    total: str | None = None,
) -> ET.Element:
    """Construye un atom:entry mínimo con la estructura CODICE real.

    `fechas_publicacion` admite varias fechas porque un expediente acumula un
    bloque ValidNoticeInfo por cada vez que se publica ese tipo de anuncio.
    """
    importes = ""
    if tax_exclusive is not None:
        importes += (
            f'<cbc:TaxExclusiveAmount currencyID="EUR">{tax_exclusive}'
            "</cbc:TaxExclusiveAmount>"
        )
    if total is not None:
        importes += f'<cbc:TotalAmount currencyID="EUR">{total}</cbc:TotalAmount>'

    bloques = "".join(
        f"""
    <cac-place-ext:ValidNoticeInfo>
      <cbc-place-ext:NoticeTypeCode>{tipo_anuncio}</cbc-place-ext:NoticeTypeCode>
      <cac-place-ext:AdditionalPublicationStatus>
        <cbc-place-ext:PublicationMediaName>Perfil del contratante</cbc-place-ext:PublicationMediaName>
        <cac-place-ext:AdditionalPublicationDocumentReference>
          <cbc:IssueDate>{fecha}</cbc:IssueDate>
        </cac-place-ext:AdditionalPublicationDocumentReference>
      </cac-place-ext:AdditionalPublicationStatus>
    </cac-place-ext:ValidNoticeInfo>"""
        for fecha in fechas_publicacion
    )

    return ET.fromstring(
        f"""<entry {NS}>
  <id>https://contrataciondelestado.es/sindicacion/licitacionesPerfilContratante/1</id>
  <link href="https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl=XYZ"/>
  <title>Desarrollo de aplicacion web</title>
  <updated>{updated}</updated>
  <cac-place-ext:ContractFolderStatus>
    <cbc:ContractFolderID>{expediente}</cbc:ContractFolderID>
    <cbc-place-ext:ContractFolderStatusCode>PUB</cbc-place-ext:ContractFolderStatusCode>
    <cac-place-ext:LocatedContractingParty>
      <cac:Party><cac:PartyName><cbc:Name>Ayuntamiento de Prueba</cbc:Name></cac:PartyName></cac:Party>
    </cac-place-ext:LocatedContractingParty>
    <cac:ProcurementProject>
      <cbc:Name>Servicio de desarrollo web</cbc:Name>
      <cac:BudgetAmount>{importes}</cac:BudgetAmount>
      <cac:RequiredCommodityClassification>
        <cbc:ItemClassificationCode>72413000</cbc:ItemClassificationCode>
      </cac:RequiredCommodityClassification>
    </cac:ProcurementProject>{bloques}
  </cac-place-ext:ContractFolderStatus>
</entry>"""
    )


class TestImportes(unittest.TestCase):
    def test_importe_ausente_es_none_no_cero(self) -> None:
        self.assertIsNone(insp.numero(None))

    def test_importe_vacio_es_none(self) -> None:
        self.assertIsNone(insp.numero(ET.fromstring("<a>   </a>")))

    def test_importe_no_numerico_es_none(self) -> None:
        self.assertIsNone(insp.numero(ET.fromstring("<a>no consta</a>")))

    def test_importe_valido_se_convierte(self) -> None:
        self.assertEqual(insp.numero(ET.fromstring("<a>10029.15</a>")), 10029.15)

    def test_entry_sin_total_amount_deja_none(self) -> None:
        """Caso real de la fuente 1044: no publica TotalAmount en ningun entry."""
        acc = insp.Acumulador("test")
        acc.procesar_entry(entry_xml(total=None), "f.atom")
        fila = acc.datos_ventana["EXP-1"]
        self.assertEqual(fila["importe_sin_iva"], 1000.00)
        self.assertIsNone(fila["importe_con_iva"])
        self.assertEqual(acc.cobertura["con_TotalAmount"], 0)
        self.assertEqual(acc.cobertura["con_TaxExclusiveAmount"], 1)


class TestPublicacionInicial(unittest.TestCase):
    def test_doc_cn_unico_del_dia_objetivo_cuenta(self) -> None:
        acc = insp.Acumulador("test")
        acc.procesar_entry(entry_xml(fechas_publicacion=("2026-11-24",)), "f.atom")
        self.assertEqual(acc.primera_doc_cn["EXP-1"], "2026-11-24")
        grupos = acc.clasificar_ventana()
        self.assertEqual(len(grupos["publicacion_inicial_dia_objetivo"]), 1)
        self.assertEqual(grupos["republicacion_inicial_anterior"], [])

    def test_updated_no_determina_la_publicacion(self) -> None:
        """updated = 30/11 pero DOC_CN = 24/11: la publicacion es el 24/11."""
        acc = insp.Acumulador("test")
        acc.procesar_entry(
            entry_xml(
                fechas_publicacion=("2026-11-24",), updated="2026-11-30T20:00:00+01:00"
            ),
            "f.atom",
        )
        self.assertEqual(acc.primera_doc_cn["EXP-1"], "2026-11-24")

    def test_republicacion_no_cuenta_como_publicacion_del_dia(self) -> None:
        """Caso real del expediente 1223/2026: DOC_CN el 20/11 y el 24/11.

        La ficha oficial da como primera publicacion el 20/11, asi que NO es
        una licitacion publicada el 24/11.
        """
        acc = insp.Acumulador("test")
        acc.procesar_entry(
            entry_xml(expediente="1223/2026", fechas_publicacion=("2026-11-20", "2026-11-24")),
            "snapshot_26.atom",
        )
        self.assertEqual(acc.primera_doc_cn["1223/2026"], "2026-11-20")
        grupos = acc.clasificar_ventana()
        self.assertEqual(grupos["publicacion_inicial_dia_objetivo"], [])
        self.assertEqual(len(grupos["republicacion_inicial_anterior"]), 1)
        fila = grupos["republicacion_inicial_anterior"][0]
        self.assertEqual(fila["primera_publicacion_doc_cn"], "2026-11-20")
        self.assertIn("2026-11-20", str(fila["motivo"]))

    def test_el_minimo_se_mantiene_entre_snapshots(self) -> None:
        """El snapshot antiguo solo trae el 20/11; el nuevo trae 20 y 24."""
        acc = insp.Acumulador("test")
        acc.procesar_entry(
            entry_xml(expediente="E", fechas_publicacion=("2026-11-20",),
                      updated="2026-11-20T13:00:00+01:00"),
            "snapshot_21.atom",
        )
        acc.procesar_entry(
            entry_xml(expediente="E", fechas_publicacion=("2026-11-20", "2026-11-24"),
                      updated="2026-11-24T15:00:00+01:00"),
            "snapshot_26.atom",
        )
        self.assertEqual(acc.primera_doc_cn["E"], "2026-11-20")

    def test_otro_tipo_de_anuncio_el_mismo_dia_no_cuenta(self) -> None:
        """Una adjudicacion publicada el 24/11 no es una licitacion nueva."""
        acc = insp.Acumulador("test")
        acc.procesar_entry(
            entry_xml(tipo_anuncio="DOC_CAN_ADJ", fechas_publicacion=("2026-11-24",)),
            "f.atom",
        )
        self.assertEqual(acc.primera_doc_cn, {})
        self.assertEqual(acc.datos_ventana, {})
        self.assertEqual(acc.tipos_anuncio["DOC_CAN_ADJ"], 1)

    def test_doc_cn_fuera_de_la_ventana_no_entra_en_la_clasificacion(self) -> None:
        acc = insp.Acumulador("test")
        acc.procesar_entry(entry_xml(fechas_publicacion=("2026-11-18",)), "f.atom")
        self.assertEqual(acc.datos_ventana, {})
        self.assertEqual(acc.primera_doc_cn["EXP-1"], "2026-11-18")
        self.assertEqual(acc.serie_publicaciones_iniciales()["2026-11-18"], 1)


class TestDeduplicacion(unittest.TestCase):
    def test_mismo_expediente_en_dos_snapshots_cuenta_una_vez(self) -> None:
        acc = insp.Acumulador("test")
        acc.procesar_entry(entry_xml(expediente="EXP-9"), "dia1.atom")
        acc.procesar_entry(entry_xml(expediente="EXP-9"), "dia2.atom")
        self.assertEqual(acc.entries, 2)
        self.assertEqual(acc.serie_publicaciones_iniciales()["2026-11-24"], 1)
        self.assertEqual(acc.publicaciones["DOC_CN"]["2026-11-24"], 2)

    def test_la_serie_diaria_usa_expedientes_no_bloques(self) -> None:
        acc = insp.Acumulador("test")
        for i in range(3):
            acc.procesar_entry(entry_xml(expediente="MISMO"), f"dia{i}.atom")
        analisis = acc.analisis_huecos()
        self.assertEqual(analisis["conteo_dia_objetivo"], 1)
        self.assertEqual(
            analisis["serie_diaria_bloques_anuncio_DOC_CN"]["2026-11-24"], 3
        )


class TestAnalisisGeneracion(unittest.TestCase):
    def test_detecta_dias_laborables_sin_generacion(self) -> None:
        acc = insp.Acumulador("test")
        # Solo se generaron snapshots el 24 y el 26: falta el 25 (miercoles).
        acc.ficheros = [
            {"nombre": "F_20261124_030000.atom"},
            {"nombre": "F_20261126_030000.atom"},
        ]
        g = acc.analisis_generacion()
        self.assertIn("2026-11-25", g["dias_laborables_SIN_generacion"])
        self.assertTrue(g["falta_el_dia_siguiente_al_objetivo"])
        self.assertNotIn("2026-11-24", g["dias_laborables_SIN_generacion"])

    def test_los_domingos_no_cuentan_como_laborables(self) -> None:
        acc = insp.Acumulador("test")
        acc.ficheros = [{"nombre": "F_20261124_030000.atom"}]
        g = acc.analisis_generacion()
        # 2026-11-01, 08, 15, 22 y 29 son domingos.
        self.assertIn("2026-11-01", g["dias_fin_de_semana_sin_generacion"])
        self.assertNotIn("2026-11-01", g["dias_laborables_SIN_generacion"])


class TestCabecerasHttp(unittest.TestCase):
    def test_separa_bloques_y_agrupa_set_cookie(self) -> None:
        crudo = (
            "HTTP/1.1 302 Found\r\nLocation: /b\r\n\r\n"
            "HTTP/1.1 200 OK\r\nContent-Type: application/zip\r\n"
            "Set-Cookie: a=1\r\nSet-Cookie: b=2\r\n\r\n"
        )
        bloques = fetch_sources.parsear_cabeceras(crudo)
        self.assertEqual(len(bloques), 2)
        self.assertEqual(bloques[0]["headers"]["Location"], "/b")
        self.assertEqual(bloques[1]["headers"]["Content-Type"], "application/zip")
        self.assertEqual(bloques[1]["headers"]["Set-Cookie"], ["a=1", "b=2"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
