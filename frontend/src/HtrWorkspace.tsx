import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";

type Language = "en" | "ar";
type Role = "researcher" | "expert" | "admin";
type Dataset = { id: number; dataset_name: string; dataset_version: string; status: string; item_count: number; manifest_sha256?: string | null; created_at: string; exported_at?: string | null };
type Model = { id: number; model_name: string; model_version: string; engine_name: string; engine_version: string; artifact_sha256: string; artifact_license: string; training_export_id: number; status: string; artifact_uploaded: boolean; evaluation_count: number; validated_by?: number | null; validated_at?: string | null };
type Page = { id: number; page_label: string; folio_label?: string | null; media_type: string; width_px?: number | null; height_px?: number | null; license_id: number; manuscript_id: number; shelfmark: string; title: string };
type ProcessingLicense = { id: number; license_code: string; name: string; rights_holder: string; review_status: string; allows_processing: boolean; license_uri?: string | null };
type EvaluationJob = { id: number; model_id: number; model_name: string; model_version: string; evaluation_export_id: number; status: string; evaluation_id?: number | null; report_sha256?: string | null; error_code?: string | null; cer?: number | null; wer?: number | null; metrics?: { line_count?: number; test_manuscript_count?: number } | null; created_at: string };
type TrainingJob = { id: number; dataset_export_id: number; model_name: string; model_version: string; architecture: string; epochs: number; batch_size: number; status: string; model_id?: number | null; error_code?: string | null; created_at: string };
type Job = { id: number; page_id: number; model_id: number; status: string; result_revision_ids: number[]; result_revisions?: { id: number; page_line_id: number; text_syriac: string; review_status: string; htr_confidence?: number | null; htr_raw_confidences?: number[]; htr_cuts?: unknown[]; htr_confidence_method?: string | null }[]; error_code?: string | null; created_at: string; completed_at?: string | null };

