import { useRef, useState } from "react";
import { scopeValues, type Evidence, type Finding, type Mutate, type Scope, type ViewData } from "./api";
import { ActionForm, Disclosure, Empty, Panel, Status } from "./components";

const blank = {source: "", claim: ""};

function EvidenceFields({evidence = [], optional = false}: {evidence?: Evidence[]; optional?: boolean}) {
  const [rows, setRows] = useState(() => (evidence.length ? evidence : [blank]).map((entry, id) => ({...entry, id})));
  const next = useRef(rows.length);
  return <div className="evidence-fields">
    {rows.map(({id, source, claim}, index) => <div className="evidence-entry" key={id}>
      <label>Source {index + 1}<input name={`source-${id}`} defaultValue={source} maxLength={2048}
        placeholder="HTTPS URL or workspace file" required={!optional}/></label>
      <label>Supported claim {index + 1}<textarea name={`claim-${id}`} defaultValue={claim} maxLength={2000} rows={2} required={!optional}/></label>
      {rows.length > 1 && <button className="secondary" type="button"
        onClick={() => setRows((current) => current.filter((row) => row.id !== id))}>Remove source {index + 1}</button>}
    </div>)}
    <button className="secondary" type="button" disabled={rows.length >= 20}
      onClick={() => setRows([...rows, {...blank, id: next.current++}])}>Add evidence source</button>
  </div>;
}

function readEvidence(values: Record<string, string>): Evidence[] {
  return Object.keys(values).filter((name) => name.startsWith("source-")).map((name) => ({
    source: values[name], claim: values[`claim-${name.slice(7)}`],
  })).filter(({source, claim}) => source.trim() || claim.trim());
}

function FindingRow({finding, context, mutate}: {finding: Finding; context: Record<string, string>; mutate: Mutate}) {
  return <li className="row-detail">
    <div className="row"><strong>{finding.topic}</strong><Status value={finding.status}/></div>
    <p>{finding.summary}</p>
    <ul className="evidence">{finding.evidence?.map(({claim, source}, index) =>
      <li key={index}>{claim}<p className="wrappable">{source}</p></li>)}</ul>
    {finding.review_note && <p>Review note · {finding.review_note}</p>}
    <Disclosure label="Review finding">
      <ActionForm key={finding.revision} submit="Save research review" preserve onSave={(values) =>
        mutate(`owner/research/${finding.id}/review`, {
          ...context, revision: finding.revision, outcome: values.outcome, note: values.note, evidence: readEvidence(values),
        })}>
        <label>Outcome<select name="outcome" defaultValue={finding.status === "needs_evidence" ? "needs_evidence" : "reviewed"}>
          <option value="reviewed">Reviewed</option><option value="needs_evidence">Needs evidence</option>
        </select></label>
        <label>Review note<textarea name="note" rows={2} required maxLength={2000} defaultValue={finding.review_note}/></label>
        <EvidenceFields evidence={finding.evidence} optional/>
      </ActionForm>
    </Disclosure>
  </li>;
}

export function ResearchDesk({data, scope, mutate}: {data: ViewData; scope: Scope; mutate: Mutate}) {
  const context = scopeValues(scope);
  const findings = data.research || [];
  const ideas = data.ideas || [];
  const reviewed = findings.filter((item) => item.status === "reviewed");
  if (!scope.brand_id) return <Panel title="Research & ideas"><Empty>Select a brand to capture research.</Empty></Panel>;
  return <div className="two-col">
    <Panel title="Research findings">
      <Disclosure label="Capture research">
        <ActionForm submit="Save finding" onSave={(values) => mutate("owner/research", {
          ...context, topic: values.topic, summary: values.summary, evidence: readEvidence(values),
        })}>
          <label>Topic<input name="topic" required maxLength={200}/></label>
          <label>Finding summary<textarea name="summary" rows={3} required maxLength={6000}/></label>
          <EvidenceFields/>
        </ActionForm>
      </Disclosure>
      {findings.length ? <ul className="rows">{findings.map((finding) =>
        <FindingRow key={finding.id} finding={finding} context={context} mutate={mutate}/>)}</ul>
        : <Empty>No findings in this scope.</Empty>}
    </Panel>
    <Panel title="Content ideas">
      <Disclosure label="Capture an idea">
        <ActionForm submit="Save idea" onSave={(values) => mutate("owner/idea", {...context, ...values})}>
          <label>Idea title<input name="title" required maxLength={200}/></label>
          <label>Angle<textarea name="angle" rows={3} maxLength={2000}/></label>
        </ActionForm>
      </Disclosure>
      {ideas.length ? <ul className="rows">{ideas.map((idea) => {
        const eligible = reviewed.filter((finding) => !finding.project_id || finding.project_id === idea.project_id);
        return <li key={idea.id} className="row-detail">
        <div className="row"><div><strong>{idea.title}</strong><p>{idea.angle}</p></div><Status value={idea.status}/></div>
        {idea.status !== "promoted" && <Disclosure label="Select idea">
          <ActionForm key={idea.revision} submit="Save selection" preserve onSave={(values) =>
            mutate(`owner/idea/${idea.id}/select`, {
              ...context, revision: idea.revision, note: values.note,
              research_ids: eligible.filter((finding) => values[`research-${finding.id}`]).map((finding) => finding.id),
            })}>
            <label>Selection note<textarea name="note" rows={2} required maxLength={2000} defaultValue={idea.selection_note}/></label>
            {eligible.map((finding) => <label className="check-label" key={finding.id}>
              <input name={`research-${finding.id}`} type="checkbox" defaultChecked={idea.research_ids?.includes(finding.id)}/>
              {finding.topic}
            </label>)}
          </ActionForm>
        </Disclosure>}
      </li>; })}</ul> : <Empty>No ideas in this scope.</Empty>}
    </Panel>
  </div>;
}
