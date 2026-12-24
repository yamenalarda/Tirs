import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";

type Language = "en" | "ar";
type Tab = "sources" | "pages" | "dictionary" | "bibliography";
type Source = { id: number; institution: string; collection_name?: string | null; shelfmark?: string | null; title: string; catalog_uri?: string | null; bibliographic_citation?: string | null };
type Page = { id: number; source_id: number; page_label: string; media_type: string; width_px?: number | null; height_px?: number | null; license_id: number };
type Line = { id: number; page_id: number; line_number: number; baseline: number[][]; polygon: number[][] };
type Transcription = { line_id: number; line_number: number; revision_id: number; revision_number: number; text_syriac: string; transliteration_ar?: string | null; transliteration_latn?: string | null; origin: string };
type Entry = { id: number; lemma: string; normalized_lemma: string; language_code: string; gloss: string; grammatical_note?: string | null; source_title: string; bibliographic_citation: string; source_uri?: string | null };
type BibliographyItem = { id: number; title: string; creators: string; publisher: string; publication_date?: string | null; doi?: string | null; source_uri: string; license_name: string; license_uri: string; attribution_required: boolean; notes?: string | null };
type AuthUser = { id: number; email: string; role: "researcher" | "expert" | "admin" };
type AdminUser = { id: number; email: string; role: string; account_status: string; created_at: string };
type AuditEvent = { id: number; event_type: string; actor_user_id?: number | null; target_user_id?: number | null; details: Record<string, unknown>; created_at: string };

