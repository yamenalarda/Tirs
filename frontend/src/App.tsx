import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import ManuscriptWorkspace from "./ManuscriptWorkspace";
import HtrWorkspace from "./HtrWorkspace";
import DictionaryImportWorkspace from "./DictionaryImportWorkspace";

type Language = "en" | "ar";
type Tab = "sources" | "pages" | "dictionary" | "bibliography" | "htr";
type Source = { id: number; institution: string; collection_name?: string | null; shelfmark?: string | null; title: string; catalog_uri?: string | null; bibliographic_citation?: string | null };
type Page = { id: number; source_id: number; page_label: string; media_type: string; width_px?: number | null; height_px?: number | null; license_id: number; storage_backend?: string };
type Line = { id: number; page_id: number; line_number: number; baseline: number[][]; polygon: number[][] };
type Transcription = { line_id: number; line_number: number; revision_id: number; revision_number: number; text_syriac: string; transliteration_ar?: string | null; transliteration_latn?: string | null; origin: string };
type Sense = { id?: number; sense_number: number; gloss: string; gloss_language: string; definition?: string | null; evidence_note?: string | null; license_id?: number; license_status?: string; allows_display?: boolean };
type Entry = { id: number; lemma: string; normalized_lemma: string; language_code: string; dialect_code?: string; grammatical_note?: string | null; source_title: string; bibliographic_citation: string; source_uri?: string | null; senses?: Sense[]; submitted_by?: number; entry_license_status?: string; entry_allows_display?: boolean; source_license_status?: string; source_allows_display?: boolean };
type RightsRecord = { id: number; license_code: string; name: string; rights_holder?: string | null; license_uri?: string | null; review_status: string; allows_display: boolean; allows_download: boolean; allows_redistribution: boolean; allows_training: boolean };
type DictionarySource = { id: number; title: string; bibliographic_citation?: string; source_uri?: string | null; language_scope: string; source_type: string; license_id: number; license_name?: string; license_status?: string; allows_display?: boolean };
type EligibleLicense = { id: number; license_code: string; name: string; attribution_required: boolean };
type BibliographyItem = { id: number; title: string; creators: string; publisher: string; publication_date?: string | null; doi?: string | null; source_uri: string; license_name: string; license_uri: string; attribution_required: boolean; notes?: string | null };
type AuthUser = { id: number; email: string; role: "researcher" | "expert" | "admin" };
type AdminUser = { id: number; email: string; role: string; account_status: string; created_at: string };
type AuditEvent = { id: number; event_type: string; actor_user_id?: number | null; target_user_id?: number | null; details: Record<string, unknown>; created_at: string };

