import { useEffect, useState } from "react";

type Language = "en" | "ar";
type Manuscript = {
  id: number;
  collection_id: number;
  archival_source_id?: number | null;
  shelfmark: string;
  title: string;
  language_codes: string[];
  script_description?: string | null;
  date_display?: string | null;
  date_earliest?: string | null;
  date_latest?: string | null;
  physical_description?: string | null;
  catalog_uri?: string | null;
  collection_name: string;
  institution_id: number;
  institution_name: string;
  country_code?: string | null;
  website_uri?: string | null;
};
type ManuscriptPage = {
  id: number;
  source_id: number;
  manuscript_id: number;
  page_label: string;
  media_type: string;
  width_px?: number | null;
  height_px?: number | null;
  license_id: number;
  folio_label?: string | null;
  folio_side: "recto" | "verso" | "unknown";
  sequence_number?: number | null;
};

type Props = {
  language: Language;
  onOpenPage: (page: ManuscriptPage) => void;
};

const text = {
  en: {
    intro: "Browse published manuscript records. Images are intentionally withheld until their storage and display permissions are verified.",
    loading: "Loading manuscript records…",
    error: "The manuscript catalog could not be loaded.",
    empty: "No published manuscript records are available yet.",
    institution: "Institution",
    collection: "Collection",
    shelfmark: "Shelfmark",
    language: "Languages",
    script: "Script",
    date: "Date",
    description: "Physical description",
    pages: "Displayable pages",
    noPages: "No pages with verified display permission are linked to this manuscript yet.",
    openPage: "Open page record",
    catalog: "Institutional catalog",
    back: "Back to catalog",
    recto: "Recto",
    verso: "Verso",
    unknown: "Side not specified",
    page: "Page",
    rights: "Display rights verified",
  },
  ar: {
    intro: "تصفّح سجلات المخطوطات المنشورة. لا نعرض الصور قبل التحقق من التخزين وأذونات العرض.",
    loading: "جارٍ تحميل سجلات المخطوطات…",
    error: "تعذر تحميل فهرس المخطوطات.",
    empty: "لا توجد سجلات مخطوطات منشورة حالياً.",
    institution: "المؤسسة",
    collection: "المجموعة",
    shelfmark: "رقم الحفظ",
    language: "اللغات",
    script: "نوع الخط",
    date: "التاريخ",
    description: "الوصف المادي",
    pages: "الصفحات المسموح بعرضها",
    noPages: "لا توجد صفحات مرتبطة بهذه المخطوطة لديها إذن عرض موثّق بعد.",
    openPage: "فتح سجل الصفحة",
    catalog: "فهرس المؤسسة",
    back: "العودة إلى الفهرس",
    recto: "وجه Recto",
    verso: "وجه Verso",
    unknown: "الوجه غير محدد",
    page: "صفحة",
    rights: "تم التحقق من إذن العرض",
  },
};

export default function ManuscriptCatalog({ language, onOpenPage }: Props) {
  const t = text[language];
  const [items, setItems] = useState<Manuscript[]>([]);
  const [selected, setSelected] = useState<Manuscript | null>(null);
  const [pages, setPages] = useState<ManuscriptPage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    fetch("/api/v1/manuscripts", { headers: { Accept: "application/json" } })
      .then(async (response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.json() as Promise<Manuscript[]>;
      })
      .then((data) => { if (active) setItems(data); })
      .catch(() => { if (active) setError(t.error); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [t.error]);

  useEffect(() => {
    if (!selected) { setPages([]); return; }
    let active = true;
    setLoading(true);
    setError("");
    fetch(`/api/v1/manuscripts/${selected.id}/pages`, { headers: { Accept: "application/json" } })
      .then(async (response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.json() as Promise<ManuscriptPage[]>;
      })
      .then((data) => { if (active) setPages(data); })
      .catch(() => { if (active) setError(t.error); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [selected, t.error]);

  return (
    <section className="manuscript-catalog" aria-live="polite">
      <p className="section-description">{t.intro}</p>
      {selected ? (
        <>
          <button className="back-link" onClick={() => { setSelected(null); setError(""); }}>{t.back}</button>
          <div className="manuscript-detail">
            <div className="section-heading">
              <div><p className="section-kicker">{t.shelfmark} · {selected.shelfmark}</p><h2>{selected.title}</h2></div>
              {selected.catalog_uri && <a className="text-link" href={selected.catalog_uri} target="_blank" rel="noreferrer">{t.catalog} ↗</a>}
            </div>
            <div className="metadata-strip">
              <div><span>{t.institution}</span><strong>{selected.institution_name}</strong></div>
              <div><span>{t.collection}</span><strong>{selected.collection_name}</strong></div>
              <div><span>{t.date}</span><strong>{selected.date_display || "—"}</strong></div>
              <div><span>{t.language}</span><strong>{selected.language_codes?.join(", ") || "—"}</strong></div>
              <div><span>{t.script}</span><strong>{selected.script_description || "—"}</strong></div>
              <div><span>{t.shelfmark}</span><strong>{selected.shelfmark}</strong></div>
            </div>
            {selected.physical_description && <p className="record-meta">{t.description}: {selected.physical_description}</p>}
            <h3 className="subheading">{t.pages}</h3>
            {loading ? <p className="muted">{t.loading}</p> : pages.length ? (
              <div className="record-grid">{pages.map((page) => (
                <article className="record-card" key={page.id}>
                  <span className="record-id">{t.rights.toUpperCase()}</span>
                  <h3>{page.folio_label || page.page_label}</h3>
                  <p className="record-meta">{t.page} #{page.sequence_number ?? page.id} · {page.folio_side === "recto" ? t.recto : page.folio_side === "verso" ? t.verso : t.unknown}</p>
                  <p className="record-meta">{page.media_type} · {page.width_px && page.height_px ? `${page.width_px} × ${page.height_px}` : "—"}</p>
                  <button className="text-link-button" onClick={() => onOpenPage(page)}>{t.openPage} ↗</button>
                </article>
              ))}</div>
            ) : <p className="empty-state">{t.noPages}</p>}
          </div>
        </>
      ) : loading ? <p className="muted loading-state">{t.loading}</p> : error ? <div className="error-state" role="alert">{error}</div> : items.length ? (
        <div className="record-grid">{items.map((item) => (
          <button className="manuscript-record-button" key={item.id} onClick={() => setSelected(item)}>
            <span className="record-id">{item.institution_name} · {item.collection_name}</span>
            <strong>{item.title}</strong>
            <span className="record-meta">{t.shelfmark}: {item.shelfmark}</span>
            <span className="record-meta">{t.date}: {item.date_display || "—"}</span>
            <span className="text-link">{language === "ar" ? "عرض التفاصيل ↗" : "View details ↗"}</span>
          </button>
        ))}</div>
      ) : <p className="empty-state">{t.empty}</p>}
      {error && selected && <div className="error-state" role="alert">{error}</div>}
    </section>
  );
}
