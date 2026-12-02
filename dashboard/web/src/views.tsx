import { useEffect, useRef, useState } from "react";
import {
  request, scopeValues, type Challenge, type Item, type Mutate, type Scope, type ViewData, type Workspace,
} from "./api";
import { ActionForm, Disclosure, Empty, Icon, Panel, Status, human, iso, lines, problem, when } from "./components";
import { ContentBoard, PlanningCalendar, editorialStatus } from "./planning";
import { ImportPerformance, PerformanceFields, metricNames, performanceContext } from "./performance";
import { ReelStudio } from "./reels";
import { ResearchDesk } from "./research";
import { AssetPreviews, VersionComparison } from "./review";

export type ViewName = "overview" | "brands" | "research" | "content" | "reels" | "review" | "calendar" | "tasks" | "memory" | "performance";
export const titles: Record<ViewName, string> = {
  overview: "Studio overview", brands: "Brands & accounts", research: "Research & ideas", content: "Content", reels: "Reel studio",
  review: "Review queue", calendar: "Content calendar", tasks: "Agency tasks", memory: "Memory", performance: "Performance",
};

type Props = {
  data: ViewData; scope: Scope; workspace: Workspace; csrf: string; mutate: Mutate;
  navigate: (view: ViewName, itemId?: string) => void; search: (value: string) => void; selectBrand: (id: string) => void;
  itemId: string | null; newDraft: boolean;
};

function ItemRows({items, choose}: {items: Item[]; choose: (item: Item) => void}) {
  if (!items.length) return <Empty>No content in this scope.</Empty>;
  return <ul className="rows">{items.map((item) => <li key={item.id} className="row">
    <div><button className="text-button" onClick={() => choose(item)}>{item.title}</button>
      <p>{human(item.platform)} · {human(item.format)} · Revision {item.content_revision}</p></div>
    <Status value={editorialStatus(item)}/>
  </li>)}</ul>;
}

function Overview({data, navigate}: Props) {
  const counters: [string, string, ViewName][] = [
    ["content", "Content items", "content"], ["review", "Awaiting review", "review"],
    ["calendar", "Confirmed slots", "calendar"], ["tasks", "Open tasks", "tasks"],
  ];
  return <>
    <section className="counters" aria-label="Workspace totals">
      {counters.map(([key, label, view]) => <button key={key} className={`counter counter-${key}`} onClick={() => navigate(view)}>
        <span className="counter-label"><span className="counter-icon"><Icon name={view}/></span>{label}</span>
        <strong>{data.counts?.[key] ?? 0}</strong>
      </button>)}
    </section>
    <div className="two-col">
      <Panel title="Recent content" action={<button className="subtle" onClick={() => navigate("content")}>View content</button>}>
        <ItemRows items={data.content || []} choose={(item) => navigate("content", item.id)}/>
      </Panel>
      <Panel title="Calendar slots" action={<button className="subtle" onClick={() => navigate("calendar")}>Open calendar</button>}>
        {data.calendar?.length ? <ul className="rows">{data.calendar.map((slot) => <li key={slot.id} className="row">
          <div><strong>{slot.title}</strong><p>{when(slot.scheduled_at)}</p></div><Status value={slot.effective_status}/>
        </li>)}</ul> : <Empty>No calendar slots in this scope.</Empty>}
      </Panel>
    </div>
  </>;
}

