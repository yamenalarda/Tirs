"""Public, rights-filtered TEI P5 XML export for published manuscripts."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any
import xml.etree.ElementTree as ET

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.auth import _connect

TEI_NS = "http://www.tei-c.org/ns/1.0"
XML_NS = "http://www.w3.org/XML/1998/namespace"
ET.register_namespace("", TEI_NS)

router = APIRouter(prefix="/api/v1", tags=["TEI export"])


def _tag(name: str) -> str:
    return f"{{{TEI_NS}}}{name}"


def _text(parent: ET.Element, name: str, value: Any) -> ET.Element:
    node = ET.SubElement(parent, _tag(name))
    if value is not None:
        node.text = str(value)
    return node


def build_tei_document(manuscript: dict[str, Any], pages: list[dict[str, Any]]) -> bytes:
    """Build TEI P5 XML while preserving Syriac text exactly as stored."""
    root = ET.Element(_tag("TEI"), {f"{{{XML_NS}}}lang": "en"})
    header = ET.SubElement(root, _tag("teiHeader"))
    file_desc = ET.SubElement(header, _tag("fileDesc"))
    title_stmt = ET.SubElement(file_desc, _tag("titleStmt"))
    _text(title_stmt, "title", manuscript.get("title") or manuscript.get("shelfmark") or "Untitled manuscript")
    resp_stmt = ET.SubElement(title_stmt, _tag("respStmt"))
    _text(resp_stmt, "resp", "TEI export")
    _text(resp_stmt, "name", "Tirs")
    publication = ET.SubElement(file_desc, _tag("publicationStmt"))
    _text(publication, "publisher", "Tirs")
    availability = ET.SubElement(publication, _tag("availability"), {"status": "unknown"})
    _text(availability, "p", "This export includes only records currently exposed for public display.")
    _text(publication, "date", date.today().isoformat())
    source_desc = ET.SubElement(file_desc, _tag("sourceDesc"))
    ms_desc = ET.SubElement(source_desc, _tag("msDesc"), {f"{{{XML_NS}}}id": f"ms-{manuscript['id']}"})
    ms_identifier = ET.SubElement(ms_desc, _tag("msIdentifier"))
    for key, value in (
        ("institution", manuscript.get("institution_name")),
        ("repository", manuscript.get("repository_name")),
        ("collection", manuscript.get("collection_name")),
        ("idno", manuscript.get("shelfmark")),
    ):
        if value:
            _text(ms_identifier, key, value)
    ms_contents = ET.SubElement(ms_desc, _tag("msContents"))
    ms_item = ET.SubElement(ms_contents, _tag("msItem"))
    _text(ms_item, "title", manuscript.get("title"))
    if manuscript.get("date_display"):
        _text(ms_item, "docDate", manuscript["date_display"])
    if manuscript.get("description"):
        _text(ms_item, "note", manuscript["description"])

    encoding = ET.SubElement(header, _tag("encodingDesc"))
    class_decl = ET.SubElement(encoding, _tag("classDecl"))
    taxonomy = ET.SubElement(class_decl, _tag("taxonomy"), {f"{{{XML_NS}}}id": "reading-status"})
    for status, description in (
        ("clear", "Reading is marked clear."),
        ("uncertain", "Reading is marked uncertain."),
        ("restored", "Reading is editorially restored."),
    ):
        category = ET.SubElement(taxonomy, _tag("category"), {f"{{{XML_NS}}}id": f"reading-status-{status}"})
        _text(category, "catDesc", description)

    profile = ET.SubElement(header, _tag("profileDesc"))
    lang_usage = ET.SubElement(profile, _tag("langUsage"))
    for code in manuscript.get("language_codes") or []:
        language = _text(lang_usage, "language", code)
        language.set("ident", code)

    # TEI P5 places facsimile before text and standOff after text.
    facsimile = ET.SubElement(root, _tag("facsimile"))
    text_el = ET.SubElement(root, _tag("text"))
    body = ET.SubElement(text_el, _tag("body"))
    manuscript_div = ET.SubElement(body, _tag("div"), {"type": "manuscript", "n": str(manuscript["id"])})
    stand_off = ET.SubElement(root, _tag("standOff"))
    annotation_group = ET.SubElement(stand_off, _tag("spanGrp"), {"type": "reading-annotations"})
    annotation_count = 0

    for page_index, page in enumerate(pages, start=1):
        page_id = f"page-{page['id']}"
        surface = ET.SubElement(facsimile, _tag("surface"), {f"{{{XML_NS}}}id": page_id})
        _text(surface, "desc", page.get("folio_label") or page.get("page_label") or f"Page {page_index}")
        page_div = ET.SubElement(manuscript_div, _tag("div"), {
            "type": "page",
            "n": str(page.get("folio_label") or page.get("page_label") or page_index),
            f"{{{XML_NS}}}id": page_id + "-text",
        })
        for line in page.get("lines", []):
            line_id = f"line-{line['id']}"
            line_el = ET.SubElement(page_div, _tag("ab"), {
                "type": "transcription-line",
                "n": str(line["line_number"]),
                f"{{{XML_NS}}}id": line_id,
            })
            line_el.text = line["text_syriac"]
            if line.get("transliteration_latn"):
                note = ET.SubElement(line_el, _tag("note"), {"type": "transliteration", "subtype": "latin"})
                note.text = line["transliteration_latn"]
            if line.get("transliteration_ar"):
                note = ET.SubElement(line_el, _tag("note"), {"type": "transliteration", "subtype": "arabic"})
                note.text = line["transliteration_ar"]
            for annotation in line.get("annotations", []):
                span = ET.SubElement(annotation_group, _tag("span"), {
                    "target": f"#{line_id}",
                    "ana": f"#reading-status-{annotation['reading_status']}",
                    "n": f"{annotation['start_offset']}:{annotation['end_offset']}",
                })
                _text(span, "desc", annotation.get("segment_text"))
                if annotation.get("note"):
                    _text(span, "note", annotation["note"])
                annotation_count += 1

    if annotation_count == 0:
        root.remove(stand_off)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


@router.get("/manuscripts/{manuscript_id}/tei", response_class=Response)
def export_manuscript_tei(manuscript_id: int) -> Response:
    """Export only published manuscript metadata and currently displayable reviewed text."""
    with _connect() as connection:
        manuscript = connection.execute(
            """SELECT m.id, m.shelfmark, m.title, m.date_display, m.description,
                      m.language_codes, i.name AS institution_name, r.name AS repository_name,
                      c.name AS collection_name
               FROM manuscripts m
               JOIN archival_collections c ON c.id = m.collection_id
               JOIN archival_repositories r ON r.id = c.repository_id
               JOIN archival_institutions i ON i.id = r.institution_id
               WHERE m.id = %s AND m.record_status = 'published'""",
            (manuscript_id,),
        ).fetchone()
        if manuscript is None:
            raise HTTPException(status_code=404, detail="Published manuscript not found")
        page_rows = connection.execute(
            """SELECT p.id, p.page_label, p.folio_label, p.folio_side, p.sequence_number
               FROM manuscript_pages p
               JOIN licenses pl ON pl.id = p.license_id
               WHERE p.manuscript_id = %s AND p.record_status = 'published'
                 AND pl.review_status = 'verified' AND pl.allows_display = TRUE
               ORDER BY p.sequence_number NULLS LAST, p.id""",
            (manuscript_id,),
        ).fetchall()
        pages = [dict(row) for row in page_rows]
        page_ids = [page["id"] for page in pages]
        if page_ids:
            line_rows = connection.execute(
                """SELECT pl.id, pl.page_id, pl.line_number, tr.id AS revision_id,
                          tr.text_syriac, tr.transliteration_ar, tr.transliteration_latn
                   FROM page_lines pl
                   JOIN transcription_revisions tr ON tr.page_line_id = pl.id
                   JOIN licenses tl ON tl.id = tr.transcription_license_id
                   WHERE pl.page_id = ANY(%s)
                     AND pl.review_status IN ('legacy', 'reviewed')
                     AND tr.review_status = 'reviewed'
                     AND tl.review_status = 'verified' AND tl.allows_display = TRUE
                     AND tr.revision_number = (
                       SELECT MAX(tr2.revision_number)
                       FROM transcription_revisions tr2
                       JOIN licenses tl2 ON tl2.id = tr2.transcription_license_id
                       WHERE tr2.page_line_id = pl.id AND tr2.review_status = 'reviewed'
                         AND tl2.review_status = 'verified' AND tl2.allows_display = TRUE
                     )
                   ORDER BY pl.page_id, pl.line_number, tr.id""",
                (page_ids,),
            ).fetchall()
            annotations_by_revision: dict[int, list[dict[str, Any]]] = defaultdict(list)
            revision_ids = [row["revision_id"] for row in line_rows]
            if revision_ids:
                annotation_rows = connection.execute(
                    """SELECT ta.id, ta.revision_id, ta.start_offset, ta.end_offset,
                              ta.segment_text, ta.reading_status, ta.note
                       FROM transcription_annotations ta
                       WHERE ta.revision_id = ANY(%s)
                       ORDER BY ta.revision_id, ta.start_offset, ta.id""",
                    (revision_ids,),
                ).fetchall()
                for annotation in annotation_rows:
                    annotations_by_revision[annotation["revision_id"]].append(dict(annotation))
            pages_by_id = {page["id"]: page for page in pages}
            for row in line_rows:
                line = dict(row)
                line["annotations"] = annotations_by_revision[row["revision_id"]]
                pages_by_id[row["page_id"]].setdefault("lines", []).append(line)

    xml_bytes = build_tei_document(dict(manuscript), pages)
    return Response(
        content=xml_bytes,
        media_type="application/tei+xml",
        headers={"Content-Disposition": f'attachment; filename="tirs-manuscript-{manuscript_id}.tei.xml"'},
    )
