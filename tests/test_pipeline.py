"""Tests de la Fase 2: src/pipeline.py, src/criterios.py y src/clasificar.py.

Cubren los puntos que el enunciado pide verificar explícitamente:

1. Primera publicación frente a rectificaciones (agregación min(DOC_CN)).
2. Deduplicación (dentro de una fuente y entre fuentes).
3. Límite económico estricto (< 70.000 €, no <=).
4. Importes ausentes (nunca se tratan como 0).
5. Filtrado por CPV y palabras clave (incluidas variantes cooficiales).
6. Expedientes con lotes (num_lotes vs tiene_lotes, umbral de separación).

Ejecutar:  .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import criterios  # noqa: E402
import pipeline  # noqa: E402
from clasificar import decidir_bucket  # noqa: E402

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
    organo: str = "Ayuntamiento de Prueba",
    tipo_anuncio: str = "DOC_CN",
    fechas_publicacion: tuple[str, ...] = ("2026-11-24",),
    titulo: str = "Desarrollo de aplicacion web",
    objeto: str = "Servicio de desarrollo web",
    cpv: tuple[str, ...] = ("72413000",),
    tax_exclusive: str | None = "1000.00",
    total: str | None = None,
    estimado: str | None = None,
    lotes_xml: str = "",
) -> ET.Element:
    importes = ""
    if tax_exclusive is not None:
        importes += (
            f'<cbc:TaxExclusiveAmount currencyID="EUR">{tax_exclusive}'
            "</cbc:TaxExclusiveAmount>"
        )
    if total is not None:
        importes += f'<cbc:TotalAmount currencyID="EUR">{total}</cbc:TotalAmount>'
    if estimado is not None:
        importes += (
            f'<cbc:EstimatedOverallContractAmount currencyID="EUR">{estimado}'
            "</cbc:EstimatedOverallContractAmount>"
        )

    bloques_cpv = "".join(
        f"<cac:RequiredCommodityClassification>"
        f"<cbc:ItemClassificationCode>{c}</cbc:ItemClassificationCode>"
        f"</cac:RequiredCommodityClassification>"
        for c in cpv
    )

    bloques_avisos = "".join(
        f"""
    <cac-place-ext:ValidNoticeInfo>
      <cbc-place-ext:NoticeTypeCode>{tipo_anuncio}</cbc-place-ext:NoticeTypeCode>
      <cac-place-ext:AdditionalPublicationStatus>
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
  <title>{titulo}</title>
  <updated>2026-11-30T20:00:00+01:00</updated>
  <cac-place-ext:ContractFolderStatus>
    <cbc:ContractFolderID>{expediente}</cbc:ContractFolderID>
    <cbc-place-ext:ContractFolderStatusCode>PUB</cbc-place-ext:ContractFolderStatusCode>
    <cac-place-ext:LocatedContractingParty>
      <cac:Party><cac:PartyName><cbc:Name>{organo}</cbc:Name></cac:PartyName></cac:Party>
    </cac-place-ext:LocatedContractingParty>
    <cac:ProcurementProject>
      <cbc:Name>{objeto}</cbc:Name>
      <cac:BudgetAmount>{importes}</cac:BudgetAmount>
      {bloques_cpv}
    </cac:ProcurementProject>
    {lotes_xml}{bloques_avisos}
  </cac-place-ext:ContractFolderStatus>
