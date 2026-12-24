import xml.etree.ElementTree as ET

from app.tei_export import TEI_NS, XML_NS, build_tei_document


def test_tei_export_preserves_syrian_unicode_and_page_order():
    manuscript = {
        "id": 12, "title": "CPA witness", "shelfmark": "MS 12",
        "repository_name": "Archive", "collection_name": "CPA",
        "language_codes": ["arc"], "date_display": "18th century",
    }
    pages = [
        {"id": 2, "page_label": "2r", "folio_label": "2r", "lines": [
            {"id": 9, "line_number": 1, "text_syriac": "ܫܠܡܐ ܥܡܟ",
             "transliteration_latn": "šlāmā", "transliteration_ar": None, "annotations": []}
        ]},
        {"id": 1, "page_label": "1v", "lines": []},
    ]
    root = ET.fromstring(build_tei_document(manuscript, pages))
    ns = {"tei": TEI_NS}
    assert root.tag == f"{{{TEI_NS}}}TEI"
    assert root.find(".//tei:ab", ns).text == "ܫܠܡܐ ܥܡܟ"
    assert [node.attrib["n"] for node in root.findall(".//tei:div[@type='page']", ns)] == ["2r", "1v"]


def test_tei_export_serializes_reading_annotations_without_rewriting_source():
    manuscript = {"id": 3, "title": "Test", "shelfmark": "T-3"}
    pages = [{"id": 5, "page_label": "1r", "lines": [{
        "id": 10, "line_number": 1, "text_syriac": "ܐܒܓ",
        "annotations": [{
            "start_offset": 1, "end_offset": 2, "segment_text": "ܒ",
            "reading_status": "uncertain", "note": "Ambiguous graph",
        }],
    }]}]
    root = ET.fromstring(build_tei_document(manuscript, pages))
    ns = {"tei": TEI_NS}
    assert root.find(".//tei:ab", ns).text == "ܐܒܓ"
    span = root.find(".//tei:spanGrp/tei:span", ns)
    assert span is not None
    assert span.attrib["ana"] == "#reading-status-uncertain"
    assert root.find(".//tei:category[@xml:id='reading-status-uncertain']", {"tei": TEI_NS, "xml": XML_NS}) is not None
    assert span.attrib["n"] == "1:2"
    assert span.find("tei:desc", ns).text == "ܒ"


def test_tei_export_escapes_xml_metacharacters_and_keeps_unicode():
    manuscript = {"id": 1, "title": "A & B <C>", "shelfmark": "MS & 1"}
    xml_bytes = build_tei_document(manuscript, [])
    root = ET.fromstring(xml_bytes)
    ns = {"tei": TEI_NS}
    assert root.find(".//tei:title", ns).text == "A & B <C>"
    assert b"&amp;" in xml_bytes and b"&lt;" in xml_bytes
