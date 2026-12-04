import { useEffect, useState } from "react";
import { post, useResource } from "./live";
import { AppointmentDateFields, clinicDate, Data, Form, scheduledAt, type Props } from "./workflow";

type Turnover = {
  id: number; bed: string; ward: string; status: string; can_clean: boolean; assignee_name: string | null;
  started_at: string | null; started_by: string | null; finished_at: string | null; finished_by: string | null;
};
type Staff = { user_id: number; user__username: string };
type HousekeepingData = { tasks: Turnover[]; staff: Staff[]; may_assign: boolean };
type HandoverData = {
  tasks: {
    id: number; title: string; notes: string; ward: string; department: string; shift: string; shift_date: string;
    owner: string; author: string; due_at: string; acknowledged_at: string | null;
    acknowledged_by: string | null; completed_at: string | null; overdue: boolean; can_update: boolean;
  }[];
  owners: Staff[]; wards: string[];
};

const time = (value: string) => new Date(value).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) + " IST";

function StaffOptions({ staff }: { staff: Staff[] }) {
  return <><option value="">Select staff member</option>{staff.map((row) =>
    <option key={row.user_id} value={row.user_id}>{row.user__username}</option>)}</>;
}

export function Housekeeping({ scope, revision, refresh }: Props) {
  const path = scope + "operations/housekeeping/";
  const data = useResource<HousekeepingData>(path, revision);
  return <section className="panel"><h2>Bed cleaning worklist</h2>
    <Data state={data}>{({ tasks, staff, may_assign }) => !tasks.length ? <p>No cleaning tasks.</p> :
      <div className="workflow-rule-grid">{tasks.map((row) => <article className="panel" key={row.id}>
        <h3>{row.ward} · {row.bed}</h3>
        <p>{({ awaiting: "Awaiting cleaning", cleaning: "Cleaning", ready: "Ready for admission" } as Record<string, string>)[row.status]}</p>
        <p>Assignee: {row.assignee_name ?? "Unassigned"}</p>
        {row.started_at && <p>Started by {row.started_by} · {time(row.started_at)}</p>}
        {row.finished_at && <p>Cleared by {row.finished_by} · {time(row.finished_at)}</p>}
        {row.status === "awaiting" && may_assign && <Form label="Assign cleaning" submit={async (form) => {
          await post(path + `${row.id}/`, { action: "assign", ...Object.fromEntries(form) });
          refresh(); return "Cleaning assigned.";
        }}><label>Housekeeper<select name="assignee" required><StaffOptions staff={staff} /></select></label></Form>}
        {row.status !== "ready" && row.can_clean && <Form label={row.status === "awaiting" ? "Start cleaning" : "Mark ready"}
          submit={async () => {
            await post(path + `${row.id}/`, { action: row.status === "awaiting" ? "start" : "ready" });
            refresh(); return "Bed status updated.";
          }} />}
      </article>)}</div>}</Data>
  </section>;
}

const shifts = [["day", "Day"], ["evening", "Evening"], ["night", "Night"]];

