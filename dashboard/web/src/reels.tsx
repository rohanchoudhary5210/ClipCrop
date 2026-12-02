import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  ApiError, request, scopeValues, type BrainName, type ReelJob, type ReelType, type ReelsData, type Recipe, type Scope,
} from "./api";
import { Empty, Panel, Status, human, problem, when } from "./components";

const BRAINS: BrainName[] = ["claude", "local", "antigravity"];
const BRAIN_LABEL: Record<string, string> = {claude: "Claude", local: "Local (Ollama)", antigravity: "Antigravity", agent: "Chat agent"};
const ACTIVE = new Set(["queued", "transcribing", "planning", "planned", "rendering"]);
// Claude and Local jobs pass through "waiting_for_agent" while the runner works on them; only handoff jobs wait.
const runnerDriven = (job: ReelJob) => job.brain === "claude" || job.brain === "local";
const inProgress = (job: ReelJob) => ACTIVE.has(job.status) || (job.status === "waiting_for_agent" && runnerDriven(job));
const STEP: Record<string, string> = {
  queued: "Queued", transcribing: "Transcribing", planning: "Planning the edit", rendering: "Rendering",
  done: "Done", failed: "Failed", planned: "Plan accepted",
};
const fileName = (path: string) => path.split("/").pop() || path;
const newRequestId = () => crypto.randomUUID();

function stepLabel(job: ReelJob) {
  if (job.status === "waiting_for_agent" && runnerDriven(job)) return "Planning the edit";
  if (job.status === "waiting_for_agent") return job.brain === "antigravity" ? "Waiting for Antigravity" : "Waiting for your agent";
  return STEP[job.status] || human(job.status);
}

type Props = {scope: Scope; csrf: string};

export function ReelStudio({scope, csrf}: Props) {
  const [data, setData] = useState<ReelsData>();
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const query = new URLSearchParams(scopeValues({...scope, account_id: ""})).toString();
  const reload = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    request<ReelsData>(`reels?${query}`, {signal: controller.signal})
      .then((next) => {setData(next); setError("");})
      .catch((caught) => {if (!controller.signal.aborted) setError(problem(caught));});
    return () => controller.abort();
  }, [query, tick]);

  const busy = Boolean(data && (data.jobs.some(inProgress) || data.tasks.some((task) => task.status === "running")));
  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(reload, 3000);
    return () => window.clearInterval(timer);
  }, [busy, reload]);

  const post = useCallback(async (path: string, body: Record<string, unknown>) => {
    try {
      return await request(path, {csrf, body: {...scopeValues({...scope, account_id: ""}), ...body}});
    } finally {
      reload();
    }
  }, [csrf, scope, reload]);

  if (!scope.brand_id) return <Empty>Select a brand to make reels.</Empty>;
  if (!data) return error ? <p className="error" role="alert">{error}</p> : <p role="status">Loading reel studio…</p>;
  return <>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="two-col">
      <CreateReel data={data} post={post}/>
      <Jobs data={data} post={post}/>
    </div>
    <ReelTypes data={data} post={post}/>
  </>;
}

type Post = (path: string, body: Record<string, unknown>) => Promise<unknown>;

function FolderButton({kind, post}: {kind: string; post: Post}) {
  const [note, setNote] = useState("");
  return <span className="folder-button">
    <button type="button" className="subtle" onClick={() => post("owner/reels/folder", {kind}).then(() => setNote(""), (e) => setNote(problem(e)))}>
      Open {kind} folder
    </button>{note && <span className="muted"> {note}</span>}
  </span>;
}

