import { useRef, useState } from "react";
import { scopeValues, type Mutate, type Publication, type Scope } from "./api";
import { ActionForm, Disclosure, iso, problem } from "./components";

export const metricNames = ["impressions", "likes", "comments", "shares", "saves", "clicks"];

export function PerformanceFields({reports}: {reports: Publication[]}) {
  return <>
    <label>Publication report<select name="publication_report_id" required>{reports.map((entry) =>
      <option key={entry.id} value={entry.id}>{entry.url || entry.post_id || entry.id}</option>)}</select></label>
    <label>Source URL or workspace file<input name="source" required/></label>
    <div className="field-set">{[["window_start", "Window start"], ["window_end", "Window end"], ["captured_at", "Capture time"]]
      .map(([name, label]) => <label key={name}>{label}<input type="datetime-local" name={name} required/></label>)}</div>
  </>;
}

export function performanceContext(scope: Scope, values: Record<string, string>) {
  return {
    ...scopeValues(scope), publication_report_id: values.publication_report_id, source: values.source,
    captured_at: iso(values.captured_at), window_start: iso(values.window_start), window_end: iso(values.window_end),
  };
}

export function ImportPerformance({reports, scope, mutate}: {reports: Publication[]; scope: Scope; mutate: Mutate}) {
  const text = useRef<HTMLTextAreaElement>(null);
  const [error, setError] = useState("");
  return <Disclosure label="Import performance CSV">
    <ActionForm submit="Import snapshot" onSave={(values) => mutate("owner/performance/import", {
      ...performanceContext(scope, values), csv_text: values.csv_text,
    })}>
      <PerformanceFields reports={reports}/>
      <p className="muted">Import one snapshot per file. Use the header <code>metric,count</code> and one row per metric.</p>
      <label>Load CSV file<input type="file" accept=".csv,text/csv" onChange={async (event) => {
        const file = event.currentTarget.files?.[0];
        if (!file) return;
        setError("");
        try {
          if (file.size > 8192) throw new Error("Use a CSV file of up to 8 KB.");
          if (text.current) text.current.value = await file.text();
        } catch (caught) {setError(problem(caught));}
      }}/></label>
      {error && <p className="error" role="alert">{error}</p>}
      <label>CSV contents<textarea name="csv_text" ref={text} maxLength={8192} rows={5} required
        placeholder={"metric,count\nimpressions,120\nlikes,0"}/></label>
    </ActionForm>
  </Disclosure>;
}