const copy = {
  en: {
    eyebrow: "DIGITAL SCHOLARSHIP · CHRISTIAN PALESTINIAN ARAMAIC",
    title: "Tirs",
    subtitle: "A research workspace for preserving, reading, and studying Christian Palestinian Aramaic heritage.",
    sources: "Archives & sources", pages: "Manuscript pages", dictionary: "Dictionary", bibliography: "Bibliography", htr: "HTR workspace",
    sourcesIntro: "Archival catalogue metadata currently available in the research database.",
    pagesIntro: "Only manuscript pages with verified permission for public display appear here.",
    dictionaryIntro: "Search licensed lexicon entries. Results are shown only when both the entry and its source permit display.",
    bibliographyIntro: "Open-access research on Christian Palestinian Aramaic, with license and attribution details.",
    loading: "Loading records…", empty: "No records are available yet.", error: "The research API could not be reached.",
    search: "Search Syriac lemma", searchButton: "Search", searchExact: "Exact", searchPrefix: "Starts with", searchContains: "Contains", institution: "Institution", collection: "Collection",
    shelfmark: "Shelfmark", catalog: "Catalogue", open: "View page details", back: "Back to pages",
    lines: "Lines", reviewedText: "Reviewed transcription", noText: "No expert-reviewed transcription is available for this page.",
    noLines: "No line geometry is available for this page.", noEntries: "No licensed entries match this search.",
    line: "Line", source: "Source", gloss: "Gloss", language: "Language", citation: "Citation",
    dimensions: "Dimensions", license: "License record", researchNote: "Research integrity",
    integrity: "Unreviewed readings, restricted images, and unverified dictionary material are not presented as scholarly evidence.",
    footer: "Tirs · Research platform · Manuscript images are served only when the page license explicitly permits display.",
    account: "Research account", signIn: "Sign in", register: "Request researcher access", email: "Email address", password: "Password (12 characters minimum)", signOut: "Sign out", signedInAs: "Signed in as", pending: "Your account request was received. An administrator must approve it before you can sign in.", authError: "Authentication request failed.", adminTools: "Administration", accounts: "Accounts", audit: "Audit history", invite: "Invite expert or administrator", inviteEmail: "Invitee email", inviteExpert: "Expert", inviteAdmin: "Administrator", sendInvite: "Create invitation", invitationToken: "Single-use invitation token", activate: "Activate", suspend: "Suspend", noAccounts: "No accounts found.", rights: "Rights & dictionary setup", rightsIntro: "Register rights evidence and dictionary sources. New records grant no permissions until reviewed.", newLicense: "Register rights record", licenseCode: "License code", licenseName: "License name", rightsHolder: "Rights holder", licenseUrl: "License / terms URL", create: "Create record", pendingRights: "Pending rights review", verifyDisplay: "Verify display permission", reject: "Reject", reviewNote: "Review note", newSource: "Register dictionary source", sourceTitle: "Source title",  sourceUrl: "Source URL", languageScope: "Language scope (use CPA only when explicitly supported)", sourceType: "Source type",  expertWorkspace: "Expert dictionary workspace", submitEntry: "Submit CPA entry for review", lemma: "Lemma (Syriac)", normalizedLemma: "Normalized lemma", languageCode: "Language code", grammaticalNote: "Grammatical note",  glossLanguage: "Gloss language", definition: "Definition", evidenceNote: "Evidence note / page reference", entryLicense: "Entry text rights", senseLicense: "Meaning rights", pendingReview: "Pending expert review", approve: "Approve", noPending: "No entries are waiting for review.", ownEntry: "You submitted this entry; independent review is required.", sourceRights: "Source rights", entryRights: "Entry rights", senseRights: "Sense rights", reviewedSenses: "Reviewed senses", noEligible: "No verified display license is available yet.",
  },
  ar: {
    eyebrow: "بحث رقمي · الآرامية الفلسطينية المسيحية",
    title: "طِرْس",
    subtitle: "مساحة بحثية لصون التراث الآرامي الفلسطيني المسيحي وقراءته ودراسته.",
    sources: "الأرشيف والمصادر", pages: "صفحات المخطوطات", dictionary: "القاموس", bibliography: "المراجع العلمية", htr: "مساحة HTR",
    sourcesIntro: "بيانات الفهارس الأرشيفية المتاحة حالياً في قاعدة البيانات البحثية.",
    pagesIntro: "تظهر هنا فقط صفحات المخطوطات التي تم التحقق من امتلاكها إذن العرض العام.",
    dictionaryIntro: "ابحث في مداخل القاموس المرخصة. لا تظهر النتائج إلا إذا سمح ترخيص المدخل ومصدره بالعرض.",
    bibliographyIntro: "مراجع وأبحاث مفتوحة الوصول حول الآرامية الفلسطينية المسيحية، مع تفاصيل الترخيص والإسناد العلمي.",
    loading: "جارٍ تحميل السجلات…", empty: "لا توجد سجلات متاحة حالياً.", error: "تعذر الاتصال بواجهة البحث.",
    search: "ابحث عن مدخل سرياني", searchButton: "بحث", searchExact: "مطابقة تامة", searchPrefix: "يبدأ بـ", searchContains: "يحتوي على", institution: "المؤسسة", collection: "المجموعة",
    shelfmark: "رقم الحفظ", catalog: "الفهرس", open: "عرض تفاصيل الصفحة", back: "العودة للصفحات",
    lines: "الأسطر", reviewedText: "النص المحقق", noText: "لا توجد قراءة راجعها خبير لهذه الصفحة بعد.",
    noLines: "لا تتوفر هندسة للأسطر في هذه الصفحة.", noEntries: "لا توجد مداخل مرخصة تطابق البحث.",
    line: "السطر", source: "المصدر", gloss: "المعنى", language: "اللغة", citation: "الإحالة",
    dimensions: "الأبعاد", license: "سجل الترخيص", researchNote: "النزاهة البحثية",
    integrity: "لا نعرض القراءات غير المراجعة أو الصور المقيدة أو المواد المعجمية غير الموثقة بوصفها أدلة علمية.",
    footer: "طِرْس · منصة بحثية · لا تُعرض صور المخطوطات إلا عند وجود إذن عرض صريح في ترخيص الصفحة.",
    account: "حساب الباحث", signIn: "تسجيل الدخول", register: "طلب حساب باحث", email: "البريد الإلكتروني", password: "كلمة المرور (12 حرفاً على الأقل)", signOut: "تسجيل الخروج", signedInAs: "تم تسجيل الدخول باسم", pending: "وصل طلب الحساب. يجب أن يوافق عليه المسؤول قبل أن تتمكن من تسجيل الدخول.", authError: "تعذر إتمام طلب المصادقة.", adminTools: "الإدارة", accounts: "الحسابات", audit: "سجل التدقيق", invite: "دعوة خبير أو مدير", inviteEmail: "بريد المدعو", inviteExpert: "خبير", inviteAdmin: "مدير", sendInvite: "إنشاء دعوة", invitationToken: "رمز دعوة لمرة واحدة", activate: "تفعيل", suspend: "تعليق", noAccounts: "لا توجد حسابات.", rights: "التراخيص وإعداد القاموس", rightsIntro: "سجّل أدلة الحقوق ومصادر القاموس. لا تمنح السجلات الجديدة أي أذونات قبل مراجعتها.", newLicense: "تسجيل سجل حقوق", licenseCode: "رمز الترخيص", licenseName: "اسم الترخيص", rightsHolder: "صاحب الحقوق", licenseUrl: "رابط الترخيص أو الشروط", create: "إنشاء السجل", pendingRights: "سجلات بانتظار مراجعة الحقوق", verifyDisplay: "توثيق إذن العرض", reject: "رفض", reviewNote: "ملاحظة المراجعة", newSource: "تسجيل مصدر معجمي", sourceTitle: "عنوان المصدر",  sourceUrl: "رابط المصدر", languageScope: "نطاق اللغة (استخدم CPA عند وجود سند صريح فقط)", sourceType: "نوع المصدر",  expertWorkspace: "مساحة عمل الخبير المعجمي", submitEntry: "إرسال مدخل CPA للمراجعة", lemma: "المدخل (بالسريانية)", normalizedLemma: "المدخل المعياري", languageCode: "رمز اللغة", grammaticalNote: "ملاحظة نحوية",  glossLanguage: "لغة المعنى", definition: "التعريف", evidenceNote: "ملاحظة الدليل / رقم الصفحة", entryLicense: "حقوق نص المدخل", senseLicense: "حقوق المعنى", pendingReview: "مداخل بانتظار مراجعة الخبير", approve: "موافقة", noPending: "لا توجد مداخل بانتظار المراجعة.", ownEntry: "أنت أرسلت هذا المدخل؛ يجب أن يراجعه خبير آخر.", sourceRights: "حقوق المصدر", entryRights: "حقوق المدخل", senseRights: "حقوق المعنى", reviewedSenses: "المعاني المراجعة", noEligible: "لا يوجد حالياً ترخيص عرض موثّق.",
  },
};

let sessionToken: string | null = null;

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (sessionToken) headers.set("Authorization", `Bearer ${sessionToken}`);
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json() as Promise<T>;
}