function Brands({workspace, scope, mutate, selectBrand}: Props) {
  const current = workspace.brands.find((brand) => brand.id === scope.brand_id);
  const accounts = workspace.accounts.filter((account) => account.brand_id === current?.id);
  return <div className="stack">
    <Panel title="Brands"><div className="two-col">
      <div>{workspace.brands.length ? <ul className="rows">{workspace.brands.map((brand) => <li key={brand.id} className="row">
        <div><button className="text-button" onClick={() => selectBrand(brand.id)}>{brand.name}</button>
          {brand.tagline && <p>{brand.tagline}</p>}</div>{brand.id === current?.id && <Status value="selected"/>}
      </li>)}</ul> : <Empty>Create a brand to start organizing content.</Empty>}</div>
      <ActionForm submit="Create brand" onSave={(input) => mutate("owner/brand", {
        name: input.name, tagline: input.tagline, target_audience: input.target_audience, pillars: lines(input.pillars), tone: lines(input.tone),
      })}>
        <label>Brand name<input name="name" required maxLength={200}/></label>
        <label>Tagline<input name="tagline"/></label>
        <label>Target audience<textarea name="target_audience" rows={2}/></label>
        <label>Content pillars<input name="pillars" placeholder="Separate with commas"/></label>
        <label>Voice and tone<input name="tone" placeholder="Separate with commas"/></label>
      </ActionForm>
    </div></Panel>
    {current && <div className="two-col">
      <Panel title="Accounts">
        {accounts.length ? <ul className="rows">{accounts.map((account) =>
          <li key={account.id} className="row-detail">
            <div className="row"><strong>{account.handle}</strong><span>{human(account.platform)}</span></div>
            <Disclosure label="Archive account">
              <ActionForm submit="Confirm archive" onSave={() => mutate(`owner/account/${account.id}/archive`, {
                brand_id: current.id, revision: account.revision,
              })}>
                <p>Archive <strong>{account.handle}</strong>? Existing drafts and history stay in ClipCrop.</p>
              </ActionForm>
            </Disclosure>
          </li>)}</ul> : <Empty>No accounts in use for this brand.</Empty>}
        <Disclosure label="Add an account">
          <ActionForm submit="Create account" onSave={(input) => mutate("owner/account", {...input, brand_id: current.id})}>
            <label>Handle<input name="handle" required/></label>
            <label>Platform<select name="platform">{["instagram", "linkedin", "x", "youtube_shorts", "tiktok", "newsletter"]
              .map((value) => <option key={value} value={value}>{human(value)}</option>)}</select></label>
          </ActionForm>
        </Disclosure>
      </Panel>
      <Panel title="Projects">
        <ul className="rows">{workspace.projects.filter((project) => project.brand_id === current.id).map((project) =>
          <li key={project.id} className="row"><strong>{project.name}</strong></li>)}</ul>
        <Disclosure label="Add a project">
          <ActionForm submit="Create project" onSave={(input) => mutate("owner/project", {...input, brand_id: current.id})}>
            <label>Project name<input name="name" required/></label><label>Goal<textarea name="goal" rows={2}/></label>
          </ActionForm>
        </Disclosure>
      </Panel>
    </div>}
  </div>;
}

function CopyFields({item}: {item?: Item}) {
  return <>
    <label>Title<input name="title" required defaultValue={item?.title} maxLength={200}/></label>
    <label>Hook<input name="hook" defaultValue={item?.hook}/></label>
    <label>Draft or script<textarea name="body" rows={6} defaultValue={item?.body}/></label>
    <label>Caption<textarea name="caption" rows={3} defaultValue={item?.caption}/></label>
    <label>Call to action<input name="cta" defaultValue={item?.cta}/></label>
  </>;
}

