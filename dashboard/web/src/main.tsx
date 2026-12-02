import { useCallback, useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { ApiError, request, scopeValues, type Scope, type Session, type ViewData, type Workspace } from "./api";
import { Icon, problem } from "./components";
import { View, titles, type ViewName } from "./views";
import "./styles.css";

const emptyScope: Scope = {brand_id: "", project_id: "", account_id: ""};
const navigation: {label: string; views: ViewName[]}[] = [
  {label: "Workspace", views: ["overview", "brands", "research", "content", "reels", "review", "calendar"]},
  {label: "Operations", views: ["tasks", "memory", "performance"]},
];
const descriptions: Record<ViewName, string> = {
  overview: "Drafts, reviews, and plans for your selected workspace.",
  brands: "Set the audience, voice, and destinations for each brand.",
  research: "Review source-backed findings and ideas from your content workflows.",
  content: "Prepare drafts and revisions for the selected brand and account.",
  reels: "Turn scripts and your footage into edited reels.",
  review: "Inspect current deliverables before signing or withdrawing approval.",
  calendar: "Plan tentative slots and confirm them after owner approval.",
  tasks: "Manage handoffs and verify their deliverables.",
  memory: "Find preferences and feedback that apply to your current goal.",
  performance: "Record posts made outside ClipCrop and review sourced metrics.",
};

function currentView(hash: string): ViewName {
  const page = hash.slice(1).split("?")[0] as ViewName;
  return Object.hasOwn(titles, page) ? page : "overview";
}

function Wordmark() {
  return <div className="wordmark"><span className="mark" aria-hidden="true"/><span>ClipCrop</span></div>;
}

function UnlockScreen({session, refresh, onUnlock}: {
  session?: Session; refresh: () => Promise<void>; onUnlock: (session: Session) => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const needsSetup = session && (
    session.owner_key_configured === false || session.owner_enrolled === false || session.owner_key_available === false
  );
  async function unlock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session) return;
    const form = event.currentTarget;
    const password = String(new FormData(form).get("password"));
    form.reset();
    setBusy(true);
    setError("");
    try {
      onUnlock(await request<Session>("session/unlock", {csrf: session.csrf, body: {password}}));
    } catch (caught) {
      setError(problem(caught));
      await refresh();
    } finally {
      setBusy(false);
    }
  }
  return <div className="lock-screen">
    <header><Wordmark/></header>
    <main className="lock-main">
      <div className="lock-card">
        <div className="unlock-icon"><Icon name="lock"/></div>
        <h1>Unlock your studio</h1>
        <p>Use the passphrase for this workspace’s enrolled owner key.</p>
        <form className="fields" onSubmit={unlock}>
          <fieldset disabled={busy || !session || needsSetup}>
            <label>Owner key passphrase<input name="password" type="password" required autoComplete="current-password" maxLength={4096}/></label>
            <button className="primary" type="submit">{busy ? "Unlocking…" : "Unlock workspace"}</button>
          </fieldset>
        </form>
        {needsSetup && <div className="notice setup-message">
          <h2>Finish owner setup</h2>
          <p>Run <code>.\scripts\setup-owner.ps1</code> in the ClipCrop folder on Windows. The script guides you through the owner key, local certificate and launch.</p>
          <button className="secondary" type="button" onClick={() => void refresh()}>Check setup again</button>
        </div>}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
    </main>
  </div>;
}

