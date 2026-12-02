import { useState, type FormEvent, type ReactNode, type Ref } from "react";

export const human = (value: string) => value.replaceAll("_", " ");
export const when = (value: string) => new Date(value).toLocaleString([], {dateStyle: "medium", timeStyle: "short"});
export const iso = (value: string) => value ? new Date(value).toISOString() : undefined;
export const lines = (value: string) => value.split(/[,\n]/).map((line) => line.trim()).filter(Boolean);
export const problem = (error: unknown) => error instanceof Error ? error.message : "The operation could not be completed.";

export function Icon({name}: {name: string}) {
  return <span className={`icon icon-${name}`} aria-hidden="true"/>;
}

export function Status({value}: {value: string}) {
  return <span className={`status status-${value.replaceAll(" ", "_")}`}>{human(value)}</span>;
}

export function Empty({children}: {children: ReactNode}) {
  return <p className="empty">{children}</p>;
}

export function Panel({title, children, action}: {title: string; children: ReactNode; action?: ReactNode}) {
  return <section className="panel"><div className="panel-heading"><h2>{title}</h2>{action}</div>{children}</section>;
}

export function ActionForm({children, submit, onSave, preserve = false, disabled = false}: {
  children: ReactNode; submit: string; onSave: (values: Record<string, string>) => Promise<void>;
  preserve?: boolean; disabled?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function handle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries([...new FormData(form)].map(([name, value]) => [name, String(value)]));
    setBusy(true);
    setError("");
    try {
      await onSave(values);
      if (!preserve) form.reset();
    } catch (caught) {
      setError(problem(caught));
    } finally {
      setBusy(false);
    }
  }
  return <form className="fields" onSubmit={handle}>
    <fieldset disabled={busy || disabled}>{children}
      <button type="submit" className="primary">{busy ? "Saving…" : submit}</button>
    </fieldset>
    {error && <p className="error" role="alert">{error}</p>}
  </form>;
}

export function Disclosure({label, children, initiallyOpen, detailsRef}: {
  label: string; children: ReactNode; initiallyOpen?: boolean; detailsRef?: Ref<HTMLDetailsElement>;
}) {
  return <details className="disclosure" ref={detailsRef} open={initiallyOpen || undefined}>
    <summary>{label}</summary><div className="disclosure-body">{children}</div>
  </details>;
}
