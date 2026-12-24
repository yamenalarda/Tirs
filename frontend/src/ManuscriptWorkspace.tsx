import { useCallback, useEffect, useState } from "react";
import type { FormEvent, PointerEvent as ReactPointerEvent } from "react";

type Language = "en" | "ar";
type Institution = { id: number; name: string; country_code?: string | null };
type Repository = { id: number; institution_id: number; name: string; institution_name: string };
type Collection = { id: number; repository_id: number; name: string; repository_name: string; institution_name: string };
type ResearchNote = { id: number; note_type: string; body: string; created_at: string };
type LineRow = { id: number; line_number: number; baseline: number[][]; polygon: number[][]; review_status: string };
type TranscriptionRevision = { id: number; page_line_id: number; revision_number: number; text_syriac: string; transliteration_ar?: string | null; transliteration_latn?: string | null; origin: string; review_status: string; htr_model_id?: number | null; htr_confidence?: number | null; htr_raw_confidences?: number[]; htr_confidence_method?: string | null };
type ReadingAnnotation = { id: number; revision_id: number; start_offset: number; end_offset: number; segment_text: string; reading_status: "clear" | "uncertain" | "restored"; note?: string | null };
type Manuscript = {
  id: number; collection_id: number; shelfmark: string; title: string;
  date_display?: string | null; record_status: string; page_count?: number;
  collection_name?: string; repository_name?: string; institution_name?: string;
  pages?: Page[];
};
type Page = {
  id: number; page_label: string; folio_label?: string | null; folio_side: string;
  sequence_number?: number | null; media_type: string; image_bytes?: number; storage_backend?: string;
  license_id: number; record_status: string; allows_download?: boolean; license_review_status?: string;
};
type Props = { token: string | null; language: Language };