function Dashboard({session, lock, onExpired}: {session: Session; lock: () => Promise<void>; onExpired: () => Promise<void>}) {
  const [hash, setHash] = useState(() => window.location.hash);
  const view = currentView(hash);
  const [workspace, setWorkspace] = useState<Workspace>();
  const [selectedScope, setSelectedScope] = useState<Scope>();
  const [loaded, setLoaded] = useState<{key: string; data: ViewData}>();
  const [goal, setGoal] = useState("");
  const [version, setVersion] = useState(0);
  const [problemText, setProblem] = useState("");
  const [feedback, setFeedback] = useState("");
  const [locking, setLocking] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const update = () => {setHash(window.location.hash); setFeedback(""); setProblem(""); setMenuOpen(false);};
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  useEffect(() => {
    document.title = `${titles[view]} · ClipCrop`;
  }, [view]);

  const scope = selectedScope ?? emptyScope;
  const viewScope = view === "brands" ? {...scope, account_id: ""} : scope;
  const key = JSON.stringify([view, viewScope.brand_id, viewScope.project_id, viewScope.account_id]);
  const params = new URLSearchParams({...scopeValues(viewScope), ...(view === "memory" && goal ? {goal} : {})});
  const path = `view/${view}?${params}`;
  const reportError = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) void onExpired();
    else if (!(error instanceof DOMException && error.name === "AbortError")) setProblem(problem(error));
  }, [onExpired]);
  useEffect(() => {
    const cancel = new AbortController();
    request<Workspace>("workspace", {signal: cancel.signal}).then((data) => {
      setWorkspace(data);
      setSelectedScope((previous) => {
        const brand = data.brands.find((item) => item.id === (previous?.brand_id || data.active_brand_id)) || data.brands[0];
        if (!brand) return emptyScope;
        const projects = data.projects.filter((item) => item.brand_id === brand.id);
        const accounts = data.accounts.filter((item) => item.brand_id === brand.id);
        return {brand_id: brand.id,
          project_id: projects.find((item) => item.id === (previous ? previous.project_id : data.active_project_id))?.id || "",
          account_id: accounts.find((item) => item.id === previous?.account_id)?.id || "",
        };
      });
    }).catch(reportError);
    return () => cancel.abort();
  }, [version, reportError]);
  useEffect(() => {
    if (!selectedScope) return;
    const cancel = new AbortController();
    request<ViewData>(path, {signal: cancel.signal}).then((data) => setLoaded({key, data})).catch(reportError);
    return () => cancel.abort();
  }, [key, path, version, reportError, Boolean(selectedScope)]);

  function selectBrand(brand_id: string) {
    setProblem("");
    setFeedback("");
    setSelectedScope({brand_id, project_id: "", account_id: ""});
  }
  async function mutate(path: string, body: Record<string, unknown>) {
    setFeedback("");
    try {
      await request(path, {csrf: session.csrf, body});
      setProblem("");
      setFeedback("Saved to this workspace.");
      setVersion((previous) => previous + 1);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) await onExpired();
      if (error instanceof ApiError && error.status === 409) setVersion((previous) => previous + 1);
      throw error;
    }
  }
  const navigate = (name: ViewName, itemId?: string) => {
    setFeedback("");
    setProblem("");
    window.location.hash = itemId ? `${name}?item=${encodeURIComponent(itemId)}` : name;
  };
  const brand = workspace?.brands.find((item) => item.id === scope.brand_id);
  const hasDestination = workspace?.accounts.some((item) => item.brand_id === scope.brand_id);
  const viewOptions = new URLSearchParams(hash.split("?")[1]);
  return <div className="dashboard">
    <a className="skip" href="#workspace-main" onClick={(event) => {
      event.preventDefault();
      document.getElementById("workspace-main")?.focus();
    }}>Skip to workspace</a>
    <aside className="sidebar">
      <div className="sidebar-header">
        <Wordmark/>
        <button className="secondary menu-button" aria-expanded={menuOpen} aria-controls="studio-navigation"
          onClick={() => setMenuOpen((open) => !open)}><Icon name="menu"/>Menu</button>
      </div>
      <nav id="studio-navigation" className={menuOpen ? "nav-open" : undefined} aria-label="Studio navigation">
        {navigation.map(({label, views}) => <div key={label} className="nav-group">
        <p className="nav-label">{label}</p>
        {views.map((name) => <a key={name} href={`#${name}`} aria-current={view === name ? "page" : undefined}
          onClick={() => setMenuOpen(false)}>
          <Icon name={name}/><span>{titles[name]}</span>
        </a>)}
      </div>)}</nav>
      <div className="sidebar-footer"><span className="local-dot"/>Local workspace</div>
    </aside>
    <main id="workspace-main" tabIndex={-1} className="workspace">
      <header className="toolbar">
        <div className="toolbar-top">
          <div className="breadcrumb"><span>{brand?.name || "Local workspace"}</span>
            <span className="breadcrumb-divider" aria-hidden="true">/</span><strong>{titles[view]}</strong></div>
          <button className="secondary lock-button" disabled={locking} onClick={async () => {
            setLocking(true);
            try {await lock();} catch (error) {setProblem(problem(error)); setLocking(false);}
          }}><Icon name="lock"/>{locking ? "Locking…" : "Lock workspace"}</button>
        </div>
        <div className="scope-fields">
          <label>Brand<select value={scope.brand_id} onChange={(event) => selectBrand(event.target.value)} disabled={!workspace?.brands.length}>
            {!workspace?.brands.length && <option value="">No brand</option>}
            {workspace?.brands.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></label>
          <label>Project<select value={scope.project_id} disabled={!scope.brand_id} onChange={(event) => {
            setFeedback(""); setProblem(""); setSelectedScope({...scope, project_id: event.target.value});
          }}><option value="">Brand-wide</option>{workspace?.projects.filter((item) => item.brand_id === scope.brand_id).map((item) =>
            <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label>Account<select value={scope.account_id} disabled={!scope.brand_id} onChange={(event) => {
            setFeedback(""); setProblem(""); setSelectedScope({...scope, account_id: event.target.value});
          }}><option value="">All accounts</option>{workspace?.accounts.filter((item) => item.brand_id === scope.brand_id).map((item) =>
            <option key={item.id} value={item.id}>{item.handle}</option>)}</select></label>
        </div>
      </header>
      <div className="workspace-body">
        <div className={`page-heading${view === "overview" ? " overview-heading" : ""}`}>
          <div>
            <h1>{titles[view]}</h1>
            <p>{descriptions[view]}</p>
          </div>
          {view === "overview" && brand && <a className="primary create-link" href="#content?new=1">
            <Icon name="add"/>New draft
          </a>}
        </div>
        {problemText && <p className="error" role="alert">{problemText} <button className="text-button" onClick={() => {
          setProblem(""); setVersion((previous) => previous + 1);
        }}>Retry</button></p>}
        {feedback && <p className="feedback" role="status">{feedback}</p>}
        {view === "overview" && workspace && !hasDestination && <section className="notice onboarding">
          <div><h2>{brand ? "Connect a destination account" : "Set up your first brand"}</h2>
            <ol className="setup-checklist">
              <li className="step-done">Owner workspace unlocked</li>
              <li className={brand ? "step-done" : "step-current"}>{brand ? `Brand created · ${brand.name}` : "Create a brand"}</li>
              <li className={brand ? "step-current" : undefined}>Add a destination account</li>
            </ol>
          </div>
          <button className="primary" onClick={() => navigate("brands")}>{brand ? "Open account setup" : "Open brand setup"}</button>
        </section>}
        {workspace && loaded?.key === key
          ? <View key={`${key}:${hash}`} name={view} workspace={workspace}
            data={loaded.data} scope={scope} csrf={session.csrf} mutate={mutate} navigate={navigate} search={setGoal}
            selectBrand={selectBrand} itemId={viewOptions.get("item")} newDraft={viewOptions.has("new")}/>
          : !problemText && <p className="muted" role="status">Loading workspace…</p>}
      </div>
    </main>
  </div>;
}

function App() {
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try {
      setSession(await request<Session>("session"));
      setError("");
    } catch (caught) {
      setSession(undefined);
      setError(problem(caught));
    }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => {
    if (!session?.unlocked) return;
    const timer = window.setInterval(refresh, 60_000);
    return () => window.clearInterval(timer);
  }, [session?.unlocked, refresh]);
  useEffect(() => { if (!session?.unlocked) document.title = "Owner access · ClipCrop"; }, [session?.unlocked]);
  if (session?.unlocked) return <Dashboard session={session} onExpired={refresh} lock={async () => {
    await request("session/lock", {csrf: session.csrf, body: {}});
    await refresh();
  }}/>;
  return <>
    <UnlockScreen session={session} refresh={refresh} onUnlock={setSession}/>
    {error && <div className="connection-error"><p role="alert">{error}</p><button onClick={refresh}>Retry connection</button></div>}
  </>;
}

createRoot(document.getElementById("root")!).render(<App/>);
