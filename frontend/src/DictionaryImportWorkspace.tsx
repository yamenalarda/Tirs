import { useState } from "react";

type Language = "en" | "ar";
type Source = { id: number; title: string; language_scope: string };
type License = { id: number; name: string };
type Preview = {
  filename: string; sha256: string; rows: number; entries: number; senses: number;
  duplicate_batch_id: number | null; will_import_as: string;
  sample: Array<{ lemma: string; normalized_lemma: string; senses: Array<{ sense_number: number; gloss: string }> }>;
};
type Props = {
  token: string | null;
  language: Language;
  sources: Source[];
  licenses: License[];
  onImported: () => Promise<void>;
};

const labels = {
  en: {
    title: "M7 · Dictionary CSV import",
    intro: "Import a UTF-8 CSV into the selected CPA source. Each row represents one sense; repeated lemmas are grouped into one entry.",
    file: "CSV file", source: "CPA dictionary source", entryLicense: "Entry text license",
    senseLicense: "Sense / definition license", preview: "Validate & preview",
    commit: "Import as pending review", rows: "Rows", entries: "Entries", senses: "Senses",
    duplicate: "This exact file was already imported for this source.",
    pending: "Imported entries remain pending expert review and are not publicly searchable.",
    choose: "Choose…", success: "Import completed. The new entries are awaiting expert review.",
    error: "CSV import failed.", sample: "Preview sample", busy: "Working…",
  },
  ar: {
    title: "M7 · استيراد القاموس CSV",
    intro: "استورد ملف UTF-8 إلى مصدر CPA المحدد. يمثل كل صف معنى واحداً، وتُجمع الصفوف ذات المدخل نفسه ضمن مدخل معجمي واحد.",
    file: "ملف CSV", source: "مصدر القاموس CPA", entryLicense: "ترخيص نص المدخل",
    senseLicense: "ترخيص المعنى والتعريف", preview: "تحقق واعرض معاينة",
    commit: "استيراد بانتظار المراجعة", rows: "الصفوف", entries: "المداخل", senses: "المعاني",
    duplicate: "سبق استيراد الملف نفسه لهذا المصدر.",
    pending: "تبقى المداخل المستوردة بانتظار مراجعة خبير ولا تظهر في البحث العام.",
    choose: "اختر…", success: "اكتمل الاستيراد. المداخل الجديدة بانتظار مراجعة الخبير.",
    error: "فشل استيراد CSV.", sample: "عينة المعاينة", busy: "جارٍ التنفيذ…",
  },
};

export default function DictionaryImportWorkspace({ token, language, sources, licenses, onImported }: Props) {
  const t = labels[language];
  const [file, setFile] = useState<File | null>(null);
  const [sourceId, setSourceId] = useState("");
  const [entryLicenseId, setEntryLicenseId] = useState("");
  const [senseLicenseId, setSenseLicenseId] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(mode: "preview" | "commit") {
    if (!file || !sourceId || !entryLicenseId || !senseLicenseId) return;
    setBusy(true); setMessage("");
    const form = new FormData();
    form.append("file", file);
    form.append("source_id", sourceId);
    form.append("entry_license_id", entryLicenseId);
    form.append("sense_license_id", senseLicenseId);
    try {
      const response = await fetch(mode === "preview"
        ? "/api/v1/admin/dictionary/imports/preview"
        : "/api/v1/admin/dictionary/imports", {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : t.error);
      if (mode === "preview") setPreview(data as Preview);
      else {
        setPreview(null); setFile(null); setMessage(t.success);
        const input = document.getElementById("m7-dictionary-csv") as HTMLInputElement | null;
        if (input) input.value = "";
        await onImported();
      }
    } catch (cause) {
      setMessage(cause instanceof Error ? cause.message : t.error);
    } finally { setBusy(false); }
  }

  const canSubmit = !!file && !!sourceId && !!entryLicenseId && !!senseLicenseId;
  const canCommit = canSubmit && !!preview && preview.duplicate_batch_id === null;

  return <section className="dictionary-import source-registration" aria-labelledby="m7-import-title">
    <h3 id="m7-import-title">{t.title}</h3>
    <p className="section-description">{t.intro}</p>
    <div className="workflow-form workflow-grid">
      <label>{t.file}<input id="m7-dictionary-csv" type="file" accept=".csv,text/csv" onChange={event => { setFile(event.target.files?.[0] ?? null); setPreview(null); setMessage(""); }} /></label>
      <label>{t.source}<select value={sourceId} onChange={event => { setSourceId(event.target.value); setPreview(null); }}>
        <option value="">{t.choose}</option>{sources.filter(source => /CPA|CHRISTIAN PALESTINIAN ARAMAIC/i.test(source.language_scope)).map(source =>
          <option key={source.id} value={source.id}>{source.title}</option>)}
      </select></label>
      <label>{t.entryLicense}<select value={entryLicenseId} onChange={event => { setEntryLicenseId(event.target.value); setPreview(null); }}>
        <option value="">{t.choose}</option>{licenses.map(item => <option key={item.id} value={item.id}>{item.name} · #{item.id}</option>)}
      </select></label>
      <label>{t.senseLicense}<select value={senseLicenseId} onChange={event => { setSenseLicenseId(event.target.value); setPreview(null); }}>
        <option value="">{t.choose}</option>{licenses.map(item => <option key={item.id} value={item.id}>{item.name} · #{item.id}</option>)}
      </select></label>
    </div>
    <div className="workflow-actions">
      <button type="button" disabled={!canSubmit || busy} onClick={() => submit("preview")}>{busy ? t.busy : t.preview}</button>
      <button type="button" disabled={!canCommit || busy} onClick={() => submit("commit")}>{t.commit}</button>
    </div>
    {message && <p className="account-message" role="status">{message}</p>}
    {preview && <div className="dictionary-import-preview" aria-live="polite">
      <div className="dictionary-import-stats">
        <span>{t.rows}: <strong>{preview.rows}</strong></span>
        <span>{t.entries}: <strong>{preview.entries}</strong></span>
        <span>{t.senses}: <strong>{preview.senses}</strong></span>
      </div>
      {preview.duplicate_batch_id !== null && <p className="account-error">{t.duplicate} #{preview.duplicate_batch_id}</p>}
      <p className="record-meta">{t.pending}</p>
      <p className="record-id">{preview.filename} · SHA-256 {preview.sha256}</p>
      <h4>{t.sample}</h4>
      {preview.sample.map((entry, index) => <article className="dictionary-import-sample" key={index}>
        <strong lang="syc" dir="rtl">{entry.lemma}</strong>
        <span>{entry.senses.map(sense => `${sense.sense_number}. ${sense.gloss}`).join(" · ")}</span>
      </article>)}
    </div>}
  </section>;
}