</entry>"""
    )


def lote_xml(id_lote: str, nombre: str, sin_iva: float, cpv: str | None = None) -> str:
    cpv_block = (
        f"<cac:RequiredCommodityClassification>"
        f"<cbc:ItemClassificationCode>{cpv}</cbc:ItemClassificationCode>"
        f"</cac:RequiredCommodityClassification>"
        if cpv
        else ""
    )
    return f"""
    <cac:ProcurementProjectLot>
      <cbc:ID schemeName="ID_LOTE">{id_lote}</cbc:ID>
      <cac:ProcurementProject>
        <cbc:Name>{nombre}</cbc:Name>
        <cac:BudgetAmount><cbc:TaxExclusiveAmount currencyID="EUR">{sin_iva}</cbc:TaxExclusiveAmount></cac:BudgetAmount>
        {cpv_block}
      </cac:ProcurementProject>
    </cac:ProcurementProjectLot>"""


def dossier_de(entry: ET.Element, fichero: str = "snap.atom") -> dict:
    return pipeline.extraer_entry(entry, fichero)


def buscar(registros: dict[str, dict], expediente: str) -> dict:
    """Busca por número de expediente, sea cual sea la clave interna del dict
    (la clave real es (expediente, órgano) — ver `_clave_agregacion` — así
    que los tests no deben depender de su formato exacto)."""
    for d in registros.values():
        if d.get("expediente") == expediente:
            return d
    raise KeyError(expediente)


class TestPrimeraPublicacionFrenteARectificaciones(unittest.TestCase):
    def test_un_solo_snapshot_un_doc_cn(self) -> None:
        d = dossier_de(entry_xml(fechas_publicacion=("2026-11-24",)))
        registros = pipeline.agregar_desde_dossiers("643", [d])
        self.assertEqual(buscar(registros, "EXP-1")["fecha_publicacion_inicial"], "2026-11-24")

    def test_rectificacion_mantiene_la_fecha_mas_antigua(self) -> None:
        """Caso real: expediente 1223/2026 (Galdakao). DOC_CN 20/11 y 24/11
        en snapshots sucesivos; la primera publicación oficial fue el 20/11."""
        snap1 = dossier_de(
            entry_xml(expediente="1223/2026", fechas_publicacion=("2026-11-20",)),
            fichero="snapshot_21.atom",
        )
        snap2 = dossier_de(
            entry_xml(
                expediente="1223/2026", fechas_publicacion=("2026-11-20", "2026-11-24")
            ),
            fichero="snapshot_26.atom",
        )
        registros = pipeline.agregar_desde_dossiers("1044", [snap1, snap2])
        d = buscar(registros, "1223/2026")
        self.assertEqual(d["fecha_publicacion_inicial"], "2026-11-20")
        self.assertEqual(d["fechas_doc_cn_historico"], ["2026-11-20", "2026-11-24"])

    def test_orden_de_llegada_no_importa_para_el_minimo(self) -> None:
        """El snapshot con la fecha mas antigua puede llegar en cualquier orden;
        el minimo se calcula sobre el historico completo, no solo el ultimo."""
        snap_nueva = dossier_de(
            entry_xml(expediente="E", fechas_publicacion=("2026-11-24",)),
            fichero="snap1.atom",
        )
        snap_antigua = dossier_de(
            entry_xml(expediente="E", fechas_publicacion=("2026-11-10",)),
            fichero="snap2.atom",
        )
        registros = pipeline.agregar_desde_dossiers("643", [snap_nueva, snap_antigua])
        self.assertEqual(buscar(registros, "E")["fecha_publicacion_inicial"], "2026-11-10")

    def test_updated_no_se_usa_para_la_fecha_de_publicacion(self) -> None:
        d = dossier_de(entry_xml(fechas_publicacion=("2026-11-24",)))
        self.assertEqual(d["atom_updated"], "2026-11-30T20:00:00+01:00")
        registros = pipeline.agregar_desde_dossiers("643", [d])
        self.assertEqual(buscar(registros, "EXP-1")["fecha_publicacion_inicial"], "2026-11-24")

    def test_otro_tipo_de_anuncio_no_cuenta_como_doc_cn(self) -> None:
        d = dossier_de(
            entry_xml(tipo_anuncio="DOC_CAN_ADJ", fechas_publicacion=("2026-11-24",))
        )
        registros = pipeline.agregar_desde_dossiers("643", [d])
        self.assertIsNone(buscar(registros, "EXP-1")["fecha_publicacion_inicial"])

    def test_mismo_expediente_organo_distinto_no_fusiona_historiales(self) -> None:
        """Bug real descubierto en la busqueda complementaria (paso 10):
        el codigo '2026-065' lo usan a la vez 'Gerencia Calvia 2000'
        (DOC_CN 24/11) y la 'Autoridad Portuaria de Algeciras' (DOC_CN 25/08)
        en la fuente 643. Antes de la correccion, el minimo se calculaba
        fusionando ambos historiales y el expediente de Calvia desaparecia
        de la ventana de interes por completo."""
        calvia = dossier_de(
            entry_xml(
                expediente="2026-065",
                organo="Gerencia Calviá 2000",
                fechas_publicacion=("2026-11-24",),
            ),
            fichero="snapshot_1.atom",
        )
        algeciras = dossier_de(
            entry_xml(
                expediente="2026-065",
                organo="Presidencia de la Autoridad Portuaria de Algeciras",
                fechas_publicacion=("2026-08-25",),
            ),
            fichero="snapshot_2.atom",
        )
        registros = pipeline.agregar_desde_dossiers("643", [calvia, algeciras])
        self.assertEqual(len(registros), 2, "deben quedar dos registros separados")
        fechas = {d["organo"]: d["fecha_publicacion_inicial"] for d in registros.values()}
        self.assertEqual(fechas["Gerencia Calviá 2000"], "2026-11-24")
        self.assertEqual(
            fechas["Presidencia de la Autoridad Portuaria de Algeciras"], "2026-08-25"
        )

    def test_sin_ningun_doc_cn_la_fecha_es_none(self) -> None:
        """Un expediente sin anuncio de licitacion (p.ej. solo adjudicacion)
        no tiene fecha de publicacion inicial determinable; nunca se inventa."""
        d = dossier_de(entry_xml(tipo_anuncio="DOC_FORM", fechas_publicacion=("2026-11-24",)))
        registros = pipeline.agregar_desde_dossiers("643", [d])
        self.assertIsNone(buscar(registros, "EXP-1")["fecha_publicacion_inicial"])
        self.assertEqual(buscar(registros, "EXP-1")["fechas_doc_cn_historico"], [])


class TestDeduplicacion(unittest.TestCase):
    def test_mismo_expediente_mismo_organo_en_dos_fuentes_es_duplicado(self) -> None:
        d643 = dossier_de(entry_xml(expediente="X1", organo="Ayto Prueba"))
        d1044 = dossier_de(entry_xml(expediente="X1", organo="Ayto Prueba"))
        reg643 = pipeline.agregar_desde_dossiers("643", [d643])
        reg1044 = pipeline.agregar_desde_dossiers("1044", [d1044])
        combinados = pipeline.deduplicar(reg643, reg1044)
        self.assertEqual(len(combinados), 2)
        de_643 = next(c for c in combinados if c["fuente"] == "643")
        de_1044 = next(c for c in combinados if c["fuente"] == "1044")
        self.assertIsNone(de_643["duplicado_de"])
        self.assertEqual(de_1044["duplicado_de"], "643:X1")

    def test_mismo_expediente_organo_distinto_no_es_duplicado(self) -> None:
        """Dos organos distintos podrian compartir un numero de expediente
        simple (coincidencia); no se fusionan sin mas."""
        d643 = dossier_de(entry_xml(expediente="1", organo="Ayuntamiento A"))
        d1044 = dossier_de(entry_xml(expediente="1", organo="Ayuntamiento B"))
        reg643 = pipeline.agregar_desde_dossiers("643", [d643])
        reg1044 = pipeline.agregar_desde_dossiers("1044", [d1044])
        combinados = pipeline.deduplicar(reg643, reg1044)
        self.assertTrue(all(c["duplicado_de"] is None for c in combinados))

    def test_mayusculas_y_espacios_no_crean_duplicados_falsos_negativos(self) -> None:
        d643 = dossier_de(entry_xml(expediente="ab-2026", organo="Ayuntamiento X"))
        d1044 = dossier_de(entry_xml(expediente=" AB-2026 ", organo="  ayuntamiento x  "))
        reg643 = pipeline.agregar_desde_dossiers("643", [d643])
        reg1044 = pipeline.agregar_desde_dossiers("1044", [d1044])
        combinados = pipeline.deduplicar(reg643, reg1044)
        de_1044 = next(c for c in combinados if c["fuente"] == "1044")
        self.assertIsNotNone(de_1044["duplicado_de"])


class TestLimiteEconomicoEstricto(unittest.TestCase):
    def test_justo_en_el_umbral_no_se_incluye(self) -> None:
        """'estrictamente inferior a 70000': 70000.00 exacto NO es incluido."""
        clase, _ = criterios.clasificar_importe(70000.00, None, None)
        self.assertEqual(clase, "excluido")

    def test_un_centimo_por_debajo_de_la_franja_fronteriza_se_incluye(self) -> None:
        clase, _ = criterios.clasificar_importe(64999.99, None, None)
        self.assertEqual(clase, "incluido")

    def test_un_centimo_por_debajo_del_umbral_pero_en_franja_es_frontera(self) -> None:
        """69.999,99 < 70.000 (cumpliria el criterio estricto), pero cae en la
        franja fronteriza 65.000-70.000 que se separa para revision manual
        por diseño (decisión acordada en la Fase 1), no se auto-incluye."""
        clase, _ = criterios.clasificar_importe(69999.99, None, None)
        self.assertEqual(clase, "frontera")

    def test_muy_por_debajo_del_umbral_se_incluye(self) -> None:
        clase, _ = criterios.clasificar_importe(100.0, None, None)
        self.assertEqual(clase, "incluido")

    def test_muy_por_encima_se_excluye(self) -> None:
        clase, _ = criterios.clasificar_importe(5_000_000.0, None, None)
        self.assertEqual(clase, "excluido")

    def test_franja_fronteriza_65000_70000(self) -> None:
        clase, motivo = criterios.clasificar_importe(67000.0, None, None)
        self.assertEqual(clase, "frontera")
        self.assertIn("franja", motivo)


class TestImportesAusentes(unittest.TestCase):
    def test_sin_iva_ausente_pero_otro_importe_bajo_es_frontera_no_incluido(self) -> None:
        clase, motivo = criterios.clasificar_importe(None, None, 50000.0)
        self.assertEqual(clase, "frontera")
        self.assertNotIn("0", motivo.split(";")[0])  # no se compara contra 0

    def test_todos_los_importes_ausentes_es_frontera(self) -> None:
        clase, _ = criterios.clasificar_importe(None, None, None)
        self.assertEqual(clase, "frontera")

    def test_importe_ausente_en_el_dossier_extraido_es_none(self) -> None:
        d = dossier_de(entry_xml(tax_exclusive=None, total=None, estimado=None))
        self.assertIsNone(d["importe_sin_iva"])
        self.assertIsNone(d["importe_con_iva"])
        self.assertIsNone(d["valor_estimado"])

    def test_un_importe_ausente_nunca_se_convierte_en_0(self) -> None:
        d = dossier_de(entry_xml(tax_exclusive=None))
        self.assertIsNone(d["importe_sin_iva"])
        self.assertNotEqual(d["importe_sin_iva"], 0)
        self.assertNotEqual(d["importe_sin_iva"], 0.0)


class TestFiltradoCpvYKeywords(unittest.TestCase):
    def test_cpv_destacado(self) -> None:
        m = criterios.motivos_ambito(["72413000"], "Obra civil")
        self.assertTrue(any("72413000" in x for x in m))

    def test_cpv_division_generica(self) -> None:
        m = criterios.motivos_ambito(["72999999"], "")
        self.assertTrue(any("division 72" in x for x in m))

    def test_cpv_fuera_de_ambito_sin_keyword_no_matchea(self) -> None:
        m = criterios.motivos_ambito(["45000000"], "Obras de construccion de un puente")
        self.assertEqual(m, [])

    def test_keyword_castellano(self) -> None:
        self.assertTrue(criterios.motivos_ambito([], "Desarrollo de software de gestion"))

    def test_keyword_catalan(self) -> None:
        self.assertTrue(
            criterios.motivos_ambito([], "Desenvolupament d'una aplicacio web municipal")
        )

    def test_keyword_gallego(self) -> None:
        self.assertTrue(
            criterios.motivos_ambito([], "Servizo de intelixencia artificial para diagnostico")
        )

    def test_keyword_euskera(self) -> None:
        self.assertTrue(criterios.motivos_ambito([], "Software garapen zerbitzua"))

    def test_sin_cpv_ni_keyword_no_matchea(self) -> None:
        self.assertEqual(
            criterios.motivos_ambito([], "Suministro de mobiliario de oficina"), []
        )

    def test_falso_positivo_documentado_no_matchea_mal(self) -> None:
        """'aplicacion de criterios' no debe confundirse con 'aplicacion informatica'.

        Caso real (expediente C51260826003): el texto SI matchea por contener
        la palabra 'aplicacion', lo cual es exactamente por lo que el
        enunciado exige revision individual, no inclusion automatica -- este
        test documenta que el detector es deliberadamente amplio (cribado),
        no una decision final."""
        m = criterios.motivos_ambito(
            [], "Sustitucion de sistemas de contencion: criterios de aplicacion de la OC 35/2014"
        )
        self.assertTrue(m)  # el cribado SI lo marca como candidato a revisar


class TestExpedientesConLotes(unittest.TestCase):
    def _dossier_ambito_incluido(self, lotes_xml: str = "", tax_exclusive: str = "1000") -> dict:
        return dossier_de(entry_xml(tax_exclusive=tax_exclusive, lotes_xml=lotes_xml))

    def test_sin_lotes_no_se_separa(self) -> None:
        d = self._dossier_ambito_incluido()
        pipeline.anotar_senales(d)
        d["en_dia_objetivo"] = True
        d["ambito_confirmado"] = True
        d["revisado_individualmente"] = True
        bucket, _ = decidir_bucket(d)
        self.assertEqual(bucket, "licitaciones")

    def test_un_solo_lote_pseudo_lote_no_se_separa(self) -> None:
        """num_lotes == 1 (un 'lote 0' que envuelve el contrato entero, caso
        real: PcPG/2026/829652) no es una separacion real en lotes."""
        xml_lote = lote_xml("0", "lote unico", 1000.0)
        d = self._dossier_ambito_incluido(lotes_xml=xml_lote)
        pipeline.anotar_senales(d)
        self.assertEqual(d["num_lotes"], 1)
        d["en_dia_objetivo"] = True
        d["ambito_confirmado"] = True
        d["revisado_individualmente"] = True
        bucket, _ = decidir_bucket(d)
        self.assertEqual(bucket, "licitaciones")

    def test_dos_o_mas_lotes_se_separa_a_frontera(self) -> None:
        """Caso real: 2026000129/SERV/HAC, 2 lotes (VIDsigner + Evalos8)."""
        xml_lotes = lote_xml("1", "lote A", 500.0) + lote_xml("2", "lote B", 500.0)
        d = self._dossier_ambito_incluido(lotes_xml=xml_lotes)
        pipeline.anotar_senales(d)
        self.assertEqual(d["num_lotes"], 2)
        d["en_dia_objetivo"] = True
        d["ambito_confirmado"] = True
        d["revisado_individualmente"] = True
        bucket, motivo = decidir_bucket(d)
        self.assertEqual(bucket, "frontera")
        self.assertIn("lotes", motivo)

    def test_lotes_con_cpv_propio_se_suman_al_ambito(self) -> None:
        """Un lote puede tener un CPV tecnologico aunque el top-level no."""
        xml_lotes = lote_xml("1", "lote de hardware", 500.0, cpv="30200000") + lote_xml(
            "2", "lote de software", 500.0, cpv="48000000"
        )
        d = dossier_de(entry_xml(cpv=(), lotes_xml=xml_lotes))
        pipeline.anotar_senales(d)
        self.assertIn("48000000", d["cpv_todos_incl_lotes"])
        self.assertTrue(d["tiene_senal_ambito"])

    def test_importe_excluido_con_lotes_va_a_excluidos_no_a_frontera(self) -> None:
        """El importe manda primero: si ya excede 70.000, no hace falta
        separar por lotes (la decision ya esta tomada)."""
        xml_lotes = lote_xml("1", "lote A", 50000.0) + lote_xml("2", "lote B", 50000.0)
        d = self._dossier_ambito_incluido(lotes_xml=xml_lotes, tax_exclusive="100000")
        pipeline.anotar_senales(d)
        self.assertEqual(d["importe_clase"], "excluido")
        d["en_dia_objetivo"] = True
        d["ambito_confirmado"] = True
        d["revisado_individualmente"] = True
        bucket, _ = decidir_bucket(d)
        self.assertEqual(bucket, "excluidos")


class TestDecisionDeBucket(unittest.TestCase):
    """Reglas de decidir_bucket que no dependen de lotes."""

    def _base(self, **overrides) -> dict:
        d = {
            "tiene_senal_ambito": True,
            "revisado_individualmente": True,
            "ambito_confirmado": True,
            "importe_clase": "incluido",
            "importe_motivo": "x",
            "tiene_lotes": False,
            "num_lotes": 0,
            "motivo_revision_manual": "motivo de prueba",
        }
        d.update(overrides)
        return d

    def test_sin_senal_de_ambito_va_a_excluidos(self) -> None:
        bucket, _ = decidir_bucket(self._base(tiene_senal_ambito=False))
        self.assertEqual(bucket, "excluidos")

    def test_no_revisado_individualmente_va_a_pendientes_por_seguridad(self) -> None:
        bucket, _ = decidir_bucket(self._base(revisado_individualmente=False))
        self.assertEqual(bucket, "pendientes")

    def test_ambito_false_va_a_excluidos(self) -> None:
        bucket, _ = decidir_bucket(self._base(ambito_confirmado=False))
        self.assertEqual(bucket, "excluidos")

    def test_ambito_none_con_importe_incluido_va_a_pendientes(self) -> None:
        bucket, _ = decidir_bucket(self._base(ambito_confirmado=None))
        self.assertEqual(bucket, "pendientes")

    def test_ambito_none_con_importe_excluido_va_a_excluidos(self) -> None:
        """El importe manda: si ya excluye, la duda de ambito es irrelevante."""
        bucket, _ = decidir_bucket(
            self._base(ambito_confirmado=None, importe_clase="excluido")
        )
        self.assertEqual(bucket, "excluidos")

    def test_ambito_true_importe_frontera_va_a_frontera(self) -> None:
        bucket, _ = decidir_bucket(self._base(importe_clase="frontera"))
        self.assertEqual(bucket, "frontera")

    def test_caso_feliz_va_a_licitaciones(self) -> None:
        bucket, _ = decidir_bucket(self._base())
        self.assertEqual(bucket, "licitaciones")


if __name__ == "__main__":
    unittest.main(verbosity=2)