function ReviewDialog({challenge, close, mutate, workspace, scope}: {
  challenge: Challenge; close: () => void; mutate: Mutate; workspace: Workspace; scope: Scope;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const approve = challenge.action === "approve";
  const {brand_id, project_id, account_id, platform, format, ...copy} = challenge.deliverables;
  const destination = [
    workspace.brands.find((record) => record.id === brand_id)?.name || brand_id,
    workspace.projects.find((record) => record.id === project_id)?.name || project_id,
    workspace.accounts.find((record) => record.id === account_id)?.handle || account_id,
    platform && human(String(platform)), format && human(String(format)),
  ].filter(Boolean).join(" · ");
  useEffect(() => {
    const current = dialog.current;
    current?.showModal();
    return () => current?.close();
  }, []);
  return <dialog ref={dialog} onCancel={close} aria-labelledby="review-dialog-title">
    <div className="dialog-heading">
      <div><span className="eyebrow">Owner confirmation</span>
        <h2 id="review-dialog-title">{approve ? "Approve deliverables" : "Withdraw approval"}</h2></div>
      <button className="secondary" onClick={close}>Close</button>
    </div>
    <p>Deliverable revision {challenge.content_revision} · Confirmation expires in {challenge.expires_in / 60} minutes.</p>
    <dl className="deliverables">
      <div><dt>Destination and format</dt><dd>{destination}</dd></div>
      {Object.entries(copy).filter(([, value]) => Boolean(value) && (!Array.isArray(value) || value.length > 0)).map(([name, value]) =>
        <div key={name}><dt>{name === "cta" ? "Call to action" : human(name)}</dt><dd>{Array.isArray(value) ? value.join("\n") : value}</dd></div>)}
      <div><dt>SHA-256</dt><dd className="digest">{challenge.sha256}</dd></div>
    </dl>
    <AssetPreviews itemId={challenge.content_id} revision={challenge.revision} scope={scope} assets={challenge.assets}/>
    <ActionForm submit={approve ? "Sign approval" : "Revoke approval"} onSave={async (input) => {
      await mutate("owner/approval/commit", {...input, challenge: challenge.challenge});
      close();
    }}>
      <label>Type <code>{challenge.confirmation}</code><input name="confirmation" required autoComplete="off" spellCheck={false}/></label>
      {approve && <label>Review notes<textarea name="notes" rows={2} maxLength={2000}/></label>}
    </ActionForm>
  </dialog>;
}

const editorialActions: Record<string, [string, string][]> = {
  idea: [["scripting", "Start drafting"]],
  research: [["scripting", "Start drafting"]],
  scripting: [["review", "Send to review"]],
  review: [["revision_requested", "Request revisions"]],
  revision_requested: [["review", "Send to review"]],
  approved: [["recording", "Start recording"], ["editing", "Start editing"], ["ready", "Mark ready"]],
  recording: [["editing", "Start editing"]],
  editing: [["ready", "Mark ready"]],
};

function Content({data, scope, csrf, mutate, review, workspace, itemId, newDraft}: Props & {review: boolean}) {
  const items = data.content || [];
  const [selected, setSelected] = useState(itemId || "");
  const [challenge, setChallenge] = useState<Challenge>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [layout, setLayout] = useState<"board" | "list">("board");
  const item = items.find((entry) => entry.id === selected);
  const detail = useRef<HTMLDivElement>(null);
  const draftForm = useRef<HTMLDetailsElement>(null);
  const context = scopeValues(scope);
  function choose(row: Item) {
    setSelected(row.id);
    setError("");
    window.requestAnimationFrame(() => detail.current?.scrollIntoView({block: "start"}));
  }
  async function prepare(action: "approve" | "revoke", content: Item) {
    setBusy(true);
    setError("");
    try {
      setChallenge(await request<Challenge>("owner/approval/prepare", {csrf, body: {...context, content_id: content.id, action}}));
    } catch (caught) { setError(problem(caught)); }
    finally { setBusy(false); }
  }
  return <div className="stack">
    <Panel title={review ? "Review and approvals" : "Content library"} action={!review && <div className="switches" aria-label="Content layout">
      <button className="secondary" aria-pressed={layout === "board"} onClick={() => setLayout("board")}>Board</button>
      <button className="secondary" aria-pressed={layout === "list"} onClick={() => setLayout("list")}>List</button>
    </div>}>
      {!review && scope.account_id && <Disclosure label="Create a draft" initiallyOpen={newDraft} detailsRef={draftForm}>
        <ActionForm submit="Save draft" onSave={async (input) => {
          await mutate("owner/content", {...context, ...input});
          if (draftForm.current) draftForm.current.open = false;
        }}>
          <label>Format<select name="format">{["post", "thread", "carousel", "short_video_script", "newsletter_issue"]
            .map((value) => <option key={value} value={value}>{human(value)}</option>)}</select></label>
          <CopyFields/>
        </ActionForm>
      </Disclosure>}
      {!review && !scope.account_id && <p className="muted">Select a destination account to create a draft.</p>}
      {!review && layout === "board" ? <ContentBoard items={items} selected={selected} choose={choose}/>
        : <ItemRows items={items} choose={choose}/>}
    </Panel>
    {item && <div ref={detail} className="content-detail"><Panel title={item.title} action={<Status value={editorialStatus(item)}/>}>
      <p className="muted">Deliverable revision {item.content_revision}</p>
      {review ? <>
        <dl className="deliverables">{(["hook", "body", "caption", "cta"] as const).filter((field) => item[field]).map((field) =>
          <div key={field}><dt>{field === "cta" ? "Call to action" : field}</dt><dd>{item[field]}</dd></div>)}</dl>
        <VersionComparison key={`${item.id}:${item.revision}`} item={item} scope={scope}/>
        <AssetPreviews key={`assets:${item.id}:${item.revision}`} itemId={item.id} revision={item.revision} scope={scope}
          assets={(item.asset_paths || []).map((path) => ({path}))}/>
        <div className="actions">
          {["review", "revision_requested", "approved"].includes(item.status) && <button className="primary" disabled={busy} onClick={() => prepare("approve", item)}>Review for approval</button>}
          {["approved", "recording", "editing", "ready", "scheduled"].includes(item.status) && <button className="secondary" disabled={busy} onClick={() => prepare("revoke", item)}>Withdraw approval</button>}
        </div>
      </> : <ActionForm key={`${item.id}:${item.revision}`} submit="Save changes" preserve onSave={(input) => {
        const {asset_list, ...copy} = input;
        const assets = asset_list.split(/\r?\n/).map((path) => path.trim()).filter(Boolean);
        return mutate(`owner/content/${item.id}/edit`, {
          ...context, ...copy, revision: item.revision,
          asset_paths: JSON.stringify(assets) === JSON.stringify(item.asset_paths || []) ? undefined : assets,
        });
      }}>
        <CopyFields item={item}/>
        <label>Workspace asset paths<textarea name="asset_list" rows={2} defaultValue={item.asset_paths?.join("\n")}
          placeholder="One path per line, such as assets/cover.png"/></label>
      </ActionForm>}
      {editorialActions[item.status] && <div className="actions">
        {editorialActions[item.status].map(([status, label]) => <button key={status} className="secondary" disabled={busy} onClick={async () => {
          setError("");
          setBusy(true);
          try {
            await mutate(`owner/content/${item.id}/status`, {...context, revision: item.revision, status});
          } catch (caught) {setError(problem(caught));}
          finally {setBusy(false);}
        }}>{label}</button>)}
      </div>}
      {error && <p className="error" role="alert">{error}</p>}
    </Panel></div>}
    {challenge && <ReviewDialog challenge={challenge} close={() => setChallenge(undefined)} mutate={mutate} workspace={workspace} scope={scope}/>}
  </div>;
}

function Tasks({data, scope, workspace, mutate}: Props) {
  const context = scopeValues(scope);
  return <Panel title="Task list">
    {data.tasks?.length ? <ul className="rows">{data.tasks.map((task) => <li key={task.id} className="row-detail">
      <div className="row"><div><strong>{task.title}</strong><p>{task.description}</p></div><Status value={task.status}/></div>
      {Boolean(task.expected_deliverables.length) && <p className="muted">Deliverables · {task.expected_deliverables.join(", ")}</p>}
      {!["completed", "cancelled"].includes(task.status) && <Disclosure label="Update task">
        <ActionForm submit="Save task status" onSave={(input) => mutate(`owner/task/${task.id}`, {...context, ...input, revision: task.revision})}>
          <label>Status<select name="status" defaultValue="in_progress">{["in_progress", "blocked", "review", "completed"]
            .map((value) => <option key={value} value={value}>{human(value)}</option>)}</select></label>
          <label>Note<input name="note"/></label>
        </ActionForm>
      </Disclosure>}
    </li>)}</ul> : <Empty>No tasks in this scope.</Empty>}
    <Disclosure label="Queue agency work">
      <ActionForm submit="Queue task" onSave={(input) => mutate("owner/task", {...context, ...input, deliverables: lines(input.deliverables)})}>
        <label>Workflow<select name="workflow">{workspace.workflows.map((flow) => <option key={flow.id} value={flow.id}>{flow.title}</option>)}</select></label>
        <label>Task title<input name="title" required/></label>
        <label>Instructions<textarea name="description" rows={3}/></label>
        <label>Deliverable record IDs or local paths<textarea name="deliverables" rows={2} required/></label>
      </ActionForm>
    </Disclosure>
  </Panel>;
}

function MemoryView({data, scope, search, mutate}: Props) {
  return <Panel title="Relevant context">
    <form className="search" onSubmit={(event) => {
      event.preventDefault();
      search(String(new FormData(event.currentTarget).get("goal") || ""));
    }}>
      <label>Find context for a goal<input name="goal" maxLength={500} placeholder="e.g. Draft an introductory video"/></label>
      <button className="secondary">Find memories</button>
    </form>
    {data.memories?.length ? <ul className="rows">{data.memories.map((memory) => <li className="row" key={memory.id}>
      <div><strong>{memory.summary}</strong><p>{memory.retrieval.reason}
        {memory.confirmation && <><br/>{memory.confirmation.evidence}</>}</p></div>
      <Status value={memory.scope}/>
    </li>)}</ul> : <Empty>No matching memories in this scope.</Empty>}
    {scope.brand_id && <Disclosure label="Save confirmed feedback">
      <ActionForm submit="Save memory" onSave={(input) => mutate("owner/memory", {...scopeValues(scope), ...input})}>
        <label>Scope<select name="scope"><option value="brand">Brand</option>
          {scope.project_id && <option value="project">Project</option>}{scope.account_id && <option value="account">Account</option>}</select></label>
        <label>Kind<select name="kind"><option value="preference">Preference</option><option value="feedback">Feedback</option></select></label>
        <label>Summary<textarea name="summary" rows={3} maxLength={1000} required/></label>
        <label>What the owner confirmed<textarea name="evidence" rows={2} maxLength={500} required/></label>
      </ActionForm>
    </Disclosure>}
  </Panel>;
}

function Performance({data, scope, mutate}: Props) {
  const context = scopeValues(scope);
  const reports = data.reports || [];
  return <div className="stack">
    <Panel title="Manual publication reports">
      {data.reports?.length ? <ul className="rows">{data.reports.map((report) => <li className="row" key={report.id}>
        <div><strong>{data.content?.find((item) => item.id === report.content_id)?.title || report.content_id}</strong><p>{report.owner_report}</p>
          <p className="wrappable">{report.url || report.post_id}{report.published_at ? ` · ${when(report.published_at)}` : ""}</p></div>
      </li>)}</ul> : <Empty>No manual publication reports in this scope.</Empty>}
      {Boolean(data.content?.length) && <Disclosure label="Record an external post">
        <ActionForm submit="Save publication report" onSave={(input) => mutate("owner/publication-report", {
          ...context, ...input, url: input.url || undefined, post_id: input.post_id || undefined, published_at: iso(input.published_at),
        })}>
          <label>Content<select name="content_id" required>{data.content?.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
          <label>What was posted<textarea name="owner_report" rows={2} required/></label>
          <label>Post URL<input name="url" type="url"/></label><label>Post ID if URL is unavailable<input name="post_id"/></label>
          <label>Publication time on this device<input name="published_at" type="datetime-local"/></label>
        </ActionForm>
      </Disclosure>}
    </Panel>
    <Panel title="Performance snapshots">
      {data.metrics?.length ? <ul className="rows">{data.metrics.map((entry) => <li className="row" key={entry.id}>
        <div><strong>{Object.entries(entry.metrics).map(([name, value]) => `${value} ${name}`).join(" · ")}</strong>
          <p>{when(entry.window_start)} to {when(entry.window_end)}</p><p className="wrappable">Source · {entry.source}</p></div>
      </li>)}</ul> : <Empty>No sourced metrics in this scope.</Empty>}
      {Boolean(data.reports?.length) && <Disclosure label="Record sourced metrics">
        <ActionForm submit="Save performance snapshot" onSave={(input) => mutate("owner/performance", {
          ...performanceContext(scope, input),
          metrics: Object.fromEntries(metricNames.filter((name) => input[name] !== "").map((name) => [name, Number(input[name])])),
        })}>
          <PerformanceFields reports={reports}/>
          <div className="field-set">{metricNames.map((name) => <label key={name}>{name}<input type="number" min={0} step={1} name={name}/></label>)}</div>
        </ActionForm>
      </Disclosure>}
      {reports.length > 0 && <ImportPerformance reports={reports} scope={scope} mutate={mutate}/>}
    </Panel>
  </div>;
}

export function View({name, ...props}: Props & {name: ViewName}) {
  switch (name) {
    case "overview": return <Overview {...props}/>;
    case "brands": return <Brands {...props}/>;
    case "reels": return <ReelStudio scope={props.scope} csrf={props.csrf}/>;
    case "content": return <Content {...props} review={false}/>;
    case "review": return <Content {...props} review/>;
    case "calendar": return <PlanningCalendar {...props}/>;
    case "tasks": return <Tasks {...props}/>;
    case "memory": return <MemoryView {...props}/>;
    case "performance": return <Performance {...props}/>;
    case "research": return <ResearchDesk {...props}/>;
  }
}
