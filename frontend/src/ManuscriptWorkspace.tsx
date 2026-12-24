import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";

type Language = "en" | "ar";
type Institution = { id: number; name: string; country_code?: string | null };
type Repository = { id: number; institution_id: number; name: string; institution_name: string };
type Collection = { id: number; repository_id: number; name: string; repository_name: string; institution_name: string };
type Manuscript = {
  id: number; collection_id: number; shelfmark: string; title: string;
  date_display?: string | null; record_status: string;
  collection_name?: string; repository_name?: string; institution_name?: string;
  pages?: Page[];
};
type Page = {
  id: number; page_label: string; folio_label?: string | null; folio_side: string;
  sequence_number?: number | null; media_type: string; image_bytes?: number;
  license_id: number; record_status: string;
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

  const selected = manuscripts.find((item) => item.id === Number(selectedManuscript));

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
      <section className="source-registration">
        <h3>{t.records}</h3>
        {manuscripts.length === 0 ? <p className="empty-state">{t.empty}</p> : <div className="record-grid">{manuscripts.map((m) => <article className="record-card" key={m.id}>
          <span className="record-id">MANUSCRIPT · {String(m.id).padStart(4, "0")} · {m.record_status}</span>
          <h3>{m.title}</h3><p className="record-institution">{m.shelfmark}</p>
          <p className="record-meta">{m.institution_name || m.collection_name || "—"} · {m.date_display || "—"}</p>
          <p className="record-meta">{t.pages}: {m.pages?.length ?? "—"}</p>
        </article>)}</div>}
      </section>
    </section>
  );
}