const labels = {
  en: {
    title: "M4 · Manuscript research workspace",
    intro: "Create a structured archival record, then attach manuscript page images with an explicit rights record.",
    institution: "Institution", institutionName: "Institution name", country: "Country code (ISO-2)",
    repository: "Repository", repositoryName: "Repository name", collection: "Collection",
    collectionName: "Collection name", manuscript: "Manuscript record", shelfmark: "Shelfmark",
    manuscriptTitle: "Manuscript title", date: "Date / dating note", create: "Create",
    refresh: "Refresh records", records: "Research manuscripts", pages: "Pages",
    upload: "Upload page image", pageLabel: "Page label", folio: "Folio label",
    side: "Side", sequence: "Sequence number", license: "Required license record ID",
    file: "Image file (JPEG, PNG, TIFF, WebP; max 25 MiB)", submit: "Upload page",
    recto: "Recto", verso: "Verso", single: "Single", unknown: "Unknown",
    draft: "Draft", published: "Published", empty: "No manuscript records yet.",
    select: "Select", created: "Record created.", uploaded: "Page uploaded. It remains private until rights are verified and an expert publishes the manuscript.",
    error: "The request could not be completed.", rights: "Rights gate",
    rightsNote: "Each page requires its own license record. New uploads are private by default; upload does not grant display, download, redistribution, or training permission.",
    chooseCollection: "Choose collection", chooseManuscript: "Choose manuscript",
    notes: "Private research notes", noteType: "Note type", noteBody: "Research note", saveNote: "Save private note",
    lineEditor: "Page line segmentation", choosePage: "Choose published page", lineNumber: "Line number",
    baseline: "Baseline JSON coordinates", polygon: "Polygon JSON coordinates", saveLine: "Submit geometry for review",
    noNotes: "No private notes for this manuscript.", noLines: "No line geometry on this page yet.", drawHelp: "Drag across the page image to draw a line region.", editGeometry: "Edit geometry", download: "Download image", zoom: "Zoom image", saveTranscription: "Save transcription draft", transcriptionText: "Syriac transcription", translitAr: "Arabic transliteration", translitLatn: "Latin transliteration", noTranscriptions: "No transcription revisions for this line.", review: "Approve", reject: "Reject", revision: "Revision", clear: "Clear", uncertain: "Uncertain", restored: "Restored", startOffset: "Start offset", endOffset: "End offset", annotationNote: "Annotation note", saveAnnotation: "Save reading annotation", htrModel: "HTR model", rawConfidence: "Raw decoder confidence (uncalibrated)", confidenceUnavailable: "Raw confidence unavailable", confidenceUnitsNote: "Values are decoder output-unit scores, not calibrated probabilities or guaranteed Unicode code-point alignment.",
  },
  ar: {
    title: "M4 · مساحة أبحاث المخطوطات",
    intro: "أنشئ سجلاً أرشيفياً منظماً، ثم أرفق صور صفحات المخطوط مع سجل حقوق صريح.",
    institution: "المؤسسة", institutionName: "اسم المؤسسة", country: "رمز الدولة (ISO-2)",
    repository: "المستودع", repositoryName: "اسم المستودع", collection: "المجموعة",
    collectionName: "اسم المجموعة", manuscript: "سجل المخطوط", shelfmark: "رقم الحفظ",
    manuscriptTitle: "عنوان المخطوط", date: "التاريخ / ملاحظة التأريخ", create: "إنشاء",
    refresh: "تحديث السجلات", records: "المخطوطات البحثية", pages: "الصفحات",
    upload: "رفع صورة صفحة", pageLabel: "معرّف الصفحة", folio: "رقم الورقة",
    side: "الوجه", sequence: "الترتيب", license: "معرّف سجل الترخيص الإلزامي",
    file: "ملف الصورة (JPEG أو PNG أو TIFF أو WebP؛ حد أقصى 25 MiB)", submit: "رفع الصفحة",
    recto: "الوجه الأمامي", verso: "الوجه الخلفي", single: "مفردة", unknown: "غير محدد",
    draft: "مسودة", published: "منشور", empty: "لا توجد سجلات مخطوطات بعد.",
    select: "اختر", created: "تم إنشاء السجل.", uploaded: "تم رفع الصفحة. ستبقى خاصة حتى التحقق من الحقوق ونشر المخطوط بواسطة خبير.",
    error: "تعذر إتمام الطلب.", rights: "بوابة الحقوق",
    rightsNote: "كل صفحة تتطلب سجل ترخيص خاصاً بها. الصور المرفوعة خاصة افتراضياً؛ والرفع لا يمنح إذن العرض أو التنزيل أو إعادة التوزيع أو التدريب.",
    chooseCollection: "اختر المجموعة", chooseManuscript: "اختر المخطوط",
    notes: "ملاحظات بحثية خاصة", noteType: "نوع الملاحظة", noteBody: "الملاحظة البحثية", saveNote: "حفظ الملاحظة الخاصة",
    lineEditor: "تقسيم أسطر الصفحة", choosePage: "اختر صفحة منشورة", lineNumber: "رقم السطر",
    baseline: "إحداثيات خط الأساس بصيغة JSON", polygon: "إحداثيات المضلع بصيغة JSON", saveLine: "إرسال الهندسة للمراجعة",
    noNotes: "لا توجد ملاحظات خاصة لهذا المخطوط.", noLines: "لا توجد هندسة أسطر لهذه الصفحة بعد.", drawHelp: "اسحب فوق صورة الصفحة لتحديد منطقة السطر.", editGeometry: "تعديل الهندسة", download: "تنزيل الصورة", zoom: "تكبير الصورة", saveTranscription: "حفظ مسودة التفريغ", transcriptionText: "التفريغ بالسريانية", translitAr: "النقل الصوتي بالعربية", translitLatn: "النقل الصوتي باللاتينية", noTranscriptions: "لا توجد نسخ تفريغ لهذا السطر.", review: "اعتماد", reject: "رفض", revision: "نسخة", clear: "واضح", uncertain: "غير مؤكد", restored: "مستعاد", startOffset: "بداية المقطع", endOffset: "نهاية المقطع", annotationNote: "ملاحظة توضيحية", saveAnnotation: "حفظ وسم القراءة", htrModel: "نموذج HTR", rawConfidence: "ثقة المرمّز الخام (غير معايرة)", confidenceUnavailable: "قيم الثقة الخام غير متاحة", confidenceUnitsNote: "القيم درجات لوحدات خرج المرمّز، وليست احتمالات معايرة أو محاذاة مضمونة مع محارف Unicode.",
  },
};