export function Handover({ scope, departments, revision, refresh }: Props) {
  const root = scope + "operations/handover/";
  const [query, filter] = useState("");
  const data = useResource<HandoverData>(root + query, revision);
  return <Data state={data}>{({ tasks, owners, wards }) => <>
    <section className="panel"><h2>Shift handover</h2>
      <form className="clinic-form" onSubmit={(event) => {
        event.preventDefault();
        const fields = new URLSearchParams();
        for (const [key, value] of new FormData(event.currentTarget)) {
          if (typeof value === "string" && value) fields.set(key, value);
        }
        filter("?" + fields.toString());
      }}>
        <div className="desk-filters">
          <label>Shift date<input type="date" name="date" defaultValue={clinicDate()} required /></label>
          <label>Shift<select name="shift"><option value="">All shifts</option>
            {shifts.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
          <label>Department<select name="department"><option value="">All departments</option>
            {departments.map(({id, name}) => <option key={id} value={id}>{name}</option>)}</select></label>
          <label>Ward<select name="ward"><option value="">All wards</option>
            {wards.map((ward) => <option key={ward}>{ward}</option>)}</select></label>
        </div>
        <button className="action">Apply filters</button>
      </form>
      <Form label="Record handover" reset submit={async (form) => {
        await post(root, {...Object.fromEntries(form), due_at: scheduledAt(form)});
        refresh(); return "Handover recorded.";
      }}>
        <label>Task title<input name="title" required maxLength={150} /></label>
        <label>Notes<textarea name="notes" maxLength={1000} /></label>
        <label>Outgoing shift<select name="shift">{shifts.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
        <label>Outgoing shift date<input type="date" name="shift_date" defaultValue={clinicDate()} required /></label>
        <label>Department<select name="department" required><option value="">Select department</option>
          {departments.map(({id, name}) => <option key={id} value={id}>{name}</option>)}</select></label>
        <label>Ward<select name="ward"><option value="">No ward</option>{wards.map((ward) => <option key={ward}>{ward}</option>)}</select></label>
        <label>Incoming owner<select name="owner" required><StaffOptions staff={owners} /></select></label>
        <fieldset><legend>Due time</legend><AppointmentDateFields /></fieldset>
      </Form>
    </section>
    <section className="panel workflow-settings"><h2>Handover tasks</h2>
      <p>Open tasks carry into later shifts. Complete them after acknowledgment.</p>
      <div className="workflow-rule-grid">{tasks.map((row) => <article className="panel" key={row.id}>
        <h3>{row.title}</h3><p>{row.shift_date} · {row.shift} · {row.department}{row.ward && ` · ${row.ward}`}</p>
        <p>From {row.author} · Owner {row.owner}</p><p>Due {time(row.due_at)}{row.overdue && " · Overdue"}</p>
        <p>{row.notes}</p>
        {row.acknowledged_at && <p>Acknowledged by {row.acknowledged_by} · {time(row.acknowledged_at)}</p>}
        {row.completed_at ? <p>Completed · {time(row.completed_at)}</p> : row.can_update && <Form
          label={row.acknowledged_at ? "Complete task" : "Acknowledge handover"} submit={async () => {
            await post(root + `${row.id}/`, {action: row.acknowledged_at ? "complete" : "acknowledge"});
            refresh(); return "Task updated.";
          }} />}
      </article>)}</div>
      {!tasks.length && <p>No tasks for these filters.</p>}
    </section>
  </>}</Data>;
}

export function StationLauncher({scope, departments, page}: Props) {
  const [url, setUrl] = useState("");
  const mode = page === "opd-display" ? "display" : "kiosk";
  return <section className="panel">
    <h2>{mode === "display" ? "Start a waiting-room display" : "Start patient self-check-in"}</h2>
    <p>Open the 12-hour station link in a separate browser profile on the shared device.</p>
    {mode === "kiosk" && <p>Issue a QR code or booking reference from Appointments. At the kiosk, patients also enter their date of birth.</p>}
    <Form label="Create station link" submit={async (form) => {
      const result = await post<{ station: string }>(scope + "opd/station/", {mode, ...Object.fromEntries(form)});
      const [, organization, , facility] = scope.split("/");
      setUrl(`?station=${mode}&organization=${organization}&facility=${facility}#${result.station}`);
      return "Station link created.";
    }}>
      {mode === "display" && <>
        <label>Queue<select name="department" required><option value="">Select department</option>
          {departments.map(({id, name}) => <option key={id} value={id}>{name}</option>)}</select></label>
        <label>Room or counter label<input name="room" maxLength={60} /></label>
      </>}
    </Form>
    {url && <div className="row-actions"><a className="action primary" href={url} target="_blank" rel="noreferrer">Open station</a>
      <label>Station link<input aria-label="Station link" readOnly value={new URL(url, location.href).href}
        onFocus={(event) => event.currentTarget.select()} /></label></div>}
  </section>;
}

export function PublicStation({ params }: { params: URLSearchParams }) {
  const mode = params.get("station");
  const organization = params.get("organization");
  const facility = params.get("facility");
  const path = `organizations/${organization}/facilities/${facility}/opd/`;
  const station = location.hash.slice(1);
  const [token, setToken] = useState<{ token: string; queue: string }>();
  const [error, setError] = useState("");
  const [display, setDisplay] = useState<{ queue: string; tokens: {token: string; room: string; status: string}[] }>();
  useEffect(() => {
    if (!token) return;
    const timer = window.setTimeout(() => setToken(undefined), 30000);
    return () => window.clearTimeout(timer);
  }, [token]);
  useEffect(() => {
    if (mode !== "display") return;
    let mounted = true;
    async function poll() {
      try {
        const current = await post<NonNullable<typeof display>>(path + "display/", {station});
        if (mounted) { setDisplay(current); setError(""); }
      } catch (failure) {
        if (mounted) { setDisplay(undefined); setError(failure instanceof Error ? failure.message : "Display unavailable."); }
      }
    }
    void poll();
    const timer = window.setInterval(poll, 8000);
    return () => { mounted = false; window.clearInterval(timer); };
  }, [mode, path, station]);
  return <main className={mode === "display" ? "opd-tv" : "kiosk-screen"}>
    {mode === "display" ? <>
      <h1>{display?.queue ?? "Waiting-room display"}</h1>
      {error ? <p role="alert">{error}</p> : !display ? <p>Loading queue…</p> : !display.tokens.length ? <p>No active tokens.</p> :
        <div className="opd-token-grid">{display.tokens.map((row) => <article key={row.token}>
          <strong>{row.token}</strong><span>{row.room}</span><small>{row.status}</small>
        </article>)}</div>}
    </> : <section className="panel">
      <h1>Patient self-check-in</h1>
      {token ? <><p>Your OPD token</p><strong className="kiosk-token" role="status">{token.token}</strong>
        <p>{token.queue}</p><button className="action primary" onClick={() => setToken(undefined)}>Done</button></> :
        <Form label="Check in" submit={async (form) => {
          setToken(await post(path + "check-in/", {station, ...Object.fromEntries(form)})); return "";
        }}>
          <label>Booking reference<input name="reference" autoFocus required maxLength={24} autoComplete="off"
            placeholder="Scan with a QR reader or type the code" /></label>
          <label>Date of birth<input name="birth_date" type="date" required /></label>
        </Form>}
      <p>Need help? Ask reception for staff-assisted check-in.</p>
    </section>}
  </main>;
}
