import { useEffect, useState } from "react";
import { patientDisplayName } from "./displayNames";
import { post, useResource } from "./live";
import { clinicDate, Data, type Props } from "./workflow";

const labels = {
  booked: "Confirmed",
  waiting: "Waiting",
  called: "Called",
  in_consultation: "In consultation",
  completed: "Completed",
  cancelled: "Cancelled",
  skipped: "Skipped",
};
type QueueStatus = keyof typeof labels;
type Token = {
  visit: number; token: string; day: string; period: string; status: QueueStatus; at: string;
  serving: string | null; ahead: number | null; wait_minutes: number | null;
};
type PatientToken = Token & { department: string; doctor: string };
type DeskToken = Token & { patient: string; delayed: boolean };
type QueueGroup = { id: number; period: string; department: string; doctor: string; serving: string | null; can_manage: boolean; tokens: DeskToken[] };
type DashboardData = { date: string; today: string; sessions: QueueGroup[]; doctors: { id: number; name: string }[]; counts: Record<string, number> };
const counts = [
  ["appointments", "Appointments"], ["waiting", "Waiting"], ["completed", "Completed"],
  ["delayed", "Delayed"], ["followups", "Upcoming follow-ups"],
  ["pending", "WhatsApp pending"], ["failed", "WhatsApp failed"],
];
const active = new Set<QueueStatus>(["waiting", "called", "in_consultation"]);
const milestones: QueueStatus[] = ["booked", "waiting", "called", "in_consultation", "completed"];

function usePolling() {
  const [revision, update] = useState(0);
  useEffect(() => {
    const poll = () => { if (!document.hidden) update(value => value + 1); };
    const timer = window.setInterval(poll, 12000);
    document.addEventListener("visibilitychange", poll);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", poll);
    };
  }, []);
  return [revision, () => update(value => value + 1)] as const;
}

export function MyLiveToken({ visit, all = false }: { visit?: number; all?: boolean }) {
  const [revision] = usePolling();
  const data = useResource<PatientToken[]>("chart/live-opd/", revision);
  return <section aria-label="My live token">
    <h2>My live token</h2>
    <Data state={data}>{(rows) => {
      const relevant = rows.filter(row => visit === undefined ? all || active.has(row.status) || row.status === "booked" : visit === row.visit);
      return relevant.length ? <div aria-live="polite">{relevant.slice(0, all ? undefined : 2).map(row => <div className="pc-opd-token" key={row.visit}>
        <h3>Token {row.token} <small>{labels[row.status]}</small></h3>
        <p>{row.department} · {row.doctor} · {row.day}</p>
        {milestones.includes(row.status) && <ol className="pc-opd-progress" aria-label="Visit progress">
          {milestones.map((stage, index) => <li key={stage}
            aria-current={stage === row.status ? "step" : undefined}
            data-reached={index <= milestones.indexOf(row.status)}>{labels[stage]}</li>)}
        </ol>}
        {row.ahead !== null && row.wait_minutes !== null && <ul>
          <li>Currently serving {row.serving || "—"}</li>
          <li>Patients ahead {row.ahead}</li>
          <li>{row.wait_minutes ? `Estimated wait ${row.wait_minutes} min` : row.status === "called" ? "Please proceed to the consultation room." : row.status === "in_consultation" ? "Your turn" : "Next in queue"}</li>
        </ul>}
        {row.status === "booked" && row.wait_minutes === null && <p>Live estimates appear on the day of your visit.</p>}
      </div>)}</div> : <p>Your token will appear after reception confirms your appointment.</p>;
    }}</Data>
  </section>;
}

export function OPDAutomation({ scope, departments, roles, open }: Props) {
  const [date, setDate] = useState(clinicDate);
  const [department, setDepartment] = useState("");
  const [doctor, setDoctor] = useState("");
  const [status, setStatus] = useState("");
  const [revision, refresh] = usePolling();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const query = new URLSearchParams({ date });
  Object.entries({ department, doctor, status }).forEach(([key, value]) => { if (value) query.set(key, value); });
  const path = scope + "opd/automation/";
  const desk = useResource<DashboardData>(path + "?" + query, revision);

  async function change(group: QueueGroup, action: string, visit?: number) {
    setBusy(true);
    setError("");
    try {
      await post(path, { session: group.id, action, visit });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not update the queue.");
    } finally {
      setBusy(false);
      refresh();
    }
  }
  return <section className="panel" aria-label="OPD automation">
    <div className="desk-filters">
      <label>Date (IST)<input type="date" value={date} onChange={e => { if (e.target.value) setDate(e.target.value); }} /></label>
      <label>Department<select value={department} onChange={e => setDepartment(e.target.value)}>
        <option value="">All departments</option>
        {departments.map(row => <option value={row.id} key={row.id}>{row.name}</option>)}
      </select></label>
      <label>Doctor<select value={doctor} onChange={e => setDoctor(e.target.value)}>
        <option value="">All doctors</option>
        {desk.value?.doctors.map(row => <option value={row.id} key={row.id}>{row.name}</option>)}
      </select></label>
      <label>Queue status<select value={status} onChange={e => setStatus(e.target.value)}>
        <option value="">All statuses</option>
        {Object.entries(labels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
    </div>
    {error && <p className="live-error" role="alert">{error}</p>}
    <Data state={desk}>{(data) => <>
      <div className="workflow-rule-grid">
        {counts.map(([key, title]) => <div className="metric" key={key}><span>{title}</span><strong>{data.counts[key]}</strong></div>)}
      </div>
      {data.sessions.length ? data.sessions.map(group => {
        const canManage = group.can_manage && data.date === data.today;
        return <section className="schedule-day" key={group.id}>
          <div className="section-header">
            <div><h2>{group.department} · {group.doctor}</h2><p>{group.period} · Currently serving {group.serving || "—"}</p></div>
            {canManage && <button className="action primary" disabled={busy || !!group.serving}
              onClick={() => void change(group, "next")}>Call next patient</button>}
          </div>
          {group.tokens.length ? <div className="clinic-table-wrap"><table className="desk-table">
            <thead><tr>{["Token", "Patient", "Status", "Wait", "Actions"].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
            <tbody>{group.tokens.map(row => <tr key={row.visit}>
              <td>{row.token}</td><td>{patientDisplayName(row.patient)}</td><td>{labels[row.status]}{row.delayed && " · Delayed"}</td>
              <td>{row.wait_minutes === null ? "—" : `${row.wait_minutes} min`}</td>
              <td><div className="row-actions">
                {canManage && row.status === "called" && <button className="action" disabled={busy}
                  onClick={() => void change(group, "start", row.visit)}>Mark in consultation</button>}
                {canManage && (row.status === "waiting" || row.status === "called") && <button className="action" disabled={busy}
                  onClick={() => void change(group, "skip", row.visit)}>Skip patient</button>}
                {canManage && row.status === "skipped" && <button className="action" disabled={busy || !!group.serving}
                  onClick={() => void change(group, "recall", row.visit)}>Recall patient</button>}
                {row.status === "in_consultation" && roles.includes("clinician_reviewer") && <button className="action"
                  onClick={() => open("review", `visit-${row.visit}`)}>Review and complete</button>}
                {row.status === "in_consultation" && roles.includes("doctor") && <button className="action"
                  onClick={() => open("doctor", `visit-${row.visit}`)}>Open encounter</button>}
              </div></td>
            </tr>)}</tbody>
          </table></div> : <p>No tokens match these filters.</p>}
        </section>;
      }) : <p>No OPD sessions match these filters.</p>}
    </>}</Data>
  </section>;
}