export default function ManuscriptWorkspace({ token, language }: Props) {
  const t = labels[language];
  const [institutions, setInstitutions] = useState<Institution[]>([]);
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [collections, setCollections] = useState<Collection[]>([]);
  const [manuscripts, setManuscripts] = useState<Manuscript[]>([]);
  const [selectedManuscript, setSelectedManuscript] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [institutionName, setInstitutionName] = useState("");
  const [countryCode, setCountryCode] = useState("");
  const [repositoryName, setRepositoryName] = useState("");
  const [institutionId, setInstitutionId] = useState("");
  const [collectionName, setCollectionName] = useState("");
  const [repositoryId, setRepositoryId] = useState("");
  const [collectionId, setCollectionId] = useState("");
  const [shelfmark, setShelfmark] = useState("");
  const [manuscriptTitle, setManuscriptTitle] = useState("");
  const [dateDisplay, setDateDisplay] = useState("");
  const [pageLabel, setPageLabel] = useState("");
  const [folioLabel, setFolioLabel] = useState("");
  const [folioSide, setFolioSide] = useState("unknown");
  const [sequence, setSequence] = useState("");
  const [licenseId, setLicenseId] = useState("");
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [editorManuscriptId, setEditorManuscriptId] = useState("");
  const [editorDetails, setEditorDetails] = useState<Manuscript | null>(null);
  const [notes, setNotes] = useState<ResearchNote[]>([]);
  const [noteBody, setNoteBody] = useState("");
  const [noteType, setNoteType] = useState("research");
  const [selectedPageId, setSelectedPageId] = useState("");
  const [lineRows, setLineRows] = useState<LineRow[]>([]);
  const [userRole, setUserRole] = useState("");
  const [selectedLineId, setSelectedLineId] = useState("");
  const [editingLineId, setEditingLineId] = useState("");
  const [revisionRows, setRevisionRows] = useState<TranscriptionRevision[]>([]);
  const [selectedRevisionId, setSelectedRevisionId] = useState("");
  const [transcriptionText, setTranscriptionText] = useState("");
  const [translitAr, setTranslitAr] = useState("");
  const [translitLatn, setTranslitLatn] = useState("");
  const [annotations, setAnnotations] = useState<ReadingAnnotation[]>([]);
  const [annotationStart, setAnnotationStart] = useState("0");
  const [annotationEnd, setAnnotationEnd] = useState("1");
  const [annotationStatus, setAnnotationStatus] = useState<"clear" | "uncertain" | "restored">("uncertain");
  const [annotationNote, setAnnotationNote] = useState("");
  const [imageDimensions, setImageDimensions] = useState({ width: 1000, height: 1000 });
  const [zoomLevel, setZoomLevel] = useState(1);
  const [drawingStart, setDrawingStart] = useState<[number, number] | null>(null);
  const [drawingPreview, setDrawingPreview] = useState<[number, number] | null>(null);
  const [lineNumber, setLineNumber] = useState("1");
  const [baselineJson, setBaselineJson] = useState("[[0, 10], [100, 10]]");
  const [polygonJson, setPolygonJson] = useState("[[0, 0], [100, 0], [100, 20], [0, 20]]");

  const request = useCallback(async <T,>(path: string, init: RequestInit = {}): Promise<T> => {
    if (!token) throw new Error("Authentication required");
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    headers.set("Authorization", `Bearer ${token}`);
    const response = await fetch(path, { ...init, headers });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || `Request failed (${response.status})`);
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }, [token]);

  const refresh = useCallback(async () => {
    const [institutionRows, repositoryRows, collectionRows, manuscriptRows] = await Promise.all([
      request<Institution[]>("/api/v1/research/institutions"),
      request<Repository[]>("/api/v1/research/repositories"),
      request<Collection[]>("/api/v1/research/collections"),
      request<Manuscript[]>("/api/v1/research/manuscripts"),
    ]);
    setInstitutions(institutionRows);
    setRepositories(repositoryRows);
    setCollections(collectionRows);
    setManuscripts(manuscriptRows);
  }, [request]);

  useEffect(() => {
    refresh().catch((error: unknown) => setMessage(error instanceof Error ? error.message : t.error));
  }, [refresh, t.error]);

  useEffect(() => {
    if (!token) { setUserRole(""); return; }
    request<{ role: string }>("/api/v1/auth/me").then((user) => setUserRole(user.role)).catch(() => setUserRole(""));
  }, [request, token]);

  async function submitJson(path: string, body: unknown, onSuccess: () => void) {
    setBusy(true); setMessage("");
    try {
      await request(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      onSuccess(); await refresh(); setMessage(t.created);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t.error);
    } finally { setBusy(false); }
  }

  async function uploadPage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!imageFile || !selectedManuscript) return;
    setBusy(true); setMessage("");
    try {
      const data = new FormData();
      data.set("page_label", pageLabel);
      data.set("license_id", licenseId);
      data.set("folio_label", folioLabel);
      data.set("folio_side", folioSide);
      if (sequence) data.set("sequence_number", sequence);
      data.set("file", imageFile);
      await request(`/api/v1/research/manuscripts/${selectedManuscript}/pages`, { method: "POST", body: data });
      setPageLabel(""); setFolioLabel(""); setSequence(""); setImageFile(null);
      const input = document.getElementById("tirs-page-image") as HTMLInputElement | null;
      if (input) input.value = "";
      await refresh(); setMessage(t.uploaded);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t.error);
    } finally { setBusy(false); }
  }

  useEffect(() => {
    let cancelled = false;
    setEditorDetails(null);
    setNotes([]);
    setLineRows([]);
    setSelectedLineId("");
    setRevisionRows([]);
    setSelectedRevisionId("");
    setAnnotations([]);
    setDrawingStart(null);
    setDrawingPreview(null);
    if (!editorManuscriptId) {
      setSelectedPageId("");
      return () => { cancelled = true; };
    }
    Promise.all([
      request<Manuscript>("/api/v1/research/manuscripts/" + editorManuscriptId),
      request<ResearchNote[]>("/api/v1/research/manuscripts/" + editorManuscriptId + "/notes"),
    ]).then(([details, noteRows]) => {
      if (cancelled) return;
      setEditorDetails(details);
      setNotes(noteRows);
      setSelectedPageId(details.pages?.[0]?.id ? String(details.pages[0].id) : "");
    }).catch((error: unknown) => {
      if (!cancelled) setMessage(error instanceof Error ? error.message : t.error);
    });
    return () => { cancelled = true; };
  }, [editorManuscriptId, request, t.error]);

  useEffect(() => {
    let cancelled = false;
    setLineRows([]);
    setSelectedLineId("");
    setRevisionRows([]);
    setSelectedRevisionId("");
    setAnnotations([]);
    setDrawingStart(null);
    setDrawingPreview(null);
    if (!selectedPageId) return () => { cancelled = true; };
    request<LineRow[]>("/api/v1/research/pages/" + selectedPageId + "/lines")
      .then((rows) => { if (!cancelled) setLineRows(rows); })
      .catch((error: unknown) => {
        if (!cancelled) setMessage(error instanceof Error ? error.message : t.error);
      });
    return () => { cancelled = true; };
  }, [selectedPageId, request, t.error]);

  useEffect(() => {
    if (!selectedLineId) { setRevisionRows([]); setSelectedRevisionId(""); return; }
    request<TranscriptionRevision[]>("/api/v1/research/lines/" + selectedLineId + "/transcriptions")
      .then((rows) => { setRevisionRows(rows); setSelectedRevisionId(""); })
      .catch((error: unknown) => setMessage(error instanceof Error ? error.message : t.error));
  }, [selectedLineId, request, t.error]);

  useEffect(() => {
    if (!selectedRevisionId) { setAnnotations([]); return; }
    request<ReadingAnnotation[]>("/api/v1/research/transcriptions/" + selectedRevisionId + "/annotations")
      .then(setAnnotations).catch((error: unknown) => setMessage(error instanceof Error ? error.message : t.error));
  }, [selectedRevisionId, request, t.error]);

  function imagePoint(event: ReactPointerEvent<SVGSVGElement>): [number, number] {
    const rect = event.currentTarget.getBoundingClientRect();
    return [Math.max(0, Math.min(imageDimensions.width, Math.round((event.clientX-rect.left)/rect.width*imageDimensions.width))),
      Math.max(0, Math.min(imageDimensions.height, Math.round((event.clientY-rect.top)/rect.height*imageDimensions.height)))];
  }
  function beginLineDraw(event: ReactPointerEvent<SVGSVGElement>) {
    event.currentTarget.setPointerCapture(event.pointerId);
    const point=imagePoint(event); setDrawingStart(point); setDrawingPreview(point);
  }
  function moveLineDraw(event: ReactPointerEvent<SVGSVGElement>) { if(drawingStart) setDrawingPreview(imagePoint(event)); }
  function finishLineDraw(event: ReactPointerEvent<SVGSVGElement>) {
    if(!drawingStart) return;
    const end=imagePoint(event), x1=Math.min(drawingStart[0],end[0]), x2=Math.max(drawingStart[0],end[0]);
    const y1=Math.min(drawingStart[1],end[1]), y2=Math.max(drawingStart[1],end[1]);
    if(x2-x1>=3 && y2-y1>=3) {
      setBaselineJson(JSON.stringify([[x1,Math.round((y1+y2)/2)],[x2,Math.round((y1+y2)/2)]]));
      setPolygonJson(JSON.stringify([[x1,y1],[x2,y1],[x2,y2],[x1,y2]]));
    }
    setDrawingStart(null); setDrawingPreview(null);
  }
  async function saveTranscription(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if(!selectedLineId || !transcriptionText.trim()) return;
    setBusy(true);
    try {
      await request("/api/v1/research/lines/"+selectedLineId+"/transcriptions",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text_syriac:transcriptionText,transliteration_ar:translitAr||null,transliteration_latn:translitLatn||null})});
      setTranscriptionText(""); setTranslitAr(""); setTranslitLatn("");
      setRevisionRows(await request<TranscriptionRevision[]>("/api/v1/research/lines/"+selectedLineId+"/transcriptions")); setMessage(t.created);
    } catch(error) { setMessage(error instanceof Error?error.message:t.error); } finally { setBusy(false); }
  }
  async function saveAnnotation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if(!selectedRevisionId) return;
    const revision=revisionRows.find(row=>row.id===Number(selectedRevisionId)); if(!revision) return;
    const start=Number(annotationStart), end=Number(annotationEnd), segment=revision.text_syriac.slice(start,end);
    if(!segment || end<=start) { setMessage(t.error); return; }
    setBusy(true);
    try {
      await request("/api/v1/research/transcriptions/"+selectedRevisionId+"/annotations",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({start_offset:start,end_offset:end,segment_text:segment,reading_status:annotationStatus,note:annotationNote||null})});
      setAnnotations(await request<ReadingAnnotation[]>("/api/v1/research/transcriptions/"+selectedRevisionId+"/annotations")); setAnnotationNote(""); setMessage(t.created);
    } catch(error) { setMessage(error instanceof Error?error.message:t.error); } finally { setBusy(false); }
  }
  async function decideTranscription(revisionId:number,decision:"approve"|"reject") {
    setBusy(true);
    try {
      await request("/api/v1/expert/transcriptions/"+revisionId+"/review",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({decision})});
      if(selectedLineId) setRevisionRows(await request<TranscriptionRevision[]>("/api/v1/research/lines/"+selectedLineId+"/transcriptions"));
      setMessage(t.created);
    } catch(error) { setMessage(error instanceof Error?error.message:t.error); } finally { setBusy(false); }
  }

  async function saveResearchNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!editorManuscriptId || !noteBody.trim()) return;
    setBusy(true);
    try {
      await request("/api/v1/research/manuscripts/" + editorManuscriptId + "/notes", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ note_type: noteType, body: noteBody }),
      });
      setNoteBody("");
      const rows = await request<ResearchNote[]>("/api/v1/research/manuscripts/" + editorManuscriptId + "/notes");
      setNotes(rows); setMessage(t.created);
    } catch (error) { setMessage(error instanceof Error ? error.message : t.error); }
    finally { setBusy(false); }
  }

  async function saveLineGeometry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!selectedPageId) return;
    setBusy(true);
    try {
      const baseline = JSON.parse(baselineJson) as number[][];
      const polygon = JSON.parse(polygonJson) as number[][];
      await request("/api/v1/research/pages/" + selectedPageId + "/lines" + (editingLineId ? "/" + editingLineId : ""), {
        method: editingLineId ? "PUT" : "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ line_number: Number(lineNumber), baseline, polygon }),
      });
      setLineRows(await request<LineRow[]>("/api/v1/research/pages/" + selectedPageId + "/lines"));
      setEditingLineId(""); setLineNumber(String(Number(lineNumber) + 1)); setMessage(t.created);
    } catch (error) { setMessage(error instanceof Error ? error.message : t.error); }
    finally { setBusy(false); }
  }

  return (
    <section className="admin-panel manuscript-workspace" dir={language === "ar" ? "rtl" : "ltr"}>
      <div className="section-heading">
        <div><p className="section-kicker">TIRS · ARCHIVAL CATALOGUE</p><h2>{t.title}</h2></div>
        <button type="button" className="secondary-action" onClick={() => refresh().catch((e) => setMessage(String(e)))}>{t.refresh}</button>
      </div>
      <p className="section-description">{t.intro}</p>
      {message && <p className="account-message" role="status">{message}</p>}
      <div className="manuscript-steps">
        <section className="source-registration">
          <h3>01 · {t.institution}</h3>
          <form className="workflow-form" onSubmit={(e) => { e.preventDefault(); void submitJson("/api/v1/research/institutions", { name: institutionName, country_code: countryCode || null }, () => { setInstitutionName(""); setCountryCode(""); }); }}>
            <input required value={institutionName} onChange={(e) => setInstitutionName(e.target.value)} placeholder={t.institutionName}/>
            <input value={countryCode} maxLength={2} onChange={(e) => setCountryCode(e.target.value.toUpperCase())} placeholder={t.country}/>
            <button disabled={busy}>{t.create}</button>
          </form>
        </section>
        <section className="source-registration">
          <h3>02 · {t.repository}</h3>
          <form className="workflow-form" onSubmit={(e) => { e.preventDefault(); void submitJson("/api/v1/research/repositories", { institution_id: Number(institutionId), name: repositoryName }, () => setRepositoryName("")); }}>
            <select required value={institutionId} onChange={(e) => setInstitutionId(e.target.value)}><option value="">{t.select} {t.institution}</option>{institutions.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
            <input required value={repositoryName} onChange={(e) => setRepositoryName(e.target.value)} placeholder={t.repositoryName}/>
            <button disabled={busy || !institutionId}>{t.create}</button>
          </form>
        </section>
        <section className="source-registration">
          <h3>03 · {t.collection}</h3>
          <form className="workflow-form" onSubmit={(e) => { e.preventDefault(); void submitJson("/api/v1/research/collections", { repository_id: Number(repositoryId), name: collectionName }, () => setCollectionName("")); }}>
            <select required value={repositoryId} onChange={(e) => setRepositoryId(e.target.value)}><option value="">{t.select} {t.repository}</option>{repositories.map((x) => <option key={x.id} value={x.id}>{x.institution_name} · {x.name}</option>)}</select>
            <input required value={collectionName} onChange={(e) => setCollectionName(e.target.value)} placeholder={t.collectionName}/>
            <button disabled={busy || !repositoryId}>{t.create}</button>
          </form>
        </section>
        <section className="source-registration">
          <h3>04 · {t.manuscript}</h3>
          <form className="workflow-form workflow-grid" onSubmit={(e) => { e.preventDefault(); void submitJson("/api/v1/research/manuscripts", { collection_id: Number(collectionId), shelfmark, title: manuscriptTitle, date_display: dateDisplay || null }, () => { setShelfmark(""); setManuscriptTitle(""); setDateDisplay(""); }); }}>
            <select required value={collectionId} onChange={(e) => setCollectionId(e.target.value)}><option value="">{t.chooseCollection}</option>{collections.map((x) => <option key={x.id} value={x.id}>{x.institution_name} · {x.repository_name} · {x.name}</option>)}</select>
            <input required value={shelfmark} onChange={(e) => setShelfmark(e.target.value)} placeholder={t.shelfmark}/>
            <input required value={manuscriptTitle} onChange={(e) => setManuscriptTitle(e.target.value)} placeholder={t.manuscriptTitle}/>
            <input value={dateDisplay} onChange={(e) => setDateDisplay(e.target.value)} placeholder={t.date}/>
            <button disabled={busy || !collectionId}>{t.create}</button>
          </form>
        </section>
      </div>
      <section className="source-registration">
        <h3>05 · {t.upload}</h3>
        <form className="workflow-form workflow-grid" onSubmit={uploadPage}>
          <select required value={selectedManuscript} onChange={(e) => setSelectedManuscript(e.target.value)}><option value="">{t.chooseManuscript}</option>{manuscripts.filter((m) => m.record_status === "draft").map((m) => <option key={m.id} value={m.id}>{m.shelfmark} · {m.title}</option>)}</select>
          <input required value={pageLabel} onChange={(e) => setPageLabel(e.target.value)} placeholder={t.pageLabel}/>
          <input value={folioLabel} onChange={(e) => setFolioLabel(e.target.value)} placeholder={t.folio}/>
          <select value={folioSide} onChange={(e) => setFolioSide(e.target.value)}><option value="unknown">{t.unknown}</option><option value="recto">{t.recto}</option><option value="verso">{t.verso}</option><option value="single">{t.single}</option></select>
          <input type="number" min="1" value={sequence} onChange={(e) => setSequence(e.target.value)} placeholder={t.sequence}/>
          <input required type="number" min="1" value={licenseId} onChange={(e) => setLicenseId(e.target.value)} placeholder={t.license}/>
          <label className="upload-field">{t.file}<input id="tirs-page-image" required type="file" accept="image/jpeg,image/png,image/tiff,image/webp" onChange={(e) => setImageFile(e.target.files?.[0] ?? null)}/></label>
          <button disabled={busy || !selectedManuscript || !imageFile}>{t.submit}</button>
        </form>
        <div className="integrity-note"><strong>{t.rights}</strong><p>{t.rightsNote}</p></div>
      </section>
      <section className="source-registration manuscript-editor">
        <h3>{t.notes} · {t.lineEditor}</h3>
        <select value={editorManuscriptId} onChange={(e) => setEditorManuscriptId(e.target.value)}>
          <option value="">{t.chooseManuscript}</option>
          {manuscripts.map((m) => <option key={m.id} value={m.id}>{m.shelfmark} · {m.title}</option>)}
        </select>
        {editorDetails && <>
          <form className="workflow-form" onSubmit={saveResearchNote}>
            <select value={noteType} onChange={(e) => setNoteType(e.target.value)}>
              <option value="research">Research</option><option value="codicology">Codicology</option>
              <option value="palaeography">Palaeography</option><option value="rights">Rights</option><option value="question">Question</option>
            </select>
            <textarea required value={noteBody} onChange={(e) => setNoteBody(e.target.value)} placeholder={t.noteBody}/>
            <button disabled={busy || !noteBody.trim()}>{t.saveNote}</button>
          </form>
          <div className="admin-list">{notes.length ? notes.map((note) => <article className="audit-row" key={note.id}>
            <strong>{note.note_type}</strong><p>{note.body}</p><span>{new Date(note.created_at).toLocaleString()}</span>
          </article>) : <p className="muted">{t.noNotes}</p>}</div>
          {editorDetails.record_status === "published" && editorDetails.pages?.length ? <>
            <h3>{t.lineEditor}</h3>
            <select value={selectedPageId} onChange={(e) => setSelectedPageId(e.target.value)}>
              <option value="">{t.choosePage}</option>
              {editorDetails.pages.map((page) => <option key={page.id} value={page.id}>{page.page_label}</option>)}
            </select>
            <p className="muted">{t.drawHelp}</p>
            <button type="button" className="secondary-action" onClick={() => setZoomLevel((level) => level === 1 ? 2 : level === 2 ? 4 : 1)}>{t.zoom} · {zoomLevel}×</button>
            <div className="line-image-stage">
              <div className="line-image-canvas" style={{ width: (zoomLevel * 100) + "%" }}>
                <img src={"/api/v1/manuscript-pages/" + selectedPageId + "/image"} alt="Manuscript page" onLoad={(event) => setImageDimensions({ width: event.currentTarget.naturalWidth || 1000, height: event.currentTarget.naturalHeight || 1000 })} />
                <svg viewBox={"0 0 " + imageDimensions.width + " " + imageDimensions.height} preserveAspectRatio="none" aria-label={t.lineEditor} onPointerDown={beginLineDraw} onPointerMove={moveLineDraw} onPointerUp={finishLineDraw}>
                  {lineRows.map(line=><polygon key={line.id} points={line.polygon.map(p=>p.join(",")).join(" ")} className={"line-region "+line.review_status}/>)}
                  {drawingStart && drawingPreview && <rect className="line-region-preview" x={Math.min(drawingStart[0],drawingPreview[0])} y={Math.min(drawingStart[1],drawingPreview[1])} width={Math.abs(drawingPreview[0]-drawingStart[0])} height={Math.abs(drawingPreview[1]-drawingStart[1])}/>}
                </svg>
              </div>
            </div>
            {editorDetails.pages?.find((page) => page.id === Number(selectedPageId))?.license_review_status === "verified" && editorDetails.pages?.find((page) => page.id === Number(selectedPageId))?.allows_download && <a className="text-link" href={"/api/v1/manuscript-pages/" + selectedPageId + "/download"}>{t.download}</a>}

            <form className="workflow-form workflow-grid" onSubmit={saveLineGeometry}>
              <input type="number" min="1" required value={lineNumber} onChange={(e) => setLineNumber(e.target.value)} placeholder={t.lineNumber}/>
              <textarea required value={baselineJson} onChange={(e) => setBaselineJson(e.target.value)} placeholder={t.baseline}/>
              <textarea required value={polygonJson} onChange={(e) => setPolygonJson(e.target.value)} placeholder={t.polygon}/>
              <button disabled={busy || !selectedPageId}>{t.saveLine}</button>
            </form>
            <div className="admin-list">{lineRows.length ? lineRows.map(line=><article className="audit-row" key={line.id}>
              <div className="workflow-actions"><button type="button" className="secondary-action" onClick={()=>setSelectedLineId(String(line.id))}>Line {line.line_number} · {line.review_status} · Select</button>{["draft","rejected"].includes(line.review_status) && <button type="button" className="secondary-action" onClick={()=>{setEditingLineId(String(line.id));setLineNumber(String(line.line_number));setBaselineJson(JSON.stringify(line.baseline));setPolygonJson(JSON.stringify(line.polygon));}}>{t.editGeometry}</button>}</div>
              <span>Baseline: {JSON.stringify(line.baseline)} · Polygon: {JSON.stringify(line.polygon)}</span>
              {(userRole==="expert" || userRole==="admin") && line.review_status==="draft" && <div className="workflow-actions"><button type="button" onClick={()=>request("/api/v1/expert/pages/"+selectedPageId+"/lines/"+line.id+"/review",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({decision:"approve"})}).then(()=>request<LineRow[]>("/api/v1/research/pages/"+selectedPageId+"/lines").then(setLineRows)).catch(e=>setMessage(String(e)))}>{t.review}</button><button type="button" className="secondary-action" onClick={()=>request("/api/v1/expert/pages/"+selectedPageId+"/lines/"+line.id+"/review",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({decision:"reject"})}).then(()=>request<LineRow[]>("/api/v1/research/pages/"+selectedPageId+"/lines").then(setLineRows)).catch(e=>setMessage(String(e)))}>{t.reject}</button></div>}
            </article>) : <p className="muted">{t.noLines}</p>}</div>
            {selectedLineId && <section className="transcription-editor">
              <h4>{t.transcriptionText}</h4>
              <form className="workflow-form" onSubmit={saveTranscription}>
                <textarea required lang="arc" dir="rtl" value={transcriptionText} onChange={e=>setTranscriptionText(e.target.value)} placeholder={t.transcriptionText}/>
                <input dir="rtl" value={translitAr} onChange={e=>setTranslitAr(e.target.value)} placeholder={t.translitAr}/>
                <input value={translitLatn} onChange={e=>setTranslitLatn(e.target.value)} placeholder={t.translitLatn}/>
                <button disabled={busy || !transcriptionText.trim()}>{t.saveTranscription}</button>
              </form>
              <div className="admin-list">{revisionRows.length ? revisionRows.map(revision=><article className="audit-row" key={revision.id}>
                <button type="button" className="secondary-action" onClick={()=>setSelectedRevisionId(String(revision.id))}>{t.revision} {revision.revision_number} · {revision.review_status}</button>
                <p className="syriac-text" lang="arc" dir="rtl">{revision.text_syriac}</p>
                {revision.origin === "htr" && <>
                <p className="htr-confidence-meta">
                  {t.htrModel} #{revision.htr_model_id ?? "—"} · {revision.htr_confidence == null ? t.confidenceUnavailable : `${t.rawConfidence}: ${Number(revision.htr_confidence).toFixed(3)}`}
                  {revision.htr_raw_confidences?.length ? ` · [${revision.htr_raw_confidences.map(value => Number(value).toFixed(2)).join(", ")}]` : ""}
                </p><small className="htr-confidence-meta">{t.confidenceUnitsNote}</small>
                </>}
                {revision.transliteration_ar && <p dir="rtl">{revision.transliteration_ar}</p>}
                {revision.transliteration_latn && <p>{revision.transliteration_latn}</p>}
                {(userRole==="expert" || userRole==="admin") && ["draft","unreviewed"].includes(revision.review_status) && <div className="workflow-actions"><button type="button" onClick={()=>decideTranscription(revision.id,"approve")}>{t.review}</button><button type="button" className="secondary-action" onClick={()=>decideTranscription(revision.id,"reject")}>{t.reject}</button></div>}
              </article>) : <p className="muted">{t.noTranscriptions}</p>}</div>
              {selectedRevisionId && <>
                <form className="workflow-form workflow-grid" onSubmit={saveAnnotation}>
                  <input type="number" min="0" value={annotationStart} onChange={e=>setAnnotationStart(e.target.value)} placeholder={t.startOffset}/>
                  <input type="number" min="1" value={annotationEnd} onChange={e=>setAnnotationEnd(e.target.value)} placeholder={t.endOffset}/>
                  <select value={annotationStatus} onChange={e=>setAnnotationStatus(e.target.value as "clear"|"uncertain"|"restored")}><option value="clear">{t.clear}</option><option value="uncertain">{t.uncertain}</option><option value="restored">{t.restored}</option></select>
                  <input value={annotationNote} onChange={e=>setAnnotationNote(e.target.value)} placeholder={t.annotationNote}/>
                  <button disabled={busy}>{t.saveAnnotation}</button>
                </form>
                <div className="admin-list">{annotations.map(a=><article className="audit-row" key={a.id}><strong>{a.reading_status} · [{a.start_offset},{a.end_offset})</strong><span lang="arc" dir="rtl">{a.segment_text} {a.note}</span></article>)}</div>
              </>}
            </section>}
          </> : null}
        </>}
      </section>
      <section className="source-registration">
        <h3>{t.records}</h3>
        {manuscripts.length === 0 ? <p className="empty-state">{t.empty}</p> : <div className="record-grid">{manuscripts.map((m) => <article className="record-card" key={m.id}>
          <span className="record-id">MANUSCRIPT · {String(m.id).padStart(4, "0")} · {m.record_status}</span>
          <h3>{m.title}</h3><p className="record-institution">{m.shelfmark}</p>
          <p className="record-meta">{m.institution_name || m.collection_name || "—"} · {m.date_display || "—"}</p>
          <p className="record-meta">{t.pages}: {m.page_count ?? 0}</p>
        </article>)}</div>}
      </section>
    </section>
  );
}
