import { patientDisplayName, staffDisplayName } from "./displayNames";
import { useState } from "react";
import { Drawer } from "./frontDesk";
import { post, useResource } from "./live";
import { clinicDate, Data, Form, PatientSearch, type Patient, type Props } from "./workflow";

type FollowUp = {
  id: number; patient_id: number; patient: string; assignee: string; due_date: string;
  visit?: number | null; reason: string; outcome: string; completed_at: string | null;
};
type Assignee = { id: number; username: string };

const views = [
  ["today", "Due today"], ["overdue", "Overdue"], ["upcoming", "Upcoming"], ["completed", "Completed"],
] as const;
type Period = typeof views[number][0];

function dateLabel(date: string) {
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(date));
}

function CreateFollowUp({ root, scope, patientId, close, saved }: {
  root: string; scope: string; patientId?: string; close: () => void; saved: (date: string) => void;
}) {
  const staff = useResource<Assignee[]>(root + "assignees/");
  const preselected = useResource<{ patient: Patient }>(patientId ? scope + `patients/${patientId}/` : null);
  const [selected, select] = useState<Patient>();
  const patient = selected ?? preselected.value?.patient;
  return <Drawer title="New follow-up" close={close}>
    {patient ? <p><strong>{patientDisplayName(patient.name)}</strong> · P-{patient.id}</p> : <>
      {preselected.error && <p role="alert" className="live-error">{preselected.error}</p>}
      <PatientSearch scope={scope} chosen={select} />
    </>}
    <Data state={staff}>{(people) => <Form label="Create follow-up" disabled={!patient || !people.length} submit={async (data) => {
      const row = await post<FollowUp>(root, { ...Object.fromEntries(data), patient: patient?.id });
      saved(row.due_date);
      return "";
    }}>
      <label>Assign to<select name="assignee" required>
        <option value="">Select staff member</option>
        {people.map(({ id, username }) => <option key={id} value={id}>{staffDisplayName(username)}</option>)}
      </select></label>
      <label>Due date (IST)<input type="date" name="due_date" required /></label>
      <label>Reason (optional)<input name="reason" maxLength={240} /></label>
    </Form>}</Data>
  </Drawer>;
}

export function FollowUps({ scope, roles, intent, revision, refresh, open }: Props) {
  const reception = roles.includes("reception");
  const root = scope + "follow-ups/";
  const patientId = /^patient-(\d+)$/.exec(intent ?? "")?.[1];
  const [period, setPeriod] = useState<Period>("today");
  const [creating, create] = useState(reception && !!patientId);
  const [reminder, editReminder] = useState<FollowUp>();
  const [completing, complete] = useState<FollowUp>();
  const [notice, setNotice] = useState("");
  const rows = useResource<FollowUp[]>(root + `?view=${period}`, revision);
  function created(date: string) {
    const today = clinicDate();
    setPeriod(date === today ? "today" : date < today ? "overdue" : "upcoming");
    create(false);
    setNotice("Follow-up created.");
    refresh();
  }
  return <section className="panel">
    <div className="section-header">
      <div><h2>Follow-up worklist</h2><p className="muted">{reception ? "Track patient follow-ups for this facility." : "Follow-ups assigned to you."}</p></div>
      {reception && <button className="action primary" onClick={() => create(true)}>+ New follow-up</button>}
    </div>
    <div className="row-actions worklist-filters" role="group" aria-label="Follow-up views">
      {views.map(([value, label]) => <button key={value} className={period === value ? "action primary" : "action"}
        aria-pressed={period === value} onClick={() => { setPeriod(value); setNotice(""); }}>{label}</button>)}
    </div>
    {notice && <p role="status" className="success-message">{notice}</p>}
    <Data state={rows}>{(records) => records.length ? <div className="clinic-table-wrap" tabIndex={0} role="region" aria-label="Follow-up results">
      <table className="desk-table">
        <thead><tr>{["Patient", "Assigned to", "Due date", period === "completed" ? "Outcome" : "Reason", "Actions"]
          .map((label) => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{records.map((row) => <tr key={row.id}>
          <td>{reception ? <button className="text-action" onClick={() => open("patients", `profile-${row.patient_id}`)}>{patientDisplayName(row.patient)}</button> : patientDisplayName(row.patient)}
            <small>P-{row.patient_id}</small></td>
          <td>{row.assignee}</td><td>{dateLabel(row.due_date)}</td>
          <td>{(row.completed_at ? row.outcome : row.reason) || "—"}</td>
          <td><div className="row-actions">
            {reception && <button className="action" onClick={() => open("appointments", `patient-${row.patient_id}${row.completed_at ? "" : `-followup-${row.id}`}`)}>Book appointment</button>}
            {row.visit && !row.completed_at && (reception || roles.includes("doctor")) && <button className="action" onClick={() => editReminder(row)}>Manage reminder</button>}
            {!row.completed_at && <button className="action" onClick={() => complete(row)}>Record outcome</button>}
          </div></td>
        </tr>)}</tbody>
      </table>
    </div> : <p className="empty-state" role="status">No follow-ups in this view.</p>}</Data>
    {creating && <CreateFollowUp scope={scope} root={root} patientId={patientId} close={() => create(false)} saved={created} />}
    {reminder && <Drawer title="Manage reminder" close={() => editReminder(undefined)}>
      <Form label="Save date" submit={async (data) => {
        await post(scope + `follow-ups/${reminder.id}/reminder/`, Object.fromEntries(data));
        editReminder(undefined); refresh(); setNotice("Reminder rescheduled."); return "";
      }}>
        <label>Due date (IST)<input type="date" name="due_date" min={clinicDate()} defaultValue={reminder.due_date} required /></label>
      </Form>
      <Form label="Cancel reminder" submit={async () => {
        await post(scope + `follow-ups/${reminder.id}/reminder/`, {});
        editReminder(undefined); refresh(); setNotice("Reminder cancelled."); return "";
      }} />
    </Drawer>}
    {completing && <Drawer title="Complete follow-up" close={() => complete(undefined)}>
      <p>{patientDisplayName(completing.patient)} · P-{completing.patient_id}</p>
      <Form label="Complete follow-up" submit={async (data) => {
        await post(root + `${completing.id}/complete/`, Object.fromEntries(data));
        complete(undefined);
        setPeriod("completed");
        setNotice("Follow-up completed.");
        refresh();
        return "";
      }}><label>Outcome<textarea name="outcome" required maxLength={2000} autoFocus /></label></Form>
    </Drawer>}
  </section>;
}
