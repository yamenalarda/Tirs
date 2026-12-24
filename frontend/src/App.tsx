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
    search: "Search Aramaic lemma", searchButton: "Search", searchExact: "Exact", searchPrefix: "Starts with", searchContains: "Contains", institution: "Institution", collection: "Collection",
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
    search: "ابحث عن مدخل آرامي", searchButton: "بحث", searchExact: "مطابقة تامة", searchPrefix: "يبدأ بـ", searchContains: "يحتوي على", institution: "المؤسسة", collection: "المجموعة",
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

const landingCopy = {"ar":{"nav":["الخدمات","المخطوطات","من نحن","تواصل معنا"],"request":"اطلب ترجمة","login":"حساب الباحث","tag":"ذاكرة اللغة · إرث المخطوطات","title":"نُحيي الكلمة الآرامية","sub":"نقرأ أثرها في المخطوطات، ونصون معناها، ونصل النص بشواهده ومصادره.","services":"من أثر المخطوط إلى وضوح المعنى","serviceIntro":"مسارات بحثية تجمع قراءة النص، ودراسة مفرداته، وتوثيق الشواهد التي تسند فهمه.","servicesList":[["قراءة المخطوطات","فهرسة الصفحات، وتتبع الأسطر، ودراسة النصوص السريانية والآرامية في سياقها."],["الترجمة الموثّقة","بناء ترجمة قابلة للمراجعة تربط المقاطع بالشواهد المعجمية والقراءات والمراجع."],["الدراسة المعجمية","تنظيم المفردات والمعاني والإحالات العلمية مع احترام شروط عرض المصادر."]],"process":"خطوات واضحة، وقراءة أمينة","steps":[["استلام الصورة","تحديد المخطوط والصفحة واللغة المستهدفة."],["قراءة النص","تفريغ الأسطر ومراجعة مواضع الالتباس."],["مقابلة الشواهد","ربط المفردات والقراءات بالمصادر ذات الصلة."],["مراجعة المعنى","عرض المقترحات مع توضيح مواضع اليقين والاحتمال."]],"samples":"شواهد من مخطوطات حقيقية","sampleNote":"الصور شواهد تاريخية موثّقة. النصوص المقابلة مؤقتة وليست تفريغاً أو ترجمة.","sampleTitles":["مخطوطة قمران · 4Q246","بردية إلفنتين · برلين 13488","أناجيل ربولا"],"sampleMeta":["نص آرامي · القرن الأول ق.م.","وثيقة آرامية · 400 ق.م.","مخطوطة سريانية مزخرفة · القرن السادس"],"placeholder":"نص مؤقت للعرض — لا يمثل قراءة أصلية.","placeholder2":"موضع الترجمة المؤقتة — لا توجد ترجمة موثقة هنا.","about":"المخطوط أولاً، والدليل دائماً","aboutText":"طِرْس منصة بحثية رقمية تُعنى بالتراث الآرامي الفلسطيني المسيحي. تجمع فهرسة المصادر وصفحات المخطوطات، والتفريغ والمراجعة، والمواد المعجمية والسياق العلمي في مساحة واحدة قابلة للتتبع.","aboutText2":"لا تُعرض القراءة غير المحققة بوصفها حقيقة، ولا تُقدَّم الترجمة بمعزل عن الشواهد التي تسندها.","requestTitle":"أرسل صورة النص","requestIntro":"هذه واجهة أولية لنموذج الطلب. يمكنك اختيار صورة لمعاينتها محلياً؛ إرسال الملفات واستقبال الطلبات لم يُفعّل بعد.","fields":["الاسم","البريد الإلكتروني","لغة الترجمة المطلوبة","ملاحظات عن المخطوط أو النص"],"upload":"اختر صورة المخطوط","noFile":"لم يتم اختيار ملف","disabled":"استقبال الطلبات غير مفعّل حالياً","research":"مساحة البحث","researchIntro":"الأرشيف والفهرس والقاموس ومساحات العمل المحمية للباحثين والخبراء.","credits":"مصادر الصور وتراخيصها","creditsIntro":"صور المخطوطات من Wikimedia Commons؛ راجع صفحة كل ملف للمصدر والترخيص.","footer":"طِرْس · منصة بحثية لصون التراث الآرامي الفلسطيني المسيحي."},"en":{"nav":["Services","Manuscripts","About","Contact"],"request":"Request a translation","login":"Research account","tag":"Language memory · Manuscript heritage","title":"The Aramaic word, brought to life","sub":"Reading its traces in manuscripts, preserving its meaning, and connecting every text to its sources.","services":"From manuscript trace to meaning","serviceIntro":"Research pathways bringing together textual reading, lexical study, and documented evidence.","servicesList":[["Manuscript reading","Catalogue pages, follow line structures, and study Syriac and Aramaic texts in context."],["Evidence-led translation","Prepare reviewable translation work connected to lexical evidence, readings, and references."],["Lexical research","Organize lemmas, senses, and scholarly references while respecting source display conditions."]],"process":"A careful process, made clear","steps":[["Receive the image","Identify the manuscript, folio, and target language."],["Read the text","Transcribe the lines and preserve uncertain readings."],["Compare evidence","Connect words and readings to relevant scholarly sources."],["Review meaning","Present proposals with clear distinctions between certainty and uncertainty."]],"samples":"Witnesses from real manuscripts","sampleNote":"These are documented historical manuscript images. Paired text panels are placeholders, not transcriptions or translations.","sampleTitles":["Qumran manuscript · 4Q246","Elephantine papyrus · Berlin 13488","Rabbula Gospels"],"sampleMeta":["Aramaic text · 1st century BCE","Aramaic document · 400 BCE","Illuminated Syriac manuscript · 6th century"],"placeholder":"Temporary sample text — not an original reading.","placeholder2":"Translation placeholder — no verified translation is shown here.","about":"Manuscripts first. Evidence always.","aboutText":"Tirs is a digital research platform dedicated to Christian Palestinian Aramaic heritage. It brings archival cataloguing, manuscript pages, transcription and review, lexical material, and scholarly context into one traceable workspace.","aboutText2":"Unreviewed readings are not presented as fact, and translation work is never separated from its supporting evidence.","requestTitle":"Share an image of the text","requestIntro":"This is an initial request-form design. You can choose an image for local preview; file submission and request intake are not enabled yet.","fields":["Name","Email address","Target language","Notes about the manuscript or text"],"upload":"Choose manuscript image","noFile":"No file selected","disabled":"Request intake is not enabled yet","research":"Research workspace","researchIntro":"The archive, catalogue, dictionary, and protected workspaces for researchers and experts.","credits":"Image sources & licences","creditsIntro":"The manuscript images below are from Wikimedia Commons; each file page records source and licence details.","footer":"Tirs · A research platform for Christian Palestinian Aramaic heritage."}};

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
    return saved === "ar" ? "ar" : "en";
  });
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
  const [entryForm, setEntryForm] = useState({ source_id: "", license_id: "", sense_license_id: "", lemma: "", normalized_lemma: "", language_code: "arc", grammatical_note: "", gloss: "", gloss_language: "en", definition: "", evidence_note: "" });
  const [workflowMessage, setWorkflowMessage] = useState("");
  const t = copy[language];
  const direction = language === "ar" ? "rtl" : "ltr";
  const landing = landingCopy[language];
  const [heroSlide, setHeroSlide] = useState(0);
  const [requestFileName, setRequestFileName] = useState("");
  const [languageChanging, setLanguageChanging] = useState(false);
  const changeLanguage = (nextLanguage: Language) => {
    if (nextLanguage === language) return;
    setLanguageChanging(true);
    setLanguage(nextLanguage);
    window.setTimeout(() => setLanguageChanging(false), 380);
  };

  useEffect(() => {
    const timer = window.setInterval(() => setHeroSlide((current) => (current + 1) % 3), 7200);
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
      setEntryForm({ source_id: "", license_id: "", sense_license_id: "", lemma: "", normalized_lemma: "", language_code: "arc", grammatical_note: "", gloss: "", gloss_language: language, definition: "", evidence_note: "" });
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

  const heroSlides = [
    { src:"https://upload.wikimedia.org/wikipedia/commons/b/b4/Rabbula_Gospels_Folio_13v_Ascension.jpg", alt:"Rabbula Gospels folio 13v, sixth-century illuminated Syriac manuscript" },
    { src:"https://upload.wikimedia.org/wikipedia/commons/2/27/Papyrus_Berlin_13488_%28plate_A%29_%28recto%29.jpg", alt:"Aramaic Elephantine papyrus, Berlin Papyrus Collection 13488" },
    { src:"https://upload.wikimedia.org/wikipedia/commons/f/fd/4q246-manuscript.jpg", alt:"Qumran manuscript 4Q246, Aramaic text" },
  ];
  return (
    <div className={`app-shell${languageChanging ? " language-changing" : ""}`} dir={direction}>
      <main>
        <section className="hero-stage" id="home">
          <div className="hero-slides" aria-hidden="true">{heroSlides.map((slide,i)=><img key={slide.src} className={i===heroSlide?"hero-slide active":"hero-slide"} src={slide.src} alt="" fetchPriority={i===0?"high":"auto"}/>)}</div>
          <div className="hero-shade"/>
          <header className="museum-header">
            <a className="museum-wordmark" href="#home"><img className="museum-mark" src="/tirs-manuscript.png" alt="" /><span className="museum-wordmark-copy"><span>TIRS</span><small>طِرْس · ARAMAIC MANUSCRIPT HERITAGE</small></span></a>
            <nav className="museum-nav" aria-label="Main navigation">
              <a href="#services">{landing.nav[0]}</a><a href="#research-workspace">{landing.nav[1]}</a><a href="#about">{landing.nav[2]}</a><a href="#request">{landing.nav[3]}</a>
              <button className="nav-search" type="button" aria-label={language==="ar"?"بحث":"Search"} onClick={()=>{setSelectedPage(null);setTab("dictionary");document.getElementById("research-workspace")?.scrollIntoView({behavior:"smooth"});}}><span className="search-glyph"/></button>
            </nav>
            <div className="museum-actions">
              <button className="request-cta" type="button" onClick={()=>document.getElementById("request")?.scrollIntoView({behavior:"smooth"})}>{landing.request}</button>
              <button className="account-shortcut" type="button" onClick={()=>document.getElementById("account-panel")?.scrollIntoView({behavior:"smooth",block:"center"})}>{authUser?landing.login:t.signIn}</button>
              <label className="language-switch museum-language"><span className="sr-only">Interface language</span><select value={language} onChange={e=>changeLanguage(e.target.value as Language)} aria-label="Interface language"><option value="ar">العربية</option><option value="en">English</option></select></label>
            </div>
          </header>
          <div className="hero-progress">{heroSlides.map((slide,i)=><button key={slide.src} type="button" className={i===heroSlide?"progress-item active":"progress-item"} onClick={()=>setHeroSlide(i)} aria-label={`Show image ${i+1}`} aria-pressed={i===heroSlide}><span/></button>)}</div>
          <div className="hero-copy"><div className="hero-arch"><p className="hero-kicker">{landing.tag}</p><h1>{landing.title}</h1><p className="hero-description">{landing.sub}</p><a className="hero-discover" href="#services">{landing.nav[0]} <span>↙</span></a></div></div>
          <span className="hero-credit">Wikimedia Commons · {heroSlide+1}/3</span>
        </section>

        <section className="editorial-section" id="services"><div className="editorial-heading"><p className="section-kicker">{language==="ar"?"ما نقدّمه":"What we do"}</p><h2>{landing.services}</h2><p>{landing.serviceIntro}</p></div><div className="service-grid">{landing.servicesList.map((item,i)=><article className="service-item" key={item[0]}><span className="service-index">0{i+1}</span><h3>{item[0]}</h3><p>{item[1]}</p></article>)}</div></section>

        <section className="process-section"><div className="editorial-heading light-heading"><p className="section-kicker">{language==="ar"?"منهج العمل":"Our method"}</p><h2>{landing.process}</h2></div><div className="process-grid">{landing.steps.map((item,i)=><article key={item[0]}><span>0{i+1}</span><h3>{item[0]}</h3><p>{item[1]}</p></article>)}</div></section>

        <section className="editorial-section samples-section"><div className="editorial-heading"><p className="section-kicker">{language==="ar"?"من الذاكرة المكتوبة":"From the written record"}</p><h2>{landing.samples}</h2><p>{landing.sampleNote}</p></div>
          <div className="sample-grid">
            <article className="sample-card"><figure><img src="https://upload.wikimedia.org/wikipedia/commons/f/fd/4q246-manuscript.jpg" alt={landing.sampleTitles[0]} loading="lazy"/></figure><div className="sample-caption"><p>{landing.sampleMeta[0]}</p><h3>{landing.sampleTitles[0]}</h3><div className="sample-text" lang="arc" dir="rtl">{landing.placeholder}</div><div className="sample-translation">{landing.placeholder2}</div></div></article>
            <article className="sample-card"><figure><img src="https://upload.wikimedia.org/wikipedia/commons/2/27/Papyrus_Berlin_13488_%28plate_A%29_%28recto%29.jpg" alt={landing.sampleTitles[1]} loading="lazy"/></figure><div className="sample-caption"><p>{landing.sampleMeta[1]}</p><h3>{landing.sampleTitles[1]}</h3><div className="sample-text" lang="arc" dir="rtl">{landing.placeholder}</div><div className="sample-translation">{landing.placeholder2}</div></div></article>
            <article className="sample-card"><figure><img src="https://upload.wikimedia.org/wikipedia/commons/b/b4/Rabbula_Gospels_Folio_13v_Ascension.jpg" alt={landing.sampleTitles[2]} loading="lazy"/></figure><div className="sample-caption"><p>{landing.sampleMeta[2]}</p><h3>{landing.sampleTitles[2]}</h3><div className="sample-text" lang="arc" dir="rtl">{landing.placeholder}</div><div className="sample-translation">{landing.placeholder2}</div></div></article>
          </div>
        </section>

        <section className="about-section" id="about"><div className="about-seal" aria-hidden="true">ܛ</div><div><p className="section-kicker">{language==="ar"?"عن طِرْس":"About Tirs"}</p><h2>{landing.about}</h2><p>{landing.aboutText}</p><p>{landing.aboutText2}</p></div></section>

        <section className="request-section" id="request"><div className="request-intro"><p className="section-kicker">{language==="ar"?"ابدأ من مخطوطتك":"Begin with your manuscript"}</p><h2>{landing.requestTitle}</h2><p>{landing.requestIntro}</p></div>
          <form className="translation-request-form" onSubmit={e=>e.preventDefault()}><div className="request-fields">
            <label>{landing.fields[0]}<input name="name" autoComplete="name"/></label><label>{landing.fields[1]}<input type="email" name="email" autoComplete="email"/></label>
            <label>{landing.fields[2]}<select name="target"><option value="">{language==="ar"?"اختر اللغة":"Choose a language"}</option><option>العربية / Arabic</option><option>English</option></select></label>
            <label className="request-notes">{landing.fields[3]}<textarea name="notes" rows={3}/></label></div>
            <label className="upload-drop"><span className="upload-mark">＋</span><span>{landing.upload}</span><input type="file" accept="image/*" onChange={e=>setRequestFileName(e.target.files?.[0]?.name??"")}/><small>{requestFileName||landing.noFile}</small></label>
            <button className="request-submit" type="button" disabled>{landing.disabled}</button>
          </form>
        </section>

        <section className="image-credits"><p className="section-kicker">{landing.credits}</p><p>{landing.creditsIntro}</p><ul>
          <li><a href="https://commons.wikimedia.org/wiki/File:Rabbula_Gospels_Folio_13v_Ascension.jpg" target="_blank" rel="noreferrer">Rabbula Gospels, folio 13v — Public Domain Mark</a></li>
          <li><a href="https://commons.wikimedia.org/wiki/File:Papyrus_Berlin_13488_(plate_A)_(recto).jpg" target="_blank" rel="noreferrer">Papyrus Berlin 13488 — Public Domain Mark</a></li>
          <li><a href="https://commons.wikimedia.org/wiki/File:4q246-manuscript.jpg" target="_blank" rel="noreferrer">Qumran 4Q246 — Public Domain Mark</a></li>
        </ul></section>

        <section className="research-shell" id="research-workspace"><div className="research-heading"><p className="section-kicker">TIRS · DIGITAL SCHOLARSHIP</p><h2>{landing.research}</h2><p>{landing.researchIntro}</p></div>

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
                <div className="dictionary-head"><h3 lang="arc" dir="rtl">{entry.lemma}</h3><span>CPA · #{entry.id}</span></div>
                <p>{entry.senses?.map(s=>s.gloss).join(" · ")}</p><p className="record-meta">{t.source}: {entry.source_title} · {entry.bibliographic_citation}</p>
                <p className="record-meta">{t.entryRights}: {entry.entry_license_status} / {String(entry.entry_allows_display)} · {t.sourceRights}: {entry.source_license_status} / {String(entry.source_allows_display)} · {t.senseRights}: {entry.senses?.map(s=>s.license_status).join(", ")}</p>
                {entry.submitted_by===authUser.id ? <p className="muted">{t.ownEntry}</p> : <div className="workflow-actions"><button onClick={()=>decideEntry(entry.id,"approve")}>{t.approve}</button><button className="secondary-action" onClick={()=>decideEntry(entry.id,"reject")}>{t.reject}</button></div>}
              </article>) : <p className="muted">{t.noPending}</p>}</div>
            </section>
          </>}
        </section>}
        <section className="workspace">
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
                        <p className="syriac-text" lang="arc" dir="rtl">{revision.text_syriac}</p>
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
                <div className="dictionary-head"><h3 lang="arc" dir="rtl">{entry.lemma}</h3><span>{entry.language_code}</span></div>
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
        </section>
      </main>
      <footer className="footer"><span>ܛ TIRS</span><p>{landing.footer}</p><span>CPA · DIGITAL HUMANITIES</span></footer>
    </div>
  );
}