function CreateReel({data, post}: {data: ReelsData; post: Post}) {
  const [script, setScript] = useState("");
  const [typeId, setTypeId] = useState("");
  const [clips, setClips] = useState<string[]>([]);
  const [music, setMusic] = useState("");
  const [region, setRegion] = useState("");
  const [instruction, setInstruction] = useState("");
  const [brain, setBrain] = useState<BrainName>(() => (BRAINS.includes(data.default_brain as BrainName) ? data.default_brain : "claude") as BrainName);
  const [requestId, setRequestId] = useState(newRequestId);
  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");
  const chosenType = data.types.find((item) => item.id === typeId);
  const split = chosenType?.recipe.layout.kind === "split";
  const ready = script && typeId && clips.length > 0 && data.brains[brain]?.available;

  const toggle = (path: string) => setClips((current) => current.includes(path) ? current.filter((p) => p !== path) : [...current, path]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSending(true);
    setFailure("");
    setMessage("");
    try {
      await post("owner/reels/job", {
        content_id: script, reel_type_id: typeId, clips, music: music || null, region_media: split && region ? region : null,
        instruction, brain, request_id: requestId,
      });
      setMessage("Reel queued. Progress shows under Jobs.");
      setClips([]);
      setInstruction("");
      setRequestId(newRequestId());
    } catch (caught) {
      setFailure(problem(caught));
      if (!(caught instanceof ApiError && caught.status >= 500)) setRequestId(newRequestId());
    } finally {
      setSending(false);
    }
  }

  return <Panel title="Create reel">
    {data.scripts.length === 0 && <p className="muted">Save a short video script in Content first.</p>}
    {data.types.length === 0 && <p className="muted">Create a reel type below first.</p>}
    <form className="fields" onSubmit={submit}>
      <fieldset disabled={sending}>
        <label>Script<select value={script} onChange={(e) => setScript(e.target.value)} required>
          <option value="">Choose a script</option>
          {data.scripts.map((item) => <option key={item.id} value={item.id}>{item.title} · {human(item.status)}</option>)}
        </select></label>
        <label>Reel type<select value={typeId} onChange={(e) => setTypeId(e.target.value)} required>
          <option value="">Choose a style</option>
          {data.types.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        <div role="group" aria-labelledby="clips-label" className="clip-picker">
          <span id="clips-label" className="field-label">Clips, in the order you pick them</span>
          {data.media.raw.length === 0 ? <p className="muted">Put your recordings in the raw folder.</p> :
            <ul className="checklist">{data.media.raw.map((path) => {
              const order = clips.indexOf(path);
              return <li key={path}><label className="check">
                <input type="checkbox" checked={order >= 0} onChange={() => toggle(path)}/>
                {order >= 0 && <span className="order-badge" aria-label={`position ${order + 1}`}>{order + 1}</span>}
                <span>{fileName(path)}</span>
              </label></li>;
            })}</ul>}
          <FolderButton kind="raw" post={post}/>
        </div>
        <label>Music<select value={music} onChange={(e) => setMusic(e.target.value)}>
          <option value="">None</option>
          {data.media.music.map((path) => <option key={path} value={path}>{fileName(path)}</option>)}
        </select></label>
        {split && <label>{chosenType?.recipe.layout.kind === "split" && chosenType.recipe.layout.generated_region === "top" ? "Top" : "Bottom"} half (image or video)
          <select value={region} onChange={(e) => setRegion(e.target.value)}>
            <option value="">Plain dark background</option>
            {data.media.library.map((path) => <option key={path} value={path}>{fileName(path)}</option>)}
          </select></label>}
        <label>Instruction (optional)<textarea value={instruction} maxLength={2000} rows={3}
          onChange={(e) => setInstruction(e.target.value)} placeholder="Keep it under 30 seconds, punchy cuts"/></label>
        <fieldset className="brain-choice">
          <legend>Who plans the edit</legend>
          {BRAINS.map((name) => {
            const status = data.brains[name];
            return <label key={name} className="check brain-option">
              <input type="radio" name="brain" value={name} checked={brain === name} disabled={!status?.available}
                onChange={() => setBrain(name)}/>
              <span><strong>{BRAIN_LABEL[name]}</strong><span className="muted"> · {status?.detail}</span></span>
            </label>;
          })}
        </fieldset>
        <button type="submit" className="primary" disabled={!ready}>{sending ? "Creating…" : "Create reel"}</button>
      </fieldset>
      {message && <p className="feedback" role="status">{message}</p>}
      {failure && <p className="error" role="alert">{failure}</p>}
    </form>
  </Panel>;
}

function JobRow({job, data, post}: {job: ReelJob; data: ReelsData; post: Post}) {
  const [instruction, setInstruction] = useState("");
  const [brain, setBrain] = useState<BrainName>((BRAINS.includes(job.brain as BrainName) ? job.brain : data.default_brain) as BrainName);
  const [failure, setFailure] = useState("");
  const title = data.scripts.find((s) => s.id === job.content_id)?.title || job.content_id;
  const type = data.types.find((t) => t.id === job.reel_type_id)?.name || job.reel_type_id;
  const act = (path: string, body: Record<string, unknown>) => {
    setFailure("");
    return post(path, body).catch((caught) => setFailure(problem(caught)));
  };
  return <li className="row-detail">
    <div className="row">
      <div><strong>{title}</strong><p>{type} · {BRAIN_LABEL[job.brain || "agent"]} · {when(job.created_at)}</p></div>
      <Status value={stepLabel(job)}/>
    </div>
    {job.error && <p className="error">{job.error}</p>}
    {job.video_url && <video className="reel-video" controls preload="metadata" src={job.video_url}>
      Your browser cannot play this reel.</video>}
    {(job.revisions?.length ?? 0) > 0 && <p className="muted">Revisions: {job.revisions?.join(" → ")}</p>}
    <div className="job-actions">
      {(job.status === "queued" || (job.status === "waiting_for_agent" && !runnerDriven(job))) &&
        <button type="button" className="secondary" onClick={() => act(`owner/reels/job/${job.id}/cancel`, {})}>Cancel</button>}
      {(job.status === "done" || job.status === "failed") && <>
        <label className="compact">Brain<select value={brain} onChange={(e) => setBrain(e.target.value as BrainName)}>
          {BRAINS.map((name) => <option key={name} value={name} disabled={!data.brains[name]?.available}>{BRAIN_LABEL[name]}</option>)}
        </select></label>
        {job.status === "failed" && <button type="button" className="secondary"
          onClick={() => act(`owner/reels/job/${job.id}/retry`, {brain})}>Retry</button>}
        <label className="compact grow">Revise<input value={instruction} maxLength={2000} placeholder="Shorter hook, bigger captions"
          onChange={(e) => setInstruction(e.target.value)}/></label>
        <button type="button" className="secondary" disabled={!instruction.trim()}
          onClick={() => act(`owner/reels/job/${job.id}/revise`, {brain, instruction}).then(() => setInstruction(""))}>Revise</button>
      </>}
    </div>
    {failure && <p className="error" role="alert">{failure}</p>}
  </li>;
}

function Jobs({data, post}: {data: ReelsData; post: Post}) {
  return <Panel title="Jobs">
    <div aria-live="polite">
      {data.jobs.length === 0 ? <Empty>No reels yet.</Empty> :
        <ul className="rows">{data.jobs.map((job) => <JobRow key={job.id} job={job} data={data} post={post}/>)}</ul>}
    </div>
    <p className="muted">Finished reels wait in Review for your approval. Nothing is published.</p>
  </Panel>;
}

function RecipeEditor({type, post}: {type: ReelType; post: Post}) {
  const recipe = type.recipe;
  const [layout, setLayout] = useState(recipe.layout.kind === "split" ? `split-${recipe.layout.generated_region}` : "full");
  const [ratio, setRatio] = useState(recipe.layout.kind === "split" ? recipe.layout.generated_ratio : 0.5);
  const [captions, setCaptions] = useState(recipe.captions);
  const [zoom, setZoom] = useState(recipe.zoom.punch_in);
  const [music, setMusic] = useState(recipe.music);
  const [state, setState] = useState("");
  const patchCaptions = (change: Partial<Recipe["captions"]>) => setCaptions((current) => ({...current, ...change}));

  async function save(event: FormEvent) {
    event.preventDefault();
    const overrides = {
      layout: layout === "full" ? {kind: "full"} : {kind: "split", generated_region: layout.slice(6), generated_ratio: ratio},
      captions, zoom: {...recipe.zoom, punch_in: zoom}, music,
    };
    try {
      await post(`owner/reels/type/${type.id}`, {revision: type.revision, overrides});
      setState("Saved.");
    } catch (caught) {
      setState(problem(caught));
    }
  }

  return <form className="fields recipe-form" onSubmit={save}>
    <fieldset>
      <label>Layout<select value={layout} onChange={(e) => setLayout(e.target.value)}>
        <option value="full">Full screen footage</option>
        <option value="split-top">Split: generated on top, you below</option>
        <option value="split-bottom">Split: you on top, generated below</option>
      </select></label>
      {layout !== "full" && <label>Generated part height: {Math.round(ratio * 100)}%
        <input type="range" min={0.2} max={0.8} step={0.05} value={ratio} onChange={(e) => setRatio(Number(e.target.value))}/></label>}
      <label className="check"><input type="checkbox" checked={captions.enabled} onChange={(e) => patchCaptions({enabled: e.target.checked})}/>Captions</label>
      <label>Caption size<input type="number" min={12} max={300} value={captions.size} onChange={(e) => patchCaptions({size: Number(e.target.value)})}/></label>
      <label>Caption colour<input type="color" value={captions.color} onChange={(e) => patchCaptions({color: e.target.value.toUpperCase()})}/></label>
      <label className="check"><input type="checkbox" checked={captions.highlight_color !== null}
        onChange={(e) => patchCaptions({highlight_color: e.target.checked ? "#FFD400" : null})}/>Highlight the word being spoken</label>
      {captions.highlight_color !== null && <label>Highlight colour<input type="color" value={captions.highlight_color}
        onChange={(e) => patchCaptions({highlight_color: e.target.value.toUpperCase()})}/></label>}
      <label>Caption position<select value={captions.position} onChange={(e) => patchCaptions({position: e.target.value as Recipe["captions"]["position"]})}>
        <option value="auto">Automatic</option><option value="top">Top</option><option value="center">Centre</option><option value="bottom">Bottom</option>
      </select></label>
      <label>Words per caption<input type="number" min={1} max={12} value={captions.max_words} onChange={(e) => patchCaptions({max_words: Number(e.target.value)})}/></label>
      <label className="check"><input type="checkbox" checked={captions.uppercase} onChange={(e) => patchCaptions({uppercase: e.target.checked})}/>CAPITAL letters</label>
      <label>Zoom punch-in: {zoom.toFixed(2)}×<input type="range" min={1} max={1.6} step={0.05} value={zoom} onChange={(e) => setZoom(Number(e.target.value))}/></label>
      <label>Music volume: {Math.round(music.volume * 100)}%<input type="range" min={0} max={1} step={0.02} value={music.volume}
        onChange={(e) => setMusic({...music, volume: Number(e.target.value)})}/></label>
      <label className="check"><input type="checkbox" checked={music.duck_under_speech}
        onChange={(e) => setMusic({...music, duck_under_speech: e.target.checked})}/>Lower music while you talk</label>
      <button type="submit" className="primary">Save style</button>
    </fieldset>
    {state && <p className={state === "Saved." ? "feedback" : "error"} role="status">{state}</p>}
  </form>;
}

function ReelTypes({data, post}: {data: ReelsData; post: Post}) {
  const [name, setName] = useState("");
  const [reference, setReference] = useState("");
  const [editing, setEditing] = useState("");
  const [failure, setFailure] = useState("");
  const running = data.tasks.filter((task) => task.status !== "done");

  async function create(event: FormEvent) {
    event.preventDefault();
    setFailure("");
    try {
      await post("owner/reels/type", {name, ...(reference ? {reference} : {})});
      setName("");
      setReference("");
    } catch (caught) {
      setFailure(problem(caught));
    }
  }

  return <Panel title="Reel types">
    <form className="fields inline-form" onSubmit={create}>
      <fieldset>
        <label>Name<input value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} placeholder="Talking tip"/></label>
        <label>Copy the style of<select value={reference} onChange={(e) => setReference(e.target.value)}>
          <option value="">Nothing (start from defaults)</option>
          {data.media.style.map((path) => <option key={path} value={path}>{fileName(path)}</option>)}
        </select></label>
        <button type="submit" className="primary">{reference ? "Study reel and create" : "Create blank type"}</button>
        <FolderButton kind="style" post={post}/>
      </fieldset>
      {failure && <p className="error" role="alert">{failure}</p>}
    </form>
    {running.map((task) => <p key={task.id} className={task.status === "failed" ? "error" : "muted"} role="status">
      {task.status === "failed" ? `Could not study “${task.name}”: ${task.error}` : `Studying the reference for “${task.name}”…`}
    </p>)}
    {data.types.length === 0 ? <Empty>No reel types yet.</Empty> : <ul className="rows">{data.types.map((type) =>
      <li key={type.id} className="row-detail">
        <div className="row">
          <div><strong>{type.name}</strong>
            <p>{type.recipe.layout.kind === "split" ? `Split (${type.recipe.layout.generated_region})` : "Full screen"} · captions {type.recipe.captions.size}px
              · {type.recipe.target_seconds.min}–{type.recipe.target_seconds.max}s{type.reference_paths?.length ? ` · from ${fileName(type.reference_paths[0])}` : ""}</p></div>
          <button type="button" className="secondary" aria-expanded={editing === type.id}
            onClick={() => setEditing(editing === type.id ? "" : type.id)}>{editing === type.id ? "Close" : "Edit style"}</button>
        </div>
        {editing === type.id && <RecipeEditor key={type.revision} type={type} post={post}/>}
      </li>)}</ul>}
  </Panel>;
}