const text = {
  en: {
    kicker: "M5 · HANDWRITTEN TEXT RECOGNITION",
    title: "HTR workspace",
    intro: "Manage licensed Kraken models, evaluate them on held-out manuscripts, and queue recognition only where processing rights are verified.",
    processingRights: "Processing permissions", grantProcessing: "Grant processing", revokeProcessing: "Revoke processing", processingPermissionNote: "Reason for rights decision", noProcessingLicenses: "No license records available.", datasets: "Dataset snapshots", createDataset: "Create snapshot from eligible reviewed lines", datasetName: "Dataset name", datasetVersion: "Version", snapshot: "Create snapshot", exportCommand: "Private export command", noDatasets: "No dataset snapshots yet. Create an eligible snapshot in the expert training workflow first.", dataset: "Training dataset",
    modelRegistration: "Register a model", modelName: "Model name", modelVersion: "Model version", engineVersion: "Kraken version", artifactLicense: "Artifact license / terms", artifact: "Safetensors model file", checksum: "SHA-256 checksum", chooseFile: "Choose a .safetensors file", registerUpload: "Register and upload privately", uploadArtifact: "Retry artifact upload", registering: "Registering…",
    models: "Model registry", training: "Recognition training", createTraining: "Queue training job", architecture: "Architecture", epochs: "Epochs", batchSize: "Batch size", seed: "Random seed", trainingJobs: "Training jobs", noTrainingJobs: "No training jobs yet.", noModels: "No HTR models registered yet.", candidate: "Candidate", validated: "Validated", revoked: "Revoked", retired: "Retired", uploaded: "Artifact stored privately", missingArtifact: "Artifact not uploaded", evaluations: "Evaluations",
    evaluation: "Verified held-out evaluation", evaluationJobs: "Evaluation jobs", downloadReport: "Download report", queueEvaluation: "Queue server evaluation", noEvaluationJobs: "No evaluation jobs yet.", evaluationDataset: "Evaluation dataset snapshot", cer: "CER", wer: "WER", lineCount: "Test line count", charCount: "Character count", wordCount: "Word count", reportHash: "Evaluation report SHA-256", normalization: "Unicode normalization", whitespace: "Whitespace policy", method: "Evaluation method", recordEvaluation: "Record evaluation",
    validate: "Validate model", revoke: "Revoke model", validationNote: "Validation rationale",
    inference: "Queue inference", page: "Processing-authorized manuscript page", model: "Validated model", queue: "Queue recognition", jobs: "Inference jobs", noJobs: "No inference jobs yet.", refresh: "Refresh", status: "Status", resultRevisions: "Draft revisions", rawConfidence: "Raw decoder confidence (uncalibrated)", cuts: "Decoder character cuts (not Unicode alignment)", confidenceUnavailable: "Raw confidence unavailable", errorCode: "Error code",
    noPages: "No published page currently has verified processing permission.", rightsNote: "Processing permission is independent of display, download, redistribution, and training permission. Predictions remain unreviewed drafts and are not public scholarly text.", noEligibleModel: "No validated model with a private artifact is available.", select: "Select…",
    loadError: "Could not load HTR data.", saved: "Saved.", failed: "Request failed.", fileTooLarge: "The model file exceeds 512 MiB.", hashError: "Could not calculate the file checksum.", artifactMissing: "Select a .safetensors file first.", noExportedDataset: "The selected dataset must be exported and contain the required split.", reportHashHelp: "The isolated Kraken evaluator computes CER/WER from the held-out test split. Manual metric submission is disabled.",
  },
  ar: {
    kicker: "M5 · التعرّف على الكتابة اليدوية",
    title: "مساحة عمل HTR",
    intro: "إدارة نماذج Kraken المرخّصة وتقييمها على مخطوطات مستقلة، وتشغيل التعرّف فقط عندما يكون إذن المعالجة موثّقاً.",
    processingRights: "أذونات المعالجة", grantProcessing: "منح إذن المعالجة", revokeProcessing: "سحب إذن المعالجة", processingPermissionNote: "مبرر قرار الحقوق", noProcessingLicenses: "لا توجد سجلات تراخيص.", datasets: "لقطات مجموعات البيانات", createDataset: "إنشاء لقطة من الأسطر المراجعة والمؤهلة", datasetName: "اسم مجموعة البيانات", datasetVersion: "الإصدار", snapshot: "إنشاء لقطة", exportCommand: "أمر التصدير الخاص", noDatasets: "لا توجد لقطات بعد. أنشئ لقطة مؤهلة من مسار موافقات التدريب أولاً.", dataset: "مجموعة بيانات التدريب",
    modelRegistration: "تسجيل نموذج", modelName: "اسم النموذج", modelVersion: "إصدار النموذج", engineVersion: "إصدار Kraken", artifactLicense: "ترخيص النموذج أو شروطه", artifact: "ملف النموذج Safetensors", checksum: "بصمة SHA-256", chooseFile: "اختر ملف .safetensors", registerUpload: "تسجيل ورفع خاص", uploadArtifact: "إعادة رفع ملف النموذج", registering: "جارٍ التسجيل…",
    models: "سجل النماذج", training: "تدريب التعرّف", createTraining: "إضافة مهمة تدريب", architecture: "البنية", epochs: "عدد العصور التدريبية", batchSize: "حجم الدفعة", seed: "البذرة العشوائية", trainingJobs: "مهام التدريب", noTrainingJobs: "لا توجد مهام تدريب بعد.", noModels: "لا توجد نماذج HTR مسجلة بعد.", candidate: "مرشح", validated: "معتمد", revoked: "مسحوب", retired: "متقاعد", uploaded: "الملف محفوظ بشكل خاص", missingArtifact: "لم يُرفع الملف", evaluations: "التقييمات",
    evaluation: "تقييم مستقل موثّق", evaluationJobs: "مهام التقييم", downloadReport: "تنزيل التقرير", queueEvaluation: "إضافة مهمة تقييم آلية", noEvaluationJobs: "لا توجد مهام تقييم بعد.", evaluationDataset: "لقطة بيانات الاختبار", cer: "معدل خطأ الأحرف CER", wer: "معدل خطأ الكلمات WER", lineCount: "عدد أسطر الاختبار", charCount: "عدد الأحرف", wordCount: "عدد الكلمات", reportHash: "بصمة تقرير التقييم SHA-256", normalization: "تطبيع Unicode", whitespace: "سياسة المسافات", method: "طريقة التقييم", recordEvaluation: "حفظ التقييم",
    validate: "اعتماد النموذج", revoke: "سحب النموذج", validationNote: "مبررات الاعتماد",
    inference: "تشغيل التعرّف", page: "صفحة لديها إذن معالجة موثّق", model: "نموذج معتمد", queue: "إضافة مهمة تعرّف", jobs: "مهام التعرّف", noJobs: "لا توجد مهام بعد.", refresh: "تحديث", status: "الحالة", resultRevisions: "مسودات القراءة", rawConfidence: "ثقة المرمّز الخام (غير معايرة)", cuts: "حدود تقطيع المرمّز (ليست محاذاة Unicode)", confidenceUnavailable: "قيم الثقة الخام غير متاحة", errorCode: "رمز الخطأ",
    noPages: "لا توجد حالياً صفحة منشورة تملك إذن معالجة موثّقاً.", noEligibleModel: "لا يوجد نموذج معتمد وملفه محفوظ بشكل خاص.", rightsNote: "إذن المعالجة مستقل عن العرض والتنزيل وإعادة التوزيع والتدريب. تبقى النتائج مسودات غير مراجعة ولا تُعرض كنص علمي عام.", select: "اختر…",
    loadError: "تعذر تحميل بيانات HTR.", saved: "تم الحفظ.", failed: "فشل الطلب.", fileTooLarge: "حجم ملف النموذج يتجاوز 512 ميغابايت.", hashError: "تعذر حساب بصمة الملف.", artifactMissing: "اختر ملف .safetensors أولاً.", noExportedDataset: "يجب تصدير مجموعة البيانات المختارة وأن تحتوي على التقسيم المطلوب.", reportHashHelp: "عامل Kraken المعزول يحسب CER/WER من مجموعة الاختبار المستقلة. إدخال المقاييس يدوياً معطّل.",
  },
};

