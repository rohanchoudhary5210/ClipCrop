import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import {
  ApiError, request, scopeValues, type BrainName, type Effect, type ReelJob, type ReelSource, type ReelType, type ReelsData, type Recipe, type Scope,
} from "./api";
import {
  NUDGE, cutWords, draftFor, keepWords, keptMask, nudge, removeSegment, sentences, totalSeconds, type Segment,
} from "./cut";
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
  if (job.step === "effects" && inProgress(job)) return "Adding effects";
  if (job.step === "cut" && inProgress(job)) return "Rendering your cut";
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
      <Jobs data={data} post={post} query={query}/>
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

function JobRow({job, data, post, query}: {job: ReelJob; data: ReelsData; post: Post; query: string}) {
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
    {job.edit_error && <p className="error">{job.edit_error}</p>}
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
    {(job.status === "done" || job.status === "failed") && job.plan_path && <CutEditor job={job} post={post} query={query}/>}
    {job.video_url && <EffectsPanel job={job} data={data} post={post} query={query}/>}
  </li>;
}

type Words = {words: {text: string; start: number; end: number}[]; duration: number};
const round = (value: number) => Math.round(value * 100) / 100;

function EffectsPanel({job, data, post, query}: {job: ReelJob; data: ReelsData; post: Post; query: string}) {
  const [rows, setRows] = useState<Effect[]>(job.effects ?? []);
  const [focused, setFocused] = useState(0);
  const [words, setWords] = useState<Words>();
  const [taskId, setTaskId] = useState("");
  const [note, setNote] = useState("");
  const catalog = data.effects;
  const items = catalog.available ? catalog.items : [];
  const fps = data.types.find((t) => t.id === job.reel_type_id)?.recipe.fps ?? 30;
  const task = data.tasks.find((t) => t.id === taskId);
  const base = `owner/reels/job/${job.id}`;
  const endFrom = (start: number) => round(Math.min(start + 2.5, words?.duration ?? start + 2.5));

  function load(open: boolean) {
    if (open && !words) request<Words>(`${base}/words?${query}`).then(setWords, (e) => setNote(problem(e)));
  }
  const change = (index: number, patch: Partial<Effect>) => setRows(rows.map((row, i) => i === index ? {...row, ...patch} : row));
  const move = (index: number, by: number) => {
    const next = [...rows];
    [next[index], next[index + by]] = [next[index + by], next[index]];
    setRows(next);
    setFocused(index + by);
  };
  const add = () => {
    const start = round(Math.min(Math.max((words?.duration ?? 1) - 0.5, 0), rows.at(-1)?.end ?? 0));
    setRows([...rows, {fx: items[0]?.name ?? "", start, end: endFrom(start), options: {}}]);
    setFocused(rows.length);
  };
  const pick = (start: number) => {
    if (rows[focused]) change(focused, {start: round(start), end: endFrom(start)});
  };
  const send = (path: string) => {
    setNote("");
    const effects = rows.map(({text, ...row}) => text ? {...row, text} : row);
    return post(`${base}/${path}`, {effects}).catch((e) => {setNote(problem(e)); return undefined;});
  };

  return <details className="disclosure effects" onToggle={(e) => load(e.currentTarget.open)}>
    <summary>Effects{(job.effects_applied?.length ?? 0) > 0 && ` · ${job.effects_applied?.length} applied`}</summary>
    <fieldset disabled={!catalog.available}>
      {!catalog.available && <p className="muted">{catalog.detail}</p>}
      {job.effects_error && <p className="error">{job.effects_error}</p>}
      {fps > 30 && <p className="muted">Effects render at 30 fps.</p>}
      {rows.length > 0 && job.effects_applied === null && (job.revisions?.length ?? 0) > 0 &&
        <p className="muted">The edit changed. Check the effect times, then apply again.</p>}
      {words && <div className="word-strip" aria-label="Words: click one to time the selected effect">
        {words.words.map((word, i) => <button type="button" key={i} className="subtle" onClick={() => pick(word.start)}
          title={`${word.start.toFixed(1)} s`}>{word.text}</button>)}
      </div>}
      <ol className="effect-rows">
        {rows.map((row, index) => {
          const item = items.find((i) => i.name === row.fx);
          const label = `effect ${index + 1} (${row.fx})`;
          return <li key={index} className={index === focused ? "effect-row focused" : "effect-row"} onFocus={() => setFocused(index)}>
            <label className="compact">Effect<select value={row.fx} title={item?.description}
              onChange={(e) => change(index, {fx: e.target.value, options: {}})}>
              {!item && <option value={row.fx}>{row.fx}</option>}
              {items.map((i) => <option key={i.name} value={i.name} title={i.description}>{i.name}</option>)}
            </select></label>
            <label className="compact">Start<input type="number" step={0.1} min={0} value={row.start}
              onChange={(e) => change(index, {start: Number(e.target.value)})}/></label>
            <label className="compact">End<input type="number" step={0.1} min={0} value={row.end}
              onChange={(e) => change(index, {end: Number(e.target.value)})}/></label>
            {item?.options.includes("text") && <label className="compact grow">Text<input value={row.text ?? ""} maxLength={200}
              onChange={(e) => change(index, {text: e.target.value})}/></label>}
            {item?.options.filter((o) => o !== "text").map((option) => <label key={option} className="compact option">{option}
              <input value={row.options[option] ?? ""} maxLength={200} onChange={(e) => {
                const options = {...row.options, [option]: e.target.value};
                if (!e.target.value) delete options[option];
                change(index, {options});
              }}/></label>)}
            <span className="row-buttons">
              <button type="button" className="subtle" disabled={index === 0} aria-label={`Move ${label} up`}
                onClick={() => move(index, -1)}>↑</button>
              <button type="button" className="subtle" disabled={index === rows.length - 1} aria-label={`Move ${label} down`}
                onClick={() => move(index, 1)}>↓</button>
              <button type="button" className="subtle" aria-label={`Remove ${label}`}
                onClick={() => {setRows(rows.filter((_, i) => i !== index)); setFocused(0);}}>✕</button>
            </span>
          </li>;
        })}
      </ol>
      <div className="job-actions">
        <button type="button" className="subtle" disabled={rows.length >= 20} onClick={add}>+ Add effect</button>
        <button type="button" className="secondary" onClick={() => send("effects")}>Save</button>
        <button type="button" className="secondary" disabled={rows.length === 0 || task?.status === "running"}
          onClick={() => send("effects/check").then((r) => {if (r) setTaskId((r as {task_id: string}).task_id);})}>Preview frames</button>
        <button type="button" className="primary" onClick={() => send("effects/apply")}>Apply effects</button>
      </div>
      {task?.status === "running" && <p role="status">Rendering check frames…</p>}
      {task?.status === "failed" && <p className="error">{task.error}</p>}
      {task?.status === "done" && <div className="check-frames">
        {task.images?.map((name) => <img key={name} src={`/api/${base}/check/${name}?${query}&t=${taskId}`}
          alt={`Check frame at ${name.replace(/^check_|\.png$/g, "")} s`}/>)}
      </div>}
      {note && <p className="error" role="alert">{note}</p>}
    </fieldset>
  </details>;
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
const MAX_HISTORY = 100;

function CutEditor({job, post, query}: {job: ReelJob; post: Post; query: string}) {
  const [source, setSource] = useState<ReelSource>();
  const [segments, setSegments] = useState<Segment[]>([]);
  const [past, setPast] = useState<Segment[][]>([]);
  const [future, setFuture] = useState<Segment[][]>([]);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const player = useRef<HTMLVideoElement>(null);
  const transcript = useRef<HTMLDivElement>(null);
  const base = `owner/reels/job/${job.id}`;
  const key = `clipcrop.cut.${job.id}`;
  const clipUrl = (path: string) => `/api/${base}/clip/${source?.clips.find((c) => c.path === path)?.index ?? 0}?${query}`;

  function load(open: boolean) {
    if (!open || source) return;
    request<ReelSource>(`${base}/source?${query}`).then((next) => {
      let stored: unknown = null;
      try {stored = JSON.parse(localStorage.getItem(key) || "null");} catch {/* a broken or blocked draft is ignored */}
      setSource(next);
      setSegments(draftFor(stored, next.segments) ?? next.segments);
    }, (e) => setNote(problem(e)));
  }
  const show = (next: Segment[], nextPast: Segment[][], nextFuture: Segment[][]) => {
    setSegments(next);
    setPast(nextPast);
    setFuture(nextFuture);
    try {localStorage.setItem(key, JSON.stringify({base: source?.segments, segments: next}));} catch {/* autosave is a convenience */}
  };
  const change = (next: Segment[]) => {
    if (next !== segments) show(next, [...past, segments].slice(-MAX_HISTORY), []);
  };
  const undo = () => {if (past.length) show(past[past.length - 1], past.slice(0, -1), [segments, ...future]);};
  const redo = () => {if (future.length) show(future[0], [...past, segments].slice(-MAX_HISTORY), future.slice(1));};

  function selection() {
    const picked = window.getSelection();
    if (!picked || picked.isCollapsed || !picked.rangeCount || !transcript.current) return null;
    const range = picked.getRangeAt(0);
    // A drag that stops at the very start of the next word, or starts at the very end of one, does not pick that word.
    const touchesOnly = (s: HTMLElement) =>
      ((range.endContainer === s || range.endContainer === s.firstChild) && range.endOffset === 0) ||
      ((range.startContainer === s || range.startContainer === s.firstChild) &&
        range.startOffset >= (range.startContainer === s ? s.childNodes.length : s.textContent?.length ?? 0));
    const spans = [...transcript.current.querySelectorAll<HTMLElement>("span[data-word]")]
      .filter((s) => range.intersectsNode(s) && !touchesOnly(s));
    if (!spans.length) return null;
    if (spans.some((s) => s.dataset.clip !== spans[0].dataset.clip)) {
      setNote("Select words from one clip at a time.");
      return null;
    }
    const clip = source?.clips[Number(spans[0].dataset.clip)];
    return clip ? {clip, from: Number(spans[0].dataset.word), to: Number(spans[spans.length - 1].dataset.word)} : null;
  }
  const act = (cut: boolean) => {
    const picked = selection();
    if (!picked) return;
    setNote("");
    change(cut ? cutWords(segments, picked.clip, picked.from, picked.to) : keepWords(segments, picked.clip, picked.from, picked.to));
  };
  function keys(event: KeyboardEvent) {
    const mod = event.ctrlKey || event.metaKey;
    if (mod && event.key.toLowerCase() === "z") {event.preventDefault(); if (event.shiftKey) redo(); else undo(); return;}
    if (mod && event.key.toLowerCase() === "y") {event.preventDefault(); redo(); return;}
    if ((event.target as HTMLElement).closest("button, input, a, summary, video")) return;
    if (event.key === "Delete" || event.key === "Backspace") {event.preventDefault(); act(true);}
    if (event.key === "Enter") {event.preventDefault(); act(false);}
  }
  const play = (segment: Segment) => {
    if (!player.current) return;
    player.current.src = `${clipUrl(segment.clip)}#t=${segment.in},${segment.out}`;
    player.current.play().catch(() => undefined);
  };
  async function save() {
    setSaving(true);
    setNote("");
    try {
      await post(`${base}/cut`, {segments});
      try {localStorage.removeItem(key);} catch {/* nothing to clear */}
    } catch (caught) {
      setNote(problem(caught));
    } finally {
      setSaving(false);
    }
  }

  const total = totalSeconds(segments);
  const blocked = !source ? "" : segments.length === 0 ? "Keep at least one piece." :
    total > source.limit ? `Longer than this reel type allows (max ${clock(source.limit)}).` : "";
  return <details className="disclosure cut" onToggle={(e) => load(e.currentTarget.open)}>
    <summary>Edit cut</summary>
    <div className="disclosure-body" onKeyDown={keys}>
      {!source ? (note ? <p className="error" role="alert">{note}</p> : <p role="status">Loading the transcript…</p>) : <>
        <div className="cut-head">
          <strong>{clock(total)} / max {clock(source.limit)}</strong>
          <button type="button" className="subtle" disabled={!past.length} aria-label="Undo" onClick={undo}>↶</button>
          <button type="button" className="subtle" disabled={!future.length} aria-label="Redo" onClick={redo}>↷</button>
        </div>
        <ol className="cut-strip" aria-label="Pieces in order">
          {segments.map((segment, i) => {
            const clip = source.clips.find((c) => c.path === segment.clip);
            const broll = clip ? !clip.has_audio : false;
            const piece = `piece ${i + 1}`;
            return <li key={i} className="cut-tile">
              <video muted preload="metadata" src={`${clipUrl(segment.clip)}#t=${segment.in}`} aria-hidden="true"/>
              <span>{(segment.out - segment.in).toFixed(1)} s{broll && " · B-roll"}</span>
              <span className="row-buttons">
                <button type="button" className="subtle" aria-label={`Play ${piece}`} onClick={() => play(segment)}>▶</button>
                {broll && <button type="button" className="subtle" aria-label={`Remove ${piece}`}
                  onClick={() => change(removeSegment(segments, i))}>✕</button>}
              </span>
              {(["in", "out"] as const).map((edge) => <span key={edge} className="row-buttons">
                {edge === "in" ? "In" : "Out"}
                <button type="button" className="subtle" aria-label={`Move ${piece} ${edge === "in" ? "start" : "end"} earlier`}
                  onClick={() => change(nudge(segments, i, edge, -NUDGE, source.clips))}>−</button>
                <button type="button" className="subtle" aria-label={`Move ${piece} ${edge === "in" ? "start" : "end"} later`}
                  onClick={() => change(nudge(segments, i, edge, NUDGE, source.clips))}>+</button>
              </span>)}
            </li>;
          })}
        </ol>
        <video ref={player} className="cut-player" controls preload="none">Your browser cannot play this clip.</video>
        <div className="job-actions">
          <button type="button" className="secondary" onMouseDown={(e) => e.preventDefault()} onClick={() => act(true)}>Cut</button>
          <button type="button" className="secondary" onMouseDown={(e) => e.preventDefault()} onClick={() => act(false)}>Keep</button>
          <span className="muted">Select words, then Cut (Delete) or Keep (Enter).</span>
        </div>
        {/* Selecting text does not move focus; focusing here lets Delete, Enter and Ctrl+Z reach the panel. */}
        <div className="cut-transcript" ref={transcript} tabIndex={-1} onMouseUp={() => transcript.current?.focus({preventScroll: true})}>
          {source.clips.filter((clip) => clip.words.length).map((clip) => {
            const kept = keptMask(clip, segments);
            return <section key={clip.index}>
              <h4>{clip.name}</h4>
              {sentences(clip).map(([a, b]) => {
                const all = kept.slice(a, b + 1).every(Boolean);
                return <p key={a} className="cut-line">
                  <input type="checkbox" checked={all} aria-label={`Keep “${clip.words[a].text}…”`}
                    onChange={() => change(all ? cutWords(segments, clip, a, b) : keepWords(segments, clip, a, b))}/>
                  <span>{clip.words.slice(a, b + 1).map((word, j) => <span key={a + j} data-clip={clip.index} data-word={a + j}
                    className={kept[a + j] ? "kept" : "cut"}>{word.text} </span>)}</span>
                </p>;
              })}
            </section>;
          })}
        </div>
        <div className="job-actions">
          <button type="button" className="primary" disabled={Boolean(blocked) || saving} onClick={save}>
            {saving ? "Saving…" : "Save & render"}</button>
          <button type="button" className="secondary" onClick={() => change(source.ai_segments)}>Reset to AI cut</button>
          <a className="secondary" download href={`/api/${base}/timeline.xml?${query}`}>Download timeline</a>
        </div>
        {blocked && <p className="muted">{blocked}</p>}
        {note && <p className="error" role="alert">{note}</p>}
      </>}
    </div>
  </details>;
}

function Jobs({data, post, query}: {data: ReelsData; post: Post; query: string}) {
  return <Panel title="Jobs">
    <div aria-live="polite">
      {data.jobs.length === 0 ? <Empty>No reels yet.</Empty> :
        <ul className="rows">{data.jobs.map((job) => <JobRow key={job.id} job={job} data={data} post={post} query={query}/>)}</ul>}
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