export default function App() {
  const [language, setLanguage] = useState<Language>(() => {
    const saved = localStorage.getItem("tirs-language");
    return saved === "en" ? "en" : "ar";
  });
  const [menuOpen, setMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [activeSlide, setActiveSlide] = useState(0);
  const [requestFileName, setRequestFileName] = useState("");
  const [tab, setTab] = useState<Tab>("sources");
  const [sources, setSources] = useState<Source[]>([]);
  const [pages, setPages] = useState<Page[]>([]);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [bibliography, setBibliography] = useState<BibliographyItem[]>([]);
  const [selectedPage, setSelectedPage] = useState<Page | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [transcriptions, setTranscriptions] = useState<Transcription[]>([]);
  const [query, setQuery] = useState("");
  const [searchMode, setSearchMode] = useState<"exact" | "prefix" | "contains">("contains");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authMessage, setAuthMessage] = useState("");
  const [authError, setAuthError] = useState("");
  const [adminUsers, setAdminUsers] = useState<AdminUser[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"expert" | "admin">("expert");
  const [invitationToken, setInvitationToken] = useState("");
  const [rightsRecords, setRightsRecords] = useState<RightsRecord[]>([]);
  const [dictionarySources, setDictionarySources] = useState<DictionarySource[]>([]);
  const [eligibleLicenses, setEligibleLicenses] = useState<EligibleLicense[]>([]);
  const [pendingEntries, setPendingEntries] = useState<Entry[]>([]);
  const [licenseForm, setLicenseForm] = useState({ license_code: "", name: "", rights_holder: "", license_uri: "", terms_note: "" });
  const [sourceForm, setSourceForm] = useState({ title: "", bibliographic_citation: "", source_uri: "", license_id: "", language_scope: "unknown", source_type: "bibliographic" });
  const [entryForm, setEntryForm] = useState({ source_id: "", license_id: "", sense_license_id: "", lemma: "", normalized_lemma: "", language_code: "syc", grammatical_note: "", gloss: "", gloss_language: "en", definition: "", evidence_note: "" });
  const [workflowMessage, setWorkflowMessage] = useState("");
  const t = copy[language];
  const direction = language === "ar" ? "rtl" : "ltr";

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 72);
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape") setMenuOpen(false); };
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("keydown", onKeyDown);
    onScroll();
    return () => { window.removeEventListener("scroll", onScroll); window.removeEventListener("keydown", onKeyDown); };
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setActiveSlide((current) => (current + 1) % 3), 7000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    localStorage.setItem("tirs-language", language);
    document.documentElement.lang = language;
    document.documentElement.dir = direction;
  }, [language, direction]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const request = tab === "sources"
      ? api<Source[]>("/api/v1/sources").then((data) => active && setSources(data))
      : tab === "bibliography"
        ? api<BibliographyItem[]>("/api/v1/bibliography").then((data) => active && setBibliography(data))
      : tab === "pages"
        ? Promise.all([
            api<Page[]>("/api/v1/manuscript-pages"),
            api<Source[]>("/api/v1/sources"),
          ]).then(([pageData, sourceData]) => {
            if (active) { setPages(pageData); setSources(sourceData); }
          })
        : Promise.resolve();
    request.catch(() => active && setError(t.error)).finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [tab, t.error]);

  useEffect(() => {
    if (!selectedPage) return;
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      api<Line[]>(`/api/v1/manuscript-pages/${selectedPage.id}/lines`),
      api<Transcription[]>(`/api/v1/manuscript-pages/${selectedPage.id}/transcriptions`),
    ]).then(([lineData, textData]) => {
      if (active) { setLines(lineData); setTranscriptions(textData); }
    }).catch(() => active && setError(t.error)).finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [selectedPage, t.error]);

  const sourceById = useMemo(() => new Map(sources.map((source) => [source.id, source])), [sources]);

  async function refreshAdminData() {
    const [users, events] = await Promise.all([
      api<AdminUser[]>("/api/v1/admin/users"),
      api<AuditEvent[]>("/api/v1/admin/audit-events"),
    ]);
    setAdminUsers(users); setAuditEvents(events);
  }

  useEffect(() => {
    if (authUser?.role !== "admin") return;
    refreshAdminData().catch(() => setAuthError(t.authError));
  }, [authUser, t.authError]);

  async function refreshDictionaryWorkflow() {
    const isAdmin = authUser?.role === "admin";
    const [sourcesData, licensesData, entriesData, rightsData] = await Promise.all([
      api<DictionarySource[]>(isAdmin ? "/api/v1/admin/dictionary/sources" : "/api/v1/expert/dictionary/sources"),
      api<EligibleLicense[]>("/api/v1/dictionary/licenses/eligible"),
      api<Entry[]>("/api/v1/expert/dictionary/entries"),
      isAdmin ? api<RightsRecord[]>("/api/v1/admin/licenses") : Promise.resolve([] as RightsRecord[]),
    ]);
    setDictionarySources(sourcesData); setEligibleLicenses(licensesData);
    setPendingEntries(entriesData); setRightsRecords(rightsData);
  }

  useEffect(() => {
    if (authUser?.role !== "admin" && authUser?.role !== "expert") return;
    refreshDictionaryWorkflow().catch(() => setWorkflowMessage(t.authError));
  }, [authUser, t.authError]);

  async function createRightsRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setWorkflowMessage("");
    try {
      await api("/api/v1/admin/licenses", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(licenseForm) });
      setLicenseForm({ license_code: "", name: "", rights_holder: "", license_uri: "", terms_note: "" });
      setWorkflowMessage(t.create); await refreshDictionaryWorkflow();
    } catch (cause) { setWorkflowMessage(cause instanceof Error ? cause.message : t.authError); }
  }

  async function decideRights(licenseId: number, decision: "verify" | "reject") {
    const note = window.prompt(t.reviewNote, decision === "verify" ? "Rights evidence checked; display permitted." : "Rights could not be verified.");
    if (!note || note.trim().length < 5) return;
    try {
      await api(`/api/v1/admin/licenses/${licenseId}/review`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ decision, allows_display: decision === "verify", allows_download: false, allows_redistribution: false, allows_training: false, attribution_required: true, reviewed_note: note.trim() }) });
      await refreshDictionaryWorkflow();
    } catch (cause) { setWorkflowMessage(cause instanceof Error ? cause.message : t.authError); }
  }

  async function createDictionarySource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await api("/api/v1/admin/dictionary/sources", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...sourceForm, license_id: Number(sourceForm.license_id) }) });
      setSourceForm({ title: "", bibliographic_citation: "", source_uri: "", license_id: "", language_scope: "unknown", source_type: "bibliographic" });
      await refreshDictionaryWorkflow();
    } catch (cause) { setWorkflowMessage(cause instanceof Error ? cause.message : t.authError); }
  }

  async function submitCpaEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await api("/api/v1/expert/dictionary/entries", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        source_id: Number(entryForm.source_id), license_id: Number(entryForm.license_id),
        lemma: entryForm.lemma, normalized_lemma: entryForm.normalized_lemma,
        language_code: entryForm.language_code, dialect_code: "CPA",
        grammatical_note: entryForm.grammatical_note || null,
        senses: [{ sense_number: 1, gloss: entryForm.gloss, gloss_language: entryForm.gloss_language, definition: entryForm.definition || null, evidence_note: entryForm.evidence_note || null, license_id: Number(entryForm.sense_license_id) }],
      }) });
      setEntryForm({ source_id: "", license_id: "", sense_license_id: "", lemma: "", normalized_lemma: "", language_code: "syc", grammatical_note: "", gloss: "", gloss_language: language, definition: "", evidence_note: "" });
      setWorkflowMessage(t.pendingReview); await refreshDictionaryWorkflow();
    } catch (cause) { setWorkflowMessage(cause instanceof Error ? cause.message : t.authError); }
  }

  async function decideEntry(entryId: number, decision: "approve" | "reject") {
    try {
      await api(`/api/v1/expert/dictionary/entries/${entryId}/review?decision=${decision}`, { method: "POST" });
      await refreshDictionaryWorkflow();
    } catch (cause) { setWorkflowMessage(cause instanceof Error ? cause.message : t.authError); }
  }

  async function changeAccountStatus(userId: number, accountStatus: "active" | "suspended") {
    setAuthError("");
    try {
      await api<AdminUser>(`/api/v1/admin/users/${userId}/status`, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ account_status: accountStatus }),
      });
      await refreshAdminData();
    } catch (cause) { setAuthError(cause instanceof Error ? cause.message : t.authError); }
  }

  async function submitInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setAuthError(""); setInvitationToken("");
    try {
      const result = await api<{ invitation_token: string }>("/api/v1/admin/invitations", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: inviteEmail, role: inviteRole, expires_in_hours: 72 }),
      });
      setInvitationToken(result.invitation_token); setInviteEmail(""); await refreshAdminData();
    } catch (cause) { setAuthError(cause instanceof Error ? cause.message : t.authError); }
  }

  async function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAuthError(""); setAuthMessage("");
    try {
      const response = await fetch(`/api/v1/auth/${authMode === "login" ? "login" : "register"}`, {
        method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ email: authEmail, password: authPassword }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? t.authError);
      setAuthPassword("");
      if (authMode === "register") { setAuthMessage(t.pending); }
      else { sessionToken = data.access_token; setAuthUser(data.user as AuthUser); setAuthMessage(""); }
    } catch (cause) { setAuthError(cause instanceof Error ? cause.message : t.authError); }
  }

  async function signOut() {
    try { await api<void>("/api/v1/auth/logout", { method: "POST" }); } catch { /* Clear the local session even if the server is unavailable. */ }
    sessionToken = null; setAuthUser(null); setAuthMessage(""); setTab("sources"); setSelectedPage(null);
  }

  async function searchDictionary(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try { setEntries(await api<Entry[]>(`/api/v1/dictionary/entries?q=${encodeURIComponent(query.trim())}&match=${searchMode}`)); }
    catch { setError(t.error); }
    finally { setLoading(false); }
  }

  const tabs: { id: Tab; label: string }[] = [
    { id: "sources", label: t.sources }, { id: "pages", label: t.pages }, { id: "dictionary", label: t.dictionary }, { id: "bibliography", label: t.bibliography },
  ];
  if (authUser?.role === "expert" || authUser?.role === "admin") {
    tabs.push({ id: "htr", label: t.htr });
  }

  return (
    <div className="app-shell" dir={direction}>
      <header className={scrolled ? "site-header is-scrolled" : "site-header"}>
        <div className="header-frame">
          <div className="header-identity">
            <a className="brand" href="#home" aria-label="Tirs — الصفحة الرئيسية" onClick={() => { setSelectedPage(null); setTab("sources"); }}>
              <img className="brand-mark" src="/tirs-logo.svg" alt="TIRS" />
            </a>
            <nav className="primary-nav" aria-label="القائمة الرئيسية">
            <button className="icon-nav" type="button" aria-label="فتح القائمة" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)}><span className="menu-glyph"><i></i><i></i></span></button>
            <button className="icon-nav search-nav" type="button" aria-label="البحث في القاموس" onClick={() => { setTab("dictionary"); setSelectedPage(null); document.getElementById("research-workspace")?.scrollIntoView({behavior:"smooth"}); }}><span className="search-glyph"></span></button>
              <a href="#services">الخدمات</a><a href="#manuscripts">المخطوطات</a><a href="#about">من نحن</a><a href="#contact">تواصل معنا</a>
            </nav>
          </div>
          <button className="request-cta" type="button" onClick={() => document.getElementById("translation-request")?.scrollIntoView({behavior:"smooth"})}>اطلب ترجمة</button>
        </div>
      </header>
      {menuOpen && <div className="menu-overlay" role="dialog" aria-modal="true" aria-label="القائمة الكاملة">
        <button className="menu-close" type="button" onClick={() => setMenuOpen(false)} aria-label="إغلاق القائمة">×</button>
        <div className="menu-overlay-inner">
          <span className="menu-kicker">TIRS · أرشيف اللغة والذاكرة</span>
          <a onClick={() => setMenuOpen(false)} href="#services">الخدمات</a>
          <a onClick={() => setMenuOpen(false)} href="#manuscripts">المخطوطات</a>
          <a onClick={() => setMenuOpen(false)} href="#about">من نحن</a>
          <a onClick={() => setMenuOpen(false)} href="#contact">تواصل معنا</a>
          <div className="menu-secondary"><a href="#faq" onClick={() => setMenuOpen(false)}>الأسئلة الشائعة</a><a href="#privacy" onClick={() => setMenuOpen(false)}>سياسة الخصوصية</a><label>اللغة <select value={language} onChange={(event) => setLanguage(event.target.value as Language)}><option value="ar">العربية</option><option value="en">English</option></select></label></div>
        </div>
      </div>}

      <main id="home">
        <section className="hero hero-museum" aria-label="مقدمة طِرس">
          <div className="hero-slides">
            <img className={activeSlide===0?"hero-slide active":"hero-slide"} src="https://upload.wikimedia.org/wikipedia/commons/f/fd/4q246-manuscript.jpg" alt="مخطوطة قمران 4Q246" />
            <img className={activeSlide===1?"hero-slide active":"hero-slide"} src="https://upload.wikimedia.org/wikipedia/commons/2/27/Papyrus_Berlin_13488_%28plate_A%29_%28recto%29.jpg" alt="بردية آرامية من إلفنتين محفوظة في مجموعة برلين" />
            <img className={activeSlide===2?"hero-slide active":"hero-slide"} src="https://upload.wikimedia.org/wikipedia/commons/8/80/RabulaGospelsFolio09vMatthewJohn.jpg" alt="صفحة من إنجيل رابولا" />
            <div className="hero-image-overlay"></div>
          </div>
          <div className="hero-copy">
            <div className="hero-arch">
              <span className="hero-tag">أرشيف · لغة · ذاكرة</span>
              <h1>نُحيي الكلمة<br/>الآرامية</h1>
              <p>نقترب من النصوص القديمة بعناية علمية، لنقرأها ونحفظ أثرها ونفتح أبوابها للبحث.</p>
              <a className="hero-discover" href="#services">اكتشف طِرس <span>←</span></a>
            </div>
          </div>
          <div className="hero-progress" aria-label="صور الواجهة">
            {[0,1,2].map((index)=><button key={index} type="button" aria-label={`الصورة ${index+1}`} aria-pressed={activeSlide===index} onClick={()=>setActiveSlide(index)}><span className={activeSlide===index?"progress-fill active":"progress-fill"}></span></button>)}
          </div>
          <div className="hero-caption"><span>مخطوطات من الذاكرة السامية</span><span>01 — 03</span></div>
        </section>
        <section className="intro-band" id="services">
          <p className="section-overline">ما الذي نقدّمه</p><h2>خدمة النصّ،<br/>واحترام أصله.</h2>
          <div className="intro-copy"><p>مساحة متخصصة للتعامل مع النصوص الآرامية والسريانية: قراءة دقيقة، نقل أمين، وترجمة تراعي السياق التاريخي واللغوي.</p><a href="#translation-request">ابدأ بطلب ترجمة <span>←</span></a></div>
        </section>
        <section className="services-grid">
          <article><span>01</span><h3>قراءة المخطوطات</h3><p>مراجعة النصوص المكتوبة وفحص وضوحها وسياقها قبل اعتماد القراءة.</p></article>
          <article><span>02</span><h3>النقل والتحرير</h3><p>نقل النص إلى صيغة قابلة للدراسة مع الحفاظ على خصائصه الأصلية.</p></article>
          <article><span>03</span><h3>الترجمة والدراسة</h3><p>ترجمة موثقة تراعي الفروق اللغوية والتاريخية، دون ملء الفجوات بالتخمين.</p></article>
        </section>
        <section className="process-section">
          <div><p className="section-overline">من النص إلى المعنى</p><h2>خطوات العمل</h2></div>
          <div className="process-steps"><article><span>01</span><h3>استلام المادة</h3><p>تقديم صورة النص أو بيانات المخطوطة.</p></article><article><span>02</span><h3>الفحص والقراءة</h3><p>تحديد اللغة وحالة النص ومواضع عدم اليقين.</p></article><article><span>03</span><h3>الترجمة والمراجعة</h3><p>إعداد مسودة ومراجعتها لغوياً وسياقياً.</p></article><article><span>04</span><h3>التسليم</h3><p>تسليم النص مع الملاحظات والإحالات المتاحة.</p></article></div>
        </section>
        <section className="manuscript-showcase" id="manuscripts">
          <div className="showcase-image"><img src="https://upload.wikimedia.org/wikipedia/commons/7/7c/Rabbula_Gospel_page.jpg" alt="صفحة مصورة من إنجيل رابولا" /><span>مخطوط تاريخي · القرن السادس</span></div>
          <div className="showcase-copy"><p className="section-overline">من الذاكرة المكتوبة</p><h2>كل صفحة<br/>تحمل أثراً.</h2><p>نعرض هنا مثالاً بصرياً لمخطوطة تاريخية. لم نضف نصاً آرامياً أو ترجمة غير موثقة؛ ستُستبدل هذه المساحة بعينات موثقة عند توفرها.</p><div className="sample-placeholder"><span>موضع النص الأصلي</span><span>موضع الترجمة</span><small>نموذج توضيحي — لا يتضمن قراءة أو ترجمة فعلية</small></div></div>
        </section>
        <section className="about-section" id="about"><p className="section-overline">عن طِرس</p><h2>بحثٌ يصون الأثر،<br/>ولا يتجاوز الدليل.</h2><p>طِرس منصة بحثية للآرامية الفلسطينية المسيحية، تجمع بين فهرسة المصادر وصفحات المخطوطات والقاموس والمراجع العلمية ومساحات عمل الباحثين والخبراء.</p><a href="#research-workspace">تصفّح الأرشيف البحثي <span>←</span></a></section>
        <section className="translation-request" id="translation-request">
          <div><p className="section-overline">ابدأ من هنا</p><h2>لديك نصّ<br/>يستحق القراءة؟</h2><p>أرفق صورة واضحة للنص لتهيئة طلب الترجمة. رفع الملفات والإرسال الفعلي سيُفعّلان عند ربط خدمة الطلبات.</p></div>
          <div className="request-upload"><label htmlFor="request-manuscript">صورة النص أو المخطوطة</label><input id="request-manuscript" type="file" accept="image/*,.pdf" onChange={(event)=>setRequestFileName(event.target.files?.[0]?.name ?? "")}/>{requestFileName && <p className="selected-file">الملف المختار: {requestFileName}</p>}<button type="button" disabled>إرسال الطلب — غير متاح حالياً</button><small>يمكنك اختيار ملف للمعاينة فقط؛ لن يُرفع إلى الخادم.</small></div>
        </section>
        <section className="contact-section" id="contact"><p className="section-overline">تواصل معنا</p><h2>للبحث، والتعاون، والاستفسار.</h2><button type="button" onClick={() => document.getElementById("account-panel")?.scrollIntoView({behavior:"smooth"})}>حساب الباحث</button></section>

        <section className="account-panel" id="account-panel" aria-label={t.account}>
          <div className="account-heading"><strong>{t.account}</strong>{authUser && <span>{t.signedInAs}: {authUser.email} · {authUser.role}</span>}</div>
          {authUser ? <button className="account-action" onClick={signOut}>{t.signOut}</button> : <form className="account-form" onSubmit={submitAuth}>
            <input type="email" autoComplete="email" required value={authEmail} onChange={(event) => setAuthEmail(event.target.value)} placeholder={t.email} aria-label={t.email} />
            <input type="password" autoComplete={authMode === "login" ? "current-password" : "new-password"} minLength={authMode === "login" ? 1 : 12} maxLength={256} required value={authPassword} onChange={(event) => setAuthPassword(event.target.value)} placeholder={t.password} aria-label={t.password} />
            <button type="submit">{authMode === "login" ? t.signIn : t.register}</button>
            <button type="button" className="account-mode" onClick={() => { setAuthMode(authMode === "login" ? "register" : "login"); setAuthError(""); setAuthMessage(""); }}>{authMode === "login" ? t.register : t.signIn}</button>
          </form>}
          {authMessage && <p className="account-message" role="status">{authMessage}</p>}
          {authError && <p className="account-error" role="alert">{authError}</p>}
        </section>

        {authUser && <ManuscriptWorkspace token={sessionToken} language={language} />}

        {authUser?.role === "admin" && <section className="admin-panel" aria-label={t.adminTools}>
          <div className="section-heading"><div><p className="section-kicker">TIRS · ACCESS CONTROL</p><h2>{t.adminTools}</h2></div></div>
          <div className="admin-invite">
            <h3>{t.invite}</h3>
            <form className="account-form" onSubmit={submitInvitation}>
              <input type="email" required value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} placeholder={t.inviteEmail} aria-label={t.inviteEmail} />
              <select value={inviteRole} onChange={(event) => setInviteRole(event.target.value as "expert" | "admin")} aria-label={t.invite}>
                <option value="expert">{t.inviteExpert}</option><option value="admin">{t.inviteAdmin}</option>
              </select>
              <button type="submit">{t.sendInvite}</button>
            </form>
            {invitationToken && <div className="invitation-token"><strong>{t.invitationToken}</strong><code>{invitationToken}</code><button type="button" onClick={() => navigator.clipboard.writeText(invitationToken)}>Copy</button></div>}
          </div>
          <div className="admin-columns">
            <section><h3>{t.accounts}</h3>{adminUsers.length ? <div className="admin-list">{adminUsers.map((user) => <article className="admin-row" key={user.id}>
              <div><strong>{user.email}</strong><span>{user.role} · {user.account_status}</span></div>
              {user.account_status === "pending" ? <button onClick={() => changeAccountStatus(user.id, "active")}>{t.activate}</button> : user.account_status === "active" && user.role !== "admin" ? <button className="secondary-action" onClick={() => changeAccountStatus(user.id, "suspended")}>{t.suspend}</button> : null}
            </article>)}</div> : <p className="muted">{t.noAccounts}</p>}</section>
            <section><h3>{t.audit}</h3><div className="admin-list">{auditEvents.map((event) => <article className="audit-row" key={event.id}><strong>{event.event_type}</strong><span>{new Date(event.created_at).toLocaleString()} · actor #{event.actor_user_id ?? "system"}</span></article>)}</div></section>
          </div>
        </section>}

        {(authUser?.role === "admin" || authUser?.role === "expert") && <section className="admin-panel dictionary-workflow">
          <div className="section-heading"><div><p className="section-kicker">M3 · CPA LEXICON</p><h2>{authUser.role === "admin" ? t.rights : t.expertWorkspace}</h2></div></div>
          {workflowMessage && <p className="account-message" role="status">{workflowMessage}</p>}
          {authUser.role === "admin" && <>
            <p className="section-description">{t.rightsIntro}</p>
            <DictionaryImportWorkspace token={sessionToken} language={language} sources={dictionarySources} licenses={eligibleLicenses} onImported={refreshDictionaryWorkflow} />
            <div className="admin-columns">
              <section><h3>{t.newLicense}</h3><form className="workflow-form" onSubmit={createRightsRecord}>
                <input required value={licenseForm.license_code} placeholder={t.licenseCode} onChange={e=>setLicenseForm({...licenseForm,license_code:e.target.value})}/>
                <input required value={licenseForm.name} placeholder={t.licenseName} onChange={e=>setLicenseForm({...licenseForm,name:e.target.value})}/>
                <input value={licenseForm.rights_holder} placeholder={t.rightsHolder} onChange={e=>setLicenseForm({...licenseForm,rights_holder:e.target.value})}/>
                <input type="url" value={licenseForm.license_uri} placeholder={t.licenseUrl} onChange={e=>setLicenseForm({...licenseForm,license_uri:e.target.value})}/>
                <textarea required value={licenseForm.terms_note} placeholder={t.reviewNote} onChange={e=>setLicenseForm({...licenseForm,terms_note:e.target.value})}/>
                <button type="submit">{t.create}</button>
              </form></section>
              <section><h3>{t.pendingRights}</h3><div className="admin-list">{rightsRecords.filter(r=>r.review_status==="pending").map(r=><article className="admin-row" key={r.id}>
                <div><strong>{r.name} · {r.license_code}</strong><span>{r.rights_holder || "—"} · #{r.id}</span></div>
                <div className="workflow-actions"><button onClick={()=>decideRights(r.id,"verify")}>{t.verifyDisplay}</button><button className="secondary-action" onClick={()=>decideRights(r.id,"reject")}>{t.reject}</button></div>
              </article>)}</div></section>
            </div>
            <section className="source-registration"><h3>{t.newSource}</h3><form className="workflow-form workflow-grid" onSubmit={createDictionarySource}>
              <input required value={sourceForm.title} placeholder={t.sourceTitle} onChange={e=>setSourceForm({...sourceForm,title:e.target.value})}/>
              <input required value={sourceForm.bibliographic_citation} placeholder={t.citation} onChange={e=>setSourceForm({...sourceForm,bibliographic_citation:e.target.value})}/>
              <input type="url" value={sourceForm.source_uri} placeholder={t.sourceUrl} onChange={e=>setSourceForm({...sourceForm,source_uri:e.target.value})}/>
              <select required value={sourceForm.license_id} onChange={e=>setSourceForm({...sourceForm,license_id:e.target.value})}><option value="">{t.license}</option>{rightsRecords.map(r=><option key={r.id} value={r.id}>{r.name} · {r.review_status}</option>)}</select>
              <input value={sourceForm.language_scope} placeholder={t.languageScope} onChange={e=>setSourceForm({...sourceForm,language_scope:e.target.value})}/>
              <input value={sourceForm.source_type} placeholder={t.sourceType} onChange={e=>setSourceForm({...sourceForm,source_type:e.target.value})}/>
              <button type="submit">{t.create}</button>
            </form></section>
          </>}
          {(authUser.role === "expert" || authUser.role === "admin") && <>
            <section className="source-registration"><h3>{t.submitEntry}</h3>
              <form className="workflow-form workflow-grid" onSubmit={submitCpaEntry}>
                <input required value={entryForm.lemma} placeholder={t.lemma} onChange={e=>setEntryForm({...entryForm,lemma:e.target.value})}/>
                <input required value={entryForm.normalized_lemma} placeholder={t.normalizedLemma} onChange={e=>setEntryForm({...entryForm,normalized_lemma:e.target.value})}/>
                <input required value={entryForm.language_code} placeholder={t.languageCode} onChange={e=>setEntryForm({...entryForm,language_code:e.target.value})}/>
                <select required value={entryForm.source_id} onChange={e=>setEntryForm({...entryForm,source_id:e.target.value})}><option value="">{t.source}</option>{dictionarySources.map(s=><option key={s.id} value={s.id}>{s.title} · {s.language_scope}</option>)}</select>
                <select required value={entryForm.license_id} onChange={e=>setEntryForm({...entryForm,license_id:e.target.value})}><option value="">{t.entryLicense}</option>{eligibleLicenses.map(l=><option key={l.id} value={l.id}>{l.name} · #{l.id}</option>)}</select>\n                <select required value={entryForm.sense_license_id} onChange={e=>setEntryForm({...entryForm,sense_license_id:e.target.value})}><option value="">{t.senseLicense}</option>{eligibleLicenses.map(l=><option key={l.id} value={l.id}>{l.name} · #{l.id}</option>)}</select>
                <input required value={entryForm.gloss} placeholder={t.gloss} onChange={e=>setEntryForm({...entryForm,gloss:e.target.value})}/>
                <input required value={entryForm.gloss_language} placeholder={t.glossLanguage} onChange={e=>setEntryForm({...entryForm,gloss_language:e.target.value})}/>
                <input value={entryForm.grammatical_note} placeholder={t.grammaticalNote} onChange={e=>setEntryForm({...entryForm,grammatical_note:e.target.value})}/>
                <textarea value={entryForm.definition} placeholder={t.definition} onChange={e=>setEntryForm({...entryForm,definition:e.target.value})}/>
                <textarea value={entryForm.evidence_note} placeholder={t.evidenceNote} onChange={e=>setEntryForm({...entryForm,evidence_note:e.target.value})}/>
                <button type="submit" disabled={!dictionarySources.some(s=>s.id===Number(entryForm.source_id)&&s.language_scope.toUpperCase().includes("CPA")) || !eligibleLicenses.some(l=>l.id===Number(entryForm.license_id))}>{t.submitEntry}</button>
              </form>
              {eligibleLicenses.length===0 && <p className="muted">{t.noEligible}</p>}
            </section>
            <section className="source-registration"><h3>{t.pendingReview}</h3>
              <div className="admin-list">{pendingEntries.length ? pendingEntries.map(entry=><article className="review-entry" key={entry.id}>
                <div className="dictionary-head"><h3 lang="syc" dir="rtl">{entry.lemma}</h3><span>CPA · #{entry.id}</span></div>
                <p>{entry.senses?.map(s=>s.gloss).join(" · ")}</p><p className="record-meta">{t.source}: {entry.source_title} · {entry.bibliographic_citation}</p>
                <p className="record-meta">{t.entryRights}: {entry.entry_license_status} / {String(entry.entry_allows_display)} · {t.sourceRights}: {entry.source_license_status} / {String(entry.source_allows_display)} · {t.senseRights}: {entry.senses?.map(s=>s.license_status).join(", ")}</p>
                {entry.submitted_by===authUser.id ? <p className="muted">{t.ownEntry}</p> : <div className="workflow-actions"><button onClick={()=>decideEntry(entry.id,"approve")}>{t.approve}</button><button className="secondary-action" onClick={()=>decideEntry(entry.id,"reject")}>{t.reject}</button></div>}
              </article>) : <p className="muted">{t.noPending}</p>}</div>
            </section>
          </>}
        </section>}
        <section className="workspace" id="research-workspace">
          <nav className="tabs" aria-label="Research sections">
            {tabs.map((item) => <button key={item.id} className={tab === item.id ? "tab active" : "tab"} onClick={() => { setSelectedPage(null); setTab(item.id); }}>{item.label}</button>)}
          </nav>

          {selectedPage ? (
            <section className="content-panel">
              <button className="back-link" onClick={() => setSelectedPage(null)}>← {t.back}</button>
              <div className="section-heading"><div><p className="section-kicker">MANUSCRIPT RECORD · {selectedPage.id}</p><h2>{selectedPage.page_label}</h2></div><span className="verified-tag">DISPLAY RIGHTS VERIFIED</span></div>
              {selectedPage.storage_backend === "local" && <div className="manuscript-image-viewer">
                <img src={"/api/v1/manuscript-pages/" + selectedPage.id + "/image"} alt={selectedPage.page_label} />
              </div>}
              <div className="metadata-strip">
                <div><span>{t.source}</span><strong>{sourceById.get(selectedPage.source_id)?.title ?? `Source #${selectedPage.source_id}`}</strong></div>
                <div><span>{t.dimensions}</span><strong>{selectedPage.width_px && selectedPage.height_px ? `${selectedPage.width_px} × ${selectedPage.height_px}` : "—"}</strong></div>
                <div><span>{t.license}</span><strong>#{selectedPage.license_id}</strong></div>
              </div>
              <h3 className="subheading">{t.lines}</h3>
              {loading ? <p className="muted">{t.loading}</p> : lines.length === 0 ? <p className="empty-state">{t.noLines}</p> : (
                <div className="line-list">{lines.map((line) => {
                  const text = transcriptions.filter((item) => item.line_id === line.id);
                  return <article className="line-card" key={line.id}>
                    <span className="line-number">{line.line_number.toString().padStart(2, "0")}</span>
                    <div className="line-body">
                      {text.length ? text.map((revision) => <div className="transcription" key={revision.revision_id}>
                        <p className="syriac-text" lang="syc" dir="rtl">{revision.text_syriac}</p>
                        {revision.transliteration_ar && <p className="transliteration" dir="rtl">{revision.transliteration_ar}</p>}
                        {revision.transliteration_latn && <p className="transliteration" dir="ltr">{revision.transliteration_latn}</p>}
                      </div>) : <p className="muted">{t.noText}</p>}
                    </div>
                    <span className="reviewed-label">REVIEWED</span>
                  </article>;
                })}</div>
              )}
            </section>
          ) : tab === "htr" && authUser && (authUser.role === "expert" || authUser.role === "admin") ? (
            <HtrWorkspace token={sessionToken} language={language} userRole={authUser.role} />
          ) : (
            <section className="content-panel">
              <div className="section-heading"><div><p className="section-kicker">RESEARCH CATALOGUE</p><h2>{tabs.find((item) => item.id === tab)?.label}</h2></div></div>
              <p className="section-description">{tab === "sources" ? t.sourcesIntro : tab === "pages" ? t.pagesIntro : tab === "dictionary" ? t.dictionaryIntro : t.bibliographyIntro}</p>

              {tab === "dictionary" && <form className="search-form" onSubmit={searchDictionary}>
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t.search} aria-label={t.search} />
                <select value={searchMode} onChange={(event) => setSearchMode(event.target.value as "exact" | "prefix" | "contains")} aria-label="Search match mode"><option value="contains">{t.searchContains}</option><option value="prefix">{t.searchPrefix}</option><option value="exact">{t.searchExact}</option></select>
                <button type="submit">{t.searchButton}</button>
              </form>}

              {loading && <p className="muted loading-state">{t.loading}</p>}
              {error && <div className="error-state" role="alert">{error}</div>}

              {!loading && !error && tab === "sources" && (sources.length ? <div className="record-grid">{sources.map((source) => <article className="record-card" key={source.id}>
                <span className="record-id">SOURCE · {String(source.id).padStart(4, "0")}</span><h3>{source.title}</h3>
                <p className="record-institution">{source.institution}</p>
                {source.collection_name && <p className="record-meta">{t.collection}: {source.collection_name}</p>}
                {source.shelfmark && <p className="record-meta">{t.shelfmark}: {source.shelfmark}</p>}
                {source.catalog_uri && <a className="text-link" href={source.catalog_uri} target="_blank" rel="noreferrer">{t.catalog} ↗</a>}
              </article>)}</div> : <p className="empty-state">{t.empty}</p>)}

              {!loading && !error && tab === "pages" && (pages.length ? <div className="record-grid">{pages.map((page) => <article className="record-card page-card" key={page.id}>
                <span className="record-id">MANUSCRIPT PAGE · {String(page.id).padStart(4, "0")}</span><h3>{page.page_label}</h3>
                <p className="record-institution">{sourceById.get(page.source_id)?.title ?? `Source #${page.source_id}`}</p>
                <p className="record-meta">{page.media_type} · {page.width_px && page.height_px ? `${page.width_px} × ${page.height_px}` : "—"}</p>
                <button className="text-link-button" onClick={() => setSelectedPage(page)}>{t.open} ↗</button>
              </article>)}</div> : <p className="empty-state">{t.empty}</p>)}

              {!loading && !error && tab === "dictionary" && (entries.length ? <div className="dictionary-list">{entries.map((entry) => <article className="dictionary-card" key={entry.id}>
                <div className="dictionary-head"><h3 lang="syc" dir="rtl">{entry.lemma}</h3><span>{entry.language_code}</span></div>
                {entry.senses?.map(s=><div className="dictionary-sense" key={s.id ?? s.sense_number}><p className="dictionary-gloss">{s.gloss}</p>{s.definition && <p className="record-meta">{s.definition}</p>}</div>)}
                {entry.grammatical_note && <p className="record-meta">{entry.grammatical_note}</p>}
                <p className="record-meta">{t.source}: {entry.source_title}</p><p className="citation">{entry.bibliographic_citation}</p>
              </article>)}</div> : query.trim() ? <p className="empty-state">{t.noEntries}</p> : <p className="empty-state">{t.empty}</p>)}

              {!loading && !error && tab === "bibliography" && (bibliography.length ? <div className="record-grid">{bibliography.map((item) => <article className="record-card" key={item.id}>
                <span className="record-id">OPEN ACCESS · {item.publication_date?.slice(0, 4) ?? "—"}</span>
                <h3>{item.title}</h3>
                <p className="record-institution">{item.creators}</p>
                <p className="record-meta">{item.publisher}</p>
                {item.doi && <p className="record-meta">DOI: {item.doi}</p>}
                <p className="record-meta">License: {item.license_name} · Attribution required</p>
                <a className="text-link" href={item.source_uri} target="_blank" rel="noreferrer">Publisher record ↗</a>
              </article>)}</div> : <p className="empty-state">{t.empty}</p>)}
            </section>
          )}
        </section>

        <aside className="integrity-note"><span className="integrity-icon">✳</span><div><strong>{t.researchNote}</strong><p>{t.integrity}</p></div></aside>
      </main>
      <footer className="museum-footer" id="faq">
        <div className="footer-columns"><div><img src="/tirs-logo.svg" alt="TIRS" /><p>منصة بحثية لصون التراث الآرامي الفلسطيني المسيحي.</p></div><div><h3>روابط الموقع</h3><a href="#services">الخدمات</a><a href="#manuscripts">المخطوطات</a><a href="#about">من نحن</a><a href="#research-workspace">الأرشيف البحثي</a></div><div><h3>التواصل</h3><a href="#contact">تواصل معنا</a><a href="#translation-request">اطلب ترجمة</a><a href="#account-panel">حساب الباحث</a></div><div><h3>المصادر البصرية</h3><a href="https://commons.wikimedia.org/wiki/File:4q246-manuscript.jpg" target="_blank" rel="noreferrer">مخطوطة 4Q246 · Public Domain</a><a href="https://commons.wikimedia.org/wiki/File:Papyrus_Berlin_13488_(plate_A)_(recto).jpg" target="_blank" rel="noreferrer">بردية إلفنتين · Public Domain</a><a href="https://commons.wikimedia.org/wiki/File:RabulaGospelsFolio09vMatthewJohn.jpg" target="_blank" rel="noreferrer">إنجيل رابولا · Public Domain</a></div></div>
        <div className="footer-bottom" id="privacy"><span>© TIRS · منصة بحثية</span><span>CPA · DIGITAL HUMANITIES</span><a href="#home">العودة إلى الأعلى ↑</a></div>
      </footer>
    </div>
  );
}