async function request<T>(token: string, path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function sha256Hex(buffer: ArrayBuffer): string {
  return Array.from(new Uint8Array(buffer), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export default function HtrWorkspace({ token, language, userRole }: {
  token: string | null;
  language: Language;
  userRole: Role;
}) {
  const t = text[language];
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [pages, setPages] = useState<Page[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [trainingJobs, setTrainingJobs] = useState<TrainingJob[]>([]);
  const [evaluationJobs, setEvaluationJobs] = useState<EvaluationJob[]>([]);
  const [processingLicenses, setProcessingLicenses] = useState<ProcessingLicense[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [datasetForm, setDatasetForm] = useState({ dataset_name: "cpa-htr", dataset_version: "0.1.0" });
  const [trainingForm, setTrainingForm] = useState({ dataset_export_id: "", model_name: "Tirs recognition model", model_version: "0.1.0", artifact_license: "", architecture: "vgsl", epochs: "24", batch_size: "8", seed: "42" });
  const [modelForm, setModelForm] = useState({ model_name: "", model_version: "0.1.0", engine_version: "7.3.0", artifact_license: "", training_export_id: "", artifact_sha256: "" });
  const [artifactFile, setArtifactFile] = useState<File | null>(null);
  const [evaluationForm, setEvaluationForm] = useState({ model_id: "", evaluation_export_id: "" });
  const [inferenceForm, setInferenceForm] = useState({ page_id: "", model_id: "" });

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [datasetRows, modelRows, pageRows, jobRows, trainingRows, evaluationRows, processingRows] = await Promise.all([
        request<Dataset[]>(token, "/api/v1/expert/htr/datasets"),
        request<Model[]>(token, "/api/v1/expert/htr/models"),
        request<Page[]>(token, "/api/v1/expert/htr/processable-pages"),
        request<Job[]>(token, "/api/v1/expert/htr/inference-jobs"),
        request<TrainingJob[]>(token, "/api/v1/expert/htr/training-jobs"),
        request<EvaluationJob[]>(token, "/api/v1/expert/htr/evaluation-jobs"),
        userRole === "admin" ? request<ProcessingLicense[]>(token, "/api/v1/admin/htr/processing-licenses") : Promise.resolve([]),
      ]);
      setDatasets(datasetRows); setModels(modelRows); setPages(pageRows); setJobs(jobRows); setTrainingJobs(trainingRows); setEvaluationJobs(evaluationRows); setProcessingLicenses(processingRows);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : t.loadError);
    } finally {
      setLoading(false);
    }
  }, [token, t.loadError, userRole]);

  useEffect(() => { void refresh(); }, [refresh]);

  const validatedModels = useMemo(() => models.filter((model) => model.status === "validated" && model.artifact_uploaded), [models]);

  async function createDataset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await request(token, "/api/v1/expert/htr/datasets", {
        method: "POST", body: JSON.stringify(datasetForm),
      });
      setMessage(t.saved); await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  async function queueTraining(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await request(token, "/api/v1/expert/htr/training-jobs", {
        method: "POST",
        body: JSON.stringify({
          ...trainingForm,
          dataset_export_id: Number(trainingForm.dataset_export_id),
          epochs: Number(trainingForm.epochs),
          batch_size: Number(trainingForm.batch_size),
          seed: Number(trainingForm.seed),
        }),
      });
      setMessage(t.saved); await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  async function chooseArtifact(file: File | null) {
    setArtifactFile(file);
    if (!file) { setModelForm((current) => ({ ...current, artifact_sha256: "" })); return; }
    if (file.size > 512 * 1024 * 1024) {
      setArtifactFile(null); setModelForm((current) => ({ ...current, artifact_sha256: "" }));
      setError(t.fileTooLarge); return;
    }
    setError("");
    try {
      const hash = sha256Hex(await crypto.subtle.digest("SHA-256", await file.arrayBuffer()));
      setModelForm((current) => ({ ...current, artifact_sha256: hash }));
    } catch {
      setError(t.hashError);
    }
  }

  async function registerModel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !artifactFile) { setError(t.artifactMissing); return; }
    setBusy(true); setError(""); setMessage("");
    try {
      const model = await request<Model>(token, "/api/v1/expert/htr/models", {
        method: "POST",
        body: JSON.stringify({ ...modelForm, training_export_id: Number(modelForm.training_export_id) }),
      });
      const data = new FormData(); data.append("file", artifactFile);
      await request(token, `/api/v1/expert/htr/models/${model.id}/artifact`, { method: "POST", body: data });
      setModelForm({ model_name: "", model_version: "0.1.0", engine_version: "7.3.0", artifact_license: "", training_export_id: "", artifact_sha256: "" });
      setArtifactFile(null); setMessage(t.saved); await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : t.failed);
      await refresh();
    } finally { setBusy(false); }
  }

  async function retryArtifactUpload(model: Model, file: File) {
    if (!token) return;
    if (file.size > 512 * 1024 * 1024) { setError(t.fileTooLarge); return; }
    setBusy(true); setError(""); setMessage("");
    try {
      const hash = sha256Hex(await crypto.subtle.digest("SHA-256", await file.arrayBuffer()));
      if (hash !== model.artifact_sha256) throw new Error("SHA-256 does not match the registered model checksum");
      const data = new FormData(); data.append("file", file);
      await request(token, `/api/v1/expert/htr/models/${model.id}/artifact`, { method: "POST", body: data });
      setMessage(t.saved); await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  async function queueEvaluation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await request(token, `/api/v1/expert/htr/models/${evaluationForm.model_id}/evaluation-jobs`, {
        method: "POST",
        body: JSON.stringify({ evaluation_export_id: Number(evaluationForm.evaluation_export_id) }),
      });
      setMessage(t.saved); await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  async function downloadEvaluationReport(jobId: number) {
    if (!token) return;
    setBusy(true); setError("");
    try {
      const response = await fetch(`/api/v1/expert/htr/evaluation-jobs/${jobId}/report`, {
        headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null) as { detail?: string } | null;
        throw new Error(body?.detail ?? `Request failed (${response.status})`);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = `tirs-htr-evaluation-${jobId}.json`;
      anchor.click(); URL.revokeObjectURL(url);
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  async function validateModel(modelId: number) {
    if (!token || userRole !== "admin") return;
    const validation_note = window.prompt(t.validationNote);
    if (!validation_note || validation_note.trim().length < 20) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await request(token, `/api/v1/admin/htr/models/${modelId}/validate`, {
        method: "POST", body: JSON.stringify({ validation_note: validation_note.trim() }),
      });
      setMessage(t.saved); await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  async function setProcessingPermission(license: ProcessingLicense, allows_processing: boolean) {
    if (!token || userRole !== "admin") return;
    const review_note = window.prompt(t.processingPermissionNote);
    if (!review_note || review_note.trim().length < 20) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await request(token, `/api/v1/admin/htr/licenses/${license.id}/processing-permission`, {
        method: "PUT",
        body: JSON.stringify({ allows_processing, review_note: review_note.trim() }),
      });
      setMessage(t.saved); await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  async function revokeModel(modelId: number) {
    if (!token || userRole !== "admin") return;
    if (!window.confirm(language === "ar" ? "سيُسحب النموذج وتُبطل مهام التعرّف المرتبطة به. هل تريد المتابعة؟" : "Revoke this model and invalidate its pending inference/evaluation jobs?")) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await request(token, `/api/v1/admin/htr/models/${modelId}/revoke`, { method: "POST" });
      setMessage(t.saved); await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  async function queueInference(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await request(token, "/api/v1/expert/htr/inference-jobs", {
        method: "POST",
        body: JSON.stringify({ page_id: Number(inferenceForm.page_id), model_id: Number(inferenceForm.model_id) }),
      });
      setMessage(t.saved); setInferenceForm({ page_id: "", model_id: "" }); await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.failed); }
    finally { setBusy(false); }
  }

  const input = "workflow-form";
  return (
    <section className="htr-workspace content-panel" aria-labelledby="htr-title">
      <div className="section-heading"><div><p className="section-kicker">{t.kicker}</p><h2 id="htr-title">{t.title}</h2></div><button className="secondary-action htr-refresh" type="button" onClick={() => void refresh()} disabled={loading}>{t.refresh}</button></div>
      <p className="section-description">{t.intro}</p>
      {error && <div className="error-state" role="alert">{error}</div>}
      {message && <p className="account-message" role="status">{message}</p>}
      {loading && <p className="muted">{language === "ar" ? "جارٍ التحميل…" : "Loading…"}</p>}

      <section className="htr-block">
        <h3>{t.processingRights}</h3>
        {userRole === "admin" ? (processingLicenses.length ? <div className="htr-list">{processingLicenses.map((license) => <article className="htr-row" key={license.id}>
          <div><strong>{license.name} · {license.license_code}</strong><span>#{license.id} · {license.rights_holder} · {license.review_status}</span><span>{license.allows_processing ? t.grantProcessing : t.revokeProcessing}: {license.allows_processing ? "ON" : "OFF"}</span></div>
          <button type="button" className="secondary-action" disabled={busy || (license.review_status !== "verified" && !license.allows_processing)} onClick={() => void setProcessingPermission(license, !license.allows_processing)}>{license.allows_processing ? t.revokeProcessing : t.grantProcessing}</button>
        </article>)}</div> : <p className="muted">{t.noProcessingLicenses}</p>) : null}
        <p className="muted htr-help">{t.rightsNote}</p>
      </section>

      <section className="htr-block">
        <h3>{t.datasets}</h3>
        <form className={input + " workflow-grid"} onSubmit={createDataset}>
          <input required minLength={3} maxLength={120} pattern="[A-Za-z0-9][A-Za-z0-9._-]*" value={datasetForm.dataset_name} placeholder={t.datasetName} onChange={(e) => setDatasetForm({ ...datasetForm, dataset_name: e.target.value })} />
          <input required minLength={1} maxLength={40} pattern="[A-Za-z0-9][A-Za-z0-9._-]*" value={datasetForm.dataset_version} placeholder={t.datasetVersion} onChange={(e) => setDatasetForm({ ...datasetForm, dataset_version: e.target.value })} />
          <button type="submit" disabled={busy}>{t.snapshot}</button>
        </form>
        {datasets.length ? <div className="htr-list">{datasets.map((dataset) => <article className="htr-row" key={dataset.id}>
          <div><strong>{dataset.dataset_name} · {dataset.dataset_version}</strong><span>#{dataset.id} · {dataset.status} · {dataset.item_count} lines</span>
            {dataset.status === "prepared" && <code>{t.exportCommand}: docker compose --profile htr run --rm htr export {dataset.id}</code>}
          </div>
          {dataset.manifest_sha256 && <code>{dataset.manifest_sha256.slice(0, 16)}…</code>}
        </article>)}</div> : <p className="muted">{t.noDatasets}</p>}
      </section>

      <section className="htr-block">
        <h3>{t.training}</h3>
        <form className={input + " workflow-grid"} onSubmit={queueTraining}>
          <select required value={trainingForm.dataset_export_id} onChange={(e) => setTrainingForm({ ...trainingForm, dataset_export_id: e.target.value })}>
            <option value="">{t.dataset}</option>{datasets.filter((d) => d.status === "exported").map((d) => <option key={d.id} value={d.id}>{d.dataset_name} · {d.dataset_version} · #{d.id}</option>)}
          </select>
          <input required minLength={3} maxLength={120} pattern="[A-Za-z0-9][A-Za-z0-9._ -]*" value={trainingForm.model_name} placeholder={t.modelName} onChange={(e) => setTrainingForm({ ...trainingForm, model_name: e.target.value })} />
          <input required value={trainingForm.model_version} placeholder={t.modelVersion} onChange={(e) => setTrainingForm({ ...trainingForm, model_version: e.target.value })} />
          <input required minLength={3} maxLength={2000} value={trainingForm.artifact_license} placeholder={t.artifactLicense} onChange={(e) => setTrainingForm({ ...trainingForm, artifact_license: e.target.value })} />
          <select value={trainingForm.architecture} onChange={(e) => setTrainingForm({ ...trainingForm, architecture: e.target.value })}><option value="vgsl">VGSL</option><option value="ppocrv6">PP-OCRv6</option></select>
          <input required type="number" min="1" max="200" value={trainingForm.epochs} placeholder={t.epochs} onChange={(e) => setTrainingForm({ ...trainingForm, epochs: e.target.value })} />
          <input required type="number" min="1" max="64" value={trainingForm.batch_size} placeholder={t.batchSize} onChange={(e) => setTrainingForm({ ...trainingForm, batch_size: e.target.value })} />
          <input required type="number" min="0" max="2147483647" value={trainingForm.seed} placeholder={t.seed} onChange={(e) => setTrainingForm({ ...trainingForm, seed: e.target.value })} />
          <button type="submit" disabled={busy || !datasets.some((d) => d.id === Number(trainingForm.dataset_export_id) && d.status === "exported")}>{t.createTraining}</button>
        </form>
        <p className="muted htr-help">The worker uses only train and validation splits for fitting. The held-out test split is used only after training.</p>
        <div className="htr-list">{trainingJobs.length ? trainingJobs.map((job) => <article className="htr-row" key={job.id}>
          <div><strong>Training #{job.id} · {job.model_name} {job.model_version}</strong><span>Dataset #{job.dataset_export_id} · {job.architecture} · {job.epochs} epochs · {job.batch_size} batch · {job.status}</span>
            {job.model_id && <span>Candidate model #{job.model_id}</span>}
            {job.error_code && <span>{t.errorCode}: {job.error_code}</span>}
          </div>
        </article>) : <p className="muted">{t.noTrainingJobs}</p>}</div>
        <p className="muted htr-help">Run the private trainer with: <code>docker compose --profile htr run --rm htr-trainer</code></p>
      </section>

      <section className="htr-block">
        <h3>{t.modelRegistration}</h3>
        <form className={input + " workflow-grid"} onSubmit={registerModel}>
          <input required minLength={3} maxLength={120} value={modelForm.model_name} placeholder={t.modelName} onChange={(e) => setModelForm({ ...modelForm, model_name: e.target.value })} />
          <input required value={modelForm.model_version} placeholder={t.modelVersion} onChange={(e) => setModelForm({ ...modelForm, model_version: e.target.value })} />
          <input required value={modelForm.engine_version} placeholder={t.engineVersion} onChange={(e) => setModelForm({ ...modelForm, engine_version: e.target.value })} />
          <input required minLength={3} maxLength={2000} value={modelForm.artifact_license} placeholder={t.artifactLicense} onChange={(e) => setModelForm({ ...modelForm, artifact_license: e.target.value })} />
          <select required value={modelForm.training_export_id} onChange={(e) => setModelForm({ ...modelForm, training_export_id: e.target.value })}>
            <option value="">{t.dataset}</option>{datasets.filter((d) => d.status === "exported").map((d) => <option key={d.id} value={d.id}>{d.dataset_name} · {d.dataset_version} · #{d.id}</option>)}
          </select>
          <label className="htr-file">{t.artifact}<input required type="file" accept=".safetensors" onChange={(e) => void chooseArtifact(e.target.files?.[0] ?? null)} /></label>
          <label className="htr-hash">{t.checksum}<input readOnly value={modelForm.artifact_sha256} placeholder="SHA-256" /></label>
          <button type="submit" disabled={busy || !artifactFile || !modelForm.artifact_sha256}>{busy ? t.registering : t.registerUpload}</button>
        </form>
      </section>

      <section className="htr-block">
        <h3>{t.models}</h3>
        {models.length ? <div className="htr-list">{models.map((model) => <article className="htr-row htr-model" key={model.id}>
          <div><strong>{model.model_name} · {model.model_version}</strong><span>#{model.id} · {model.engine_name} {model.engine_version} · {model.status} · {model.evaluation_count} {t.evaluations}</span><span>{model.artifact_uploaded ? t.uploaded : t.missingArtifact} · SHA-256 {model.artifact_sha256.slice(0, 16)}…</span></div>
          {model.status === "candidate" && !model.artifact_uploaded && <label className="htr-file">{t.uploadArtifact}<input type="file" accept=".safetensors" disabled={busy} onChange={(e) => { const file = e.target.files?.[0]; if (file) void retryArtifactUpload(model, file); e.currentTarget.value = ""; }} /></label>}
          {userRole === "admin" && model.status === "candidate" && model.artifact_uploaded && model.evaluation_count > 0 && <button type="button" className="secondary-action" disabled={busy} onClick={() => void validateModel(model.id)}>{t.validate}</button>}
          {userRole === "admin" && model.status !== "revoked" && <button type="button" className="secondary-action" disabled={busy} onClick={() => void revokeModel(model.id)}>{t.revoke}</button>}
        </article>)}</div> : <p className="muted">{t.noModels}</p>}
      </section>

      <section className="htr-block">
        <h3>{t.evaluation}</h3>
        <form className={input + " workflow-grid"} onSubmit={queueEvaluation}>
          <select required value={evaluationForm.model_id} onChange={(e) => setEvaluationForm({ ...evaluationForm, model_id: e.target.value })}>
            <option value="">{t.model}</option>{models.filter((m) => m.status === "candidate" && m.artifact_uploaded).map((m) => <option key={m.id} value={m.id}>{m.model_name} · {m.model_version}</option>)}
          </select>
          <select required value={evaluationForm.evaluation_export_id} onChange={(e) => setEvaluationForm({ ...evaluationForm, evaluation_export_id: e.target.value })}>
            <option value="">{t.evaluationDataset}</option>{datasets.filter((d) => d.status === "exported").map((d) => <option key={d.id} value={d.id}>{d.dataset_name} · {d.dataset_version} · #{d.id}</option>)}
          </select>
          <button type="submit" disabled={busy || !evaluationForm.model_id || !evaluationForm.evaluation_export_id}>{t.queueEvaluation}</button>
        </form>
        <p className="muted htr-help">{t.reportHashHelp}</p>
        <h4>{t.evaluationJobs}</h4>
        <div className="htr-list">{evaluationJobs.length ? evaluationJobs.map((job) => <article className="htr-row" key={job.id}>
          <div><strong>Evaluation #{job.id} · {job.model_name} {job.model_version}</strong>
            <span>Dataset #{job.evaluation_export_id} · {t.status}: {job.status}</span>
            {job.cer != null && <span>{t.cer}: {Number(job.cer).toFixed(5)} · {t.wer}: {Number(job.wer).toFixed(5)}</span>}
            {job.metrics?.line_count != null && <span>{t.lineCount}: {job.metrics.line_count} · {job.metrics.test_manuscript_count ?? "—"} manuscripts</span>}
            {job.report_sha256 && <span>{t.checksum}: {job.report_sha256}</span>}
            {job.status === "completed" && <button type="button" className="secondary-action" disabled={busy} onClick={() => void downloadEvaluationReport(job.id)}>{t.downloadReport}</button>}
            {job.error_code && <span>{t.errorCode}: {job.error_code}</span>}
          </div>
        </article>) : <p className="muted">{t.noEvaluationJobs}</p>}</div>
      </section>

      <section className="htr-block">
        <div className="section-heading"><h3>{t.jobs}</h3><button type="button" className="secondary-action htr-refresh" onClick={() => void refresh()} disabled={loading}>{t.refresh}</button></div>
        {jobs.length ? <div className="htr-list">{jobs.map((job) => <article className="htr-row" key={job.id}>
          <div><strong>Job #{job.id} · {t.status}: {job.status}</strong><span>Page #{job.page_id} · Model #{job.model_id} · {new Date(job.created_at).toLocaleString()}</span>
            {job.result_revision_ids?.length > 0 && <span>{t.resultRevisions}: {job.result_revision_ids.map((id) => `#${id}`).join(", ")}</span>}
            {job.result_revisions?.map((revision) => <div className="htr-result" key={revision.id}>
              <span className="syriac-text" lang="syc" dir="rtl">{revision.text_syriac}</span>
              <span>{t.status}: {revision.review_status} · {revision.htr_confidence == null ? t.confidenceUnavailable : `${t.rawConfidence}: ${Number(revision.htr_confidence).toFixed(3)}`}</span>
              {revision.htr_raw_confidences?.length ? <code>{revision.htr_raw_confidences.map(value => Number(value).toFixed(2)).join(", ")}</code> : null}
              {revision.htr_cuts?.length ? <span>{t.cuts}: <code>{JSON.stringify(revision.htr_cuts)}</code></span> : null}
            </div>)}
            {job.error_code && <span>{t.errorCode}: {job.error_code}</span>}
          </div>
        </article>)}</div> : <p className="muted">{t.noJobs}</p>}
      </section>
      <aside className="htr-rights-note"><strong>{t.rightsNote}</strong></aside>
    </section>
  );
}
