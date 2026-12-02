import { useState } from "react";
import { scopeValues, type Event, type Item, type Mutate, type Scope, type ViewData } from "./api";
import { ActionForm, Disclosure, Empty, Panel, Status, human, iso, when } from "./components";

const stages = [
  {name: "Draft", statuses: ["idea", "research", "scripting"]},
  {name: "Review", statuses: ["review", "revision_requested"]},
  {name: "Production", statuses: ["approved", "recording", "editing", "ready"]},
  {name: "Scheduled", statuses: ["scheduled"]},
  {name: "Closed", statuses: ["published", "analyzed", "cancelled", "rejected"]},
];

export function editorialStatus(item: Item) {
  return item.current_approval === false && ["approved", "recording", "editing", "ready", "scheduled"].includes(item.status)
    ? "approval needs review" : item.status;
}

export function ContentBoard({items, selected, choose}: {items: Item[]; selected: string; choose: (item: Item) => void}) {
  if (!items.length) return <Empty>No content in this scope.</Empty>;
  return <div className="kanban" aria-label="Content board">
    {stages.map(({name, statuses}) => {
      const group = items.filter((item) => statuses.includes(editorialStatus(item) === "approval needs review" ? "review" : item.status));
      return <section className="kanban-column" aria-label={name} key={name}>
        <h3>{name}<span>{group.length}</span></h3>
        {group.length ? <ul>{group.map((item) => <li key={item.id}>
          <button className="kanban-card" aria-pressed={selected === item.id} onClick={() => choose(item)}>
            <strong>{item.title}</strong><small>{human(item.platform)} · Rev {item.content_revision}</small>
            <Status value={editorialStatus(item)}/>
          </button>
        </li>)}</ul> : <p className="muted">No items</p>}
      </section>;
    })}
  </div>;
}

type CalendarMode = "week" | "month";
const weekDays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const dateLabel = new Intl.DateTimeFormat(undefined, {dateStyle: "full"});
const shortDate = new Intl.DateTimeFormat(undefined, {month: "short", day: "numeric"});
const timeLabel = new Intl.DateTimeFormat(undefined, {hour: "numeric", minute: "2-digit"});

function dayKey(date: Date) {
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"), String(date.getDate()).padStart(2, "0")].join("-");
}

function daysAfter(date: Date, days: number) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
}

function monday(date: Date) {
  return daysAfter(date, -((date.getDay() + 6) % 7));
}

function dateRange(anchor: Date, mode: CalendarMode) {
  if (mode === "week") return {start: monday(anchor), length: 7};
  const first = new Date(anchor.getFullYear(), anchor.getMonth(), 1);
  const last = new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0);
  return {start: monday(first), length: 7 * Math.ceil((last.getDate() + (first.getDay() + 6) % 7) / 7)};
}

function Slots({slots, context, mutate}: {slots: Event[]; context: Record<string, string>; mutate: Mutate}) {
  if (!slots.length) return <Empty>No visible slots on this date.</Empty>;
  return <ul className="rows">{slots.map((slot) => <li key={slot.id} className="row-detail">
    <div className="row"><div><strong>{slot.title}</strong><p>{when(slot.scheduled_at)}</p></div><Status value={slot.effective_status}/></div>
    {["confirmed", "tentative"].includes(slot.status) && <Disclosure label="Manage slot">
      <ActionForm submit="Update slot" onSave={(input) => mutate(`owner/calendar/${slot.id}`, {...context, ...input, revision: slot.revision})}>
        <label>Action<select name="action">
          {slot.status === "tentative" && <option value="confirm">Confirm with current approval</option>}
          <option value="cancel">Cancel slot</option>
        </select></label>
        <label>Note required when cancelling<input name="note"/></label>
      </ActionForm>
    </Disclosure>}
  </li>)}</ul>;
}