const copy = {
  en: {
    eyebrow: "DIGITAL SCHOLARSHIP · CHRISTIAN PALESTINIAN ARAMAIC",
    title: "Tirs",
    subtitle: "A research workspace for preserving, reading, and studying Christian Palestinian Aramaic heritage.",
    sources: "Archives & sources", pages: "Manuscript pages", dictionary: "Dictionary", bibliography: "Bibliography",
    sourcesIntro: "Archival catalogue metadata currently available in the research database.",
    pagesIntro: "Only manuscript pages with verified permission for public display appear here.",
    dictionaryIntro: "Search licensed lexicon entries. Results are shown only when both the entry and its source permit display.",
    bibliographyIntro: "Open-access research on Christian Palestinian Aramaic, with license and attribution details.",
    loading: "Loading records…", empty: "No records are available yet.", error: "The research API could not be reached.",
    search: "Search Syriac lemma", searchButton: "Search", institution: "Institution", collection: "Collection",
    shelfmark: "Shelfmark", catalog: "Catalogue", open: "View page details", back: "Back to pages",
    lines: "Lines", reviewedText: "Reviewed transcription", noText: "No expert-reviewed transcription is available for this page.",
    noLines: "No line geometry is available for this page.", noEntries: "No licensed entries match this search.",
    line: "Line", source: "Source", gloss: "Gloss", language: "Language", citation: "Citation",
    dimensions: "Dimensions", license: "License record", researchNote: "Research integrity",
    integrity: "Unreviewed readings, restricted images, and unverified dictionary material are not presented as scholarly evidence.",
    footer: "Tirs · Research platform · Metadata and text only; no manuscript images are hosted in this interface.",
    account: "Research account", signIn: "Sign in", register: "Request researcher access", email: "Email address", password: "Password (12 characters minimum)", signOut: "Sign out", signedInAs: "Signed in as", pending: "Your account request was received. An administrator must approve it before you can sign in.", authError: "Authentication request failed.", adminTools: "Administration", accounts: "Accounts", audit: "Audit history", invite: "Invite expert or administrator", inviteEmail: "Invitee email", inviteExpert: "Expert", inviteAdmin: "Administrator", sendInvite: "Create invitation", invitationToken: "Single-use invitation token", activate: "Activate", suspend: "Suspend", noAccounts: "No accounts found.",
  },
  ar: {
    eyebrow: "بحث رقمي · الآرامية الفلسطينية المسيحية",
    title: "طِرْس",
    subtitle: "مساحة بحثية لصون التراث الآرامي الفلسطيني المسيحي وقراءته ودراسته.",
    sources: "الأرشيف والمصادر", pages: "صفحات المخطوطات", dictionary: "القاموس", bibliography: "المراجع العلمية",
    sourcesIntro: "بيانات الفهارس الأرشيفية المتاحة حالياً في قاعدة البيانات البحثية.",
    pagesIntro: "تظهر هنا فقط صفحات المخطوطات التي تم التحقق من امتلاكها إذن العرض العام.",
    dictionaryIntro: "ابحث في مداخل القاموس المرخصة. لا تظهر النتائج إلا إذا سمح ترخيص المدخل ومصدره بالعرض.",
    bibliographyIntro: "مراجع وأبحاث مفتوحة الوصول حول الآرامية الفلسطينية المسيحية، مع تفاصيل الترخيص والإسناد العلمي.",
    loading: "جارٍ تحميل السجلات…", empty: "لا توجد سجلات متاحة حالياً.", error: "تعذر الاتصال بواجهة البحث.",
    search: "ابحث عن مدخل سرياني", searchButton: "بحث", institution: "المؤسسة", collection: "المجموعة",
    shelfmark: "رقم الحفظ", catalog: "الفهرس", open: "عرض تفاصيل الصفحة", back: "العودة للصفحات",
    lines: "الأسطر", reviewedText: "النص المحقق", noText: "لا توجد قراءة راجعها خبير لهذه الصفحة بعد.",
    noLines: "لا تتوفر هندسة للأسطر في هذه الصفحة.", noEntries: "لا توجد مداخل مرخصة تطابق البحث.",
    line: "السطر", source: "المصدر", gloss: "المعنى", language: "اللغة", citation: "الإحالة",
    dimensions: "الأبعاد", license: "سجل الترخيص", researchNote: "النزاهة البحثية",
    integrity: "لا نعرض القراءات غير المراجعة أو الصور المقيدة أو المواد المعجمية غير الموثقة بوصفها أدلة علمية.",
    footer: "طِرْس · منصة بحثية · بيانات وصفية ونصوص فقط؛ لا تستضيف هذه الواجهة صور المخطوطات.",
    account: "حساب الباحث", signIn: "تسجيل الدخول", register: "طلب حساب باحث", email: "البريد الإلكتروني", password: "كلمة المرور (12 حرفاً على الأقل)", signOut: "تسجيل الخروج", signedInAs: "تم تسجيل الدخول باسم", pending: "وصل طلب الحساب. يجب أن يوافق عليه المسؤول قبل أن تتمكن من تسجيل الدخول.", authError: "تعذر إتمام طلب المصادقة.", adminTools: "الإدارة", accounts: "الحسابات", audit: "سجل التدقيق", invite: "دعوة خبير أو مدير", inviteEmail: "بريد المدعو", inviteExpert: "خبير", inviteAdmin: "مدير", sendInvite: "إنشاء دعوة", invitationToken: "رمز دعوة لمرة واحدة", activate: "تفعيل", suspend: "تعليق", noAccounts: "لا توجد حسابات.",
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
  const t = copy[language];
  const direction = language === "ar" ? "rtl" : "ltr";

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
    sessionToken = null; setAuthUser(null); setAuthMessage("");
  }

  async function searchDictionary(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try { setEntries(await api<Entry[]>(`/api/v1/dictionary/entries?q=${encodeURIComponent(query.trim())}`)); }
    catch { setError(t.error); }
    finally { setLoading(false); }
  }

  const tabs: { id: Tab; label: string }[] = [
    { id: "sources", label: t.sources }, { id: "pages", label: t.pages }, { id: "dictionary", label: t.dictionary }, { id: "bibliography", label: t.bibliography },
  ];

  return (
    <div className="app-shell" dir={direction}>
      <header className="topbar">
        <a className="brand" href="#" onClick={() => { setSelectedPage(null); setTab("sources"); }}>
          <span className="brand-mark">ܛ</span><span>TIRS</span>
        </a>
        <div className="topbar-right">
          <span className="topbar-note">SCHOLARLY ARCHIVE</span>
          <label className="language-switch">
            <span className="sr-only">Interface language</span>
            <select value={language} onChange={(event) => setLanguage(event.target.value as Language)} aria-label="Interface language">
              <option value="en">English</option><option value="ar">العربية</option>
            </select>
          </label>
        </div>
      </header>

      <main>
        <section className="hero">
          <p className="eyebrow">{t.eyebrow}</p>
          <div className="hero-row">
            <div><h1>{t.title}<span className="title-dot">.</span></h1><p className="hero-subtitle">{t.subtitle}</p></div>
            <div className="hero-seal" aria-hidden="true"><span>ܐ</span><small>ܫܠܡܐ</small></div>
          </div>
          <div className="hero-rule"><span /></div>
        </section>

        <section className="account-panel" aria-label={t.account}>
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

        <section className="workspace">
          <nav className="tabs" aria-label="Research sections">
            {tabs.map((item) => <button key={item.id} className={tab === item.id ? "tab active" : "tab"} onClick={() => { setSelectedPage(null); setTab(item.id); }}>{item.label}</button>)}
          </nav>

          {selectedPage ? (
            <section className="content-panel">
              <button className="back-link" onClick={() => setSelectedPage(null)}>← {t.back}</button>
              <div className="section-heading"><div><p className="section-kicker">MANUSCRIPT RECORD · {selectedPage.id}</p><h2>{selectedPage.page_label}</h2></div><span className="verified-tag">DISPLAY RIGHTS VERIFIED</span></div>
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
          ) : (
            <section className="content-panel">
              <div className="section-heading"><div><p className="section-kicker">RESEARCH CATALOGUE</p><h2>{tabs.find((item) => item.id === tab)?.label}</h2></div></div>
              <p className="section-description">{tab === "sources" ? t.sourcesIntro : tab === "pages" ? t.pagesIntro : tab === "dictionary" ? t.dictionaryIntro : t.bibliographyIntro}</p>

              {tab === "dictionary" && <form className="search-form" onSubmit={searchDictionary}>
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t.search} aria-label={t.search} />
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
                <p className="dictionary-gloss">{entry.gloss}</p>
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
      <footer className="footer"><span>ܛ TIRS</span><p>{t.footer}</p><span>CPA · DIGITAL HUMANITIES</span></footer>
    </div>
  );
}
