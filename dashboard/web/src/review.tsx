import { useEffect, useState } from "react";
import { request, scopeValues, type Item, type Scope } from "./api";
import { Disclosure, human, problem, when } from "./components";

type CopyField = "title" | "hook" | "body" | "caption" | "cta" | "asset_paths";
type SavedVersion = { revision: number; created_at: string; copy: Record<CopyField, string | string[]> };
type Preview = { sha256: string; image?: string; text?: string; video?: string };
const fields: CopyField[] = ["title", "hook", "body", "caption", "cta", "asset_paths"];

function valueText(value: string | string[] | undefined) {
  return Array.isArray(value) ? value.join("\n") : value || "";
}

export function VersionComparison({item, scope}: {item: Item; scope: Scope}) {
  const [versions, setVersions] = useState<SavedVersion[]>();
  const [selected, setSelected] = useState<number>();
  const [error, setError] = useState("");
  const query = new URLSearchParams({...scopeValues(scope), revision: String(item.revision)}).toString();
  useEffect(() => {
    const controller = new AbortController();
    request<{versions: SavedVersion[]}>(`owner/content/${item.id}/history?${query}`, {signal: controller.signal})
      .then(({versions}) => {setVersions(versions); setSelected(versions[0]?.revision);})
      .catch((caught) => {if (!controller.signal.aborted) setError(problem(caught));});
    return () => controller.abort();
  }, [item.id, query]);
  const before = versions?.find((version) => version.revision === selected);
  const changes = before ? fields.filter((field) => valueText(before.copy[field]) !== valueText(item[field])) : [];
  return <Disclosure label="Compare saved versions">
    {error && <p className="error" role="alert">{error}</p>}
    {!versions && !error && <p role="status">Loading saved versions…</p>}
    {versions?.length === 0 && <p className="muted">There are no earlier saved versions for this item.</p>}
    {before && <>
      <label>Earlier version<select value={selected} onChange={(event) => setSelected(Number(event.target.value))}>
        {versions?.map((version) => <option key={version.revision} value={version.revision}>
          Version {version.revision} · {when(version.created_at)}
        </option>)}
      </select></label>
      <p className="muted comparison-note">Comparing with current saved version {item.revision}. File paths are compared here. Use previews to inspect current file contents.</p>
      {changes.length === 0 ? <p className="muted">The saved fields match.</p> : <dl className="comparison">
        {changes.map((field) => <div key={field}>
          <dt>{field === "cta" ? "Call to action" : human(field)}</dt>
          <dd><section><strong>Earlier</strong><p>{valueText(before.copy[field]) || "Empty"}</p></section>
            <section><strong>Current</strong><p>{valueText(item[field]) || "Empty"}</p></section></dd>
        </div>)}
      </dl>}
    </>}
  </Disclosure>;
}

export function AssetPreviews({itemId, revision, scope, assets}: {
  itemId: string; revision: number; scope: Scope; assets: {path: string; sha256?: string}[];
}) {
  const [selected, setSelected] = useState<number>();
  const [loaded, setLoaded] = useState<Preview>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = selected === undefined ? undefined : assets[selected];
  const query = new URLSearchParams({
    ...scopeValues(scope), revision: String(revision), ...(active?.sha256 ? {sha256: active.sha256} : {}),
  }).toString();
  useEffect(() => {
    if (selected === undefined) return;
    const controller = new AbortController();
    setBusy(true);
    setError("");
    setLoaded(undefined);
    request<Preview>(`owner/content/${itemId}/asset/${selected}?${query}`, {signal: controller.signal})
      .then(setLoaded)
      .catch((caught) => {if (!controller.signal.aborted) setError(problem(caught));})
      .finally(() => {if (!controller.signal.aborted) setBusy(false);});
    return () => controller.abort();
  }, [itemId, query, selected]);
  if (!assets.length) return null;
  return <section className="asset-preview" aria-label="Asset previews">
    <h3>Attached assets</h3>
    <div className="asset-buttons">{assets.map((asset, index) => <button key={`${index}:${asset.path}`}
      type="button" className="secondary" aria-pressed={selected === index} onClick={() => setSelected(index)}>
      {asset.path}
    </button>)}</div>
    {busy && <p role="status">Loading preview…</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {loaded && <figure>
      {loaded.video ? <video className="reel-video" controls preload="metadata" src={`/api/${loaded.video}?${query}`}>Your browser cannot play this reel.</video>
        : loaded.image ? <img src={loaded.image} alt={`Preview of ${active?.path}`}/> : <pre>{loaded.text}</pre>}
      <figcaption>SHA-256 <code>{loaded.sha256}</code></figcaption>
    </figure>}
    <p className="muted">Open unsupported files directly from the workspace before approval.</p>
  </section>;
}