export function PlanningCalendar({data, scope, mutate}: {data: ViewData; scope: Scope; mutate: Mutate}) {
  const [mode, setMode] = useState<CalendarMode>("month");
  const [anchor, setAnchor] = useState(() => new Date());
  const [showCancelled, setShowCancelled] = useState(false);
  const calendar = data.calendar || [];
  const available = (data.content || []).filter((item) => !["published", "analyzed", "cancelled", "rejected"].includes(item.status));
  const context = scopeValues(scope);
  const {start, length} = dateRange(anchor, mode);
  const days = Array.from({length}, (_, index) => daysAfter(start, index));
  const byDay = new Map<string, Event[]>();
  calendar.forEach((event) => {
    if (event.effective_status === "cancelled" && !showCancelled) return;
    const key = dayKey(new Date(event.scheduled_at));
    byDay.set(key, [...(byDay.get(key) || []), event]);
  });
  function move(step: number) {
    setAnchor(mode === "week" ? daysAfter(anchor, 7 * step) : new Date(anchor.getFullYear(), anchor.getMonth() + step, 1));
  }
  const title = mode === "month" ? anchor.toLocaleDateString(undefined, {month: "long", year: "numeric"})
    : `${shortDate.format(start)} – ${shortDate.format(daysAfter(start, 6))}, ${daysAfter(start, 6).getFullYear()}`;
  return <div className="stack">
    <Panel title="Local schedule" action={<div className="switches" aria-label="Calendar layout">
      <button className="secondary" aria-pressed={mode === "week"} onClick={() => setMode("week")}>Week</button>
      <button className="secondary" aria-pressed={mode === "month"} onClick={() => setMode("month")}>Month</button>
    </div>}>
      <div className="calendar-tools">
        <div className="switches"><button className="secondary" onClick={() => move(-1)}>Previous</button>
          <button className="secondary" onClick={() => setAnchor(new Date())}>Today</button>
          <button className="secondary" onClick={() => move(1)}>Next</button></div>
        <h3 aria-live="polite">{title}</h3>
        <label className="check-label"><input type="checkbox" checked={showCancelled}
          onChange={(event) => setShowCancelled(event.target.checked)}/>Show cancelled</label>
      </div>
      <div className="calendar-grid" aria-label={`${mode} calendar`}>
        {weekDays.map((day) => <span className="calendar-weekday" key={day}>{day}</span>)}
        {days.map((day) => {
          const key = dayKey(day);
          const slots = byDay.get(key) || [];
          return <button key={key} className={`calendar-day${mode === "month" && day.getMonth() !== anchor.getMonth() ? " outside-month" : ""}`}
            aria-label={`${dateLabel.format(day)}, ${slots.length} ${slots.length === 1 ? "slot" : "slots"}`} aria-pressed={key === dayKey(anchor)}
            onClick={() => setAnchor(day)}>
            <span className="calendar-number">{day.getDate()}</span>
            <span className="calendar-summary">{slots.length > 0 ? slots.length : ""}</span>
            {slots.slice(0, 2).map((slot) => <span className={`calendar-chip calendar-${slot.effective_status}`} key={slot.id}>
              {timeLabel.format(new Date(slot.scheduled_at))} · {slot.title}
            </span>)}
            {slots.length > 2 && <small>+{slots.length - 2} more</small>}
          </button>;
        })}
      </div>
    </Panel>
    <Panel title={dateLabel.format(anchor)}>
      <Slots slots={byDay.get(dayKey(anchor)) || []} context={context} mutate={mutate}/>
      {available.length > 0 && <Disclosure label="Plan a slot">
        <ActionForm submit="Save tentative slot" preserve onSave={async (input) => {
          await mutate("owner/calendar", {...context, ...input, at: iso(input.at)});
          setAnchor(new Date(input.at));
        }}>
          <label>Content item<select name="content_id" required>{available.map((item) =>
            <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
          <label>Date and time on this device<input key={dayKey(anchor)} type="datetime-local" name="at" defaultValue={`${dayKey(anchor)}T09:00`} required/></label>
          <label>Note<input name="note"/></label>
        </ActionForm>
      </Disclosure>}
    </Panel>
  </div>;
}
