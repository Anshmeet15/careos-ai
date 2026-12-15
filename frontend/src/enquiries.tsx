import { staffDisplayName } from "./displayNames";
import { useState } from "react";
import { Drawer } from "./frontDesk";
import { post, useResource } from "./live";
import { clinicDate, Data, Form, type Props } from "./workflow";

export type Enquiry = {
  id: number; name: string; phone: string; source: string; assignee_id: number; assignee: string;
  requested?: { doctor: number; department: number; at: string } | null; patient_id?: number;
  due_date: string; notes: string; outcome: string; completed_at: string | null; appointment_id: number | null;
};
type Staff = { id: number; username: string };

const periods = [["today", "Due today"], ["overdue", "Overdue"], ["upcoming", "Upcoming"], ["completed", "Completed"]];
const sources: Record<string, string> = { phone: "Phone", website: "Website", whatsapp: "WhatsApp" };

export function Enquiries({ scope, revision, refresh, open }: Props) {
  const [period, setPeriod] = useState("today");
  const [editing, edit] = useState<Enquiry | "new">();
  const [notice, setNotice] = useState("");
  const rows = useResource<Enquiry[]>(scope + `enquiries/?view=${period}`, revision);
  const staff = useResource<Staff[]>(editing ? scope + "enquiry-assignees/" : null, revision);
  const current = editing === "new" ? undefined : editing;
  return <section className="panel">
    <div className="section-header">
      <div><h2>Enquiry worklist</h2><p className="muted">Manually log phone, website, and WhatsApp enquiries.</p></div>
      <button className="action primary" onClick={() => edit("new")}>+ New enquiry</button>
    </div>
    <div className="row-actions worklist-filters" role="group" aria-label="Enquiry views">
      {periods.map(([value, label]) => <button key={value} className={period === value ? "action primary" : "action"}
        aria-pressed={period === value} onClick={() => setPeriod(value)}>{label}</button>)}
    </div>
    {notice && <p className="success-message" role="status">{notice}</p>}
    <Data state={rows}>{(records) => records.length ? <div className="clinic-table-wrap" tabIndex={0} role="region" aria-label="Enquiry results">
      <table className="desk-table"><thead><tr>{["Patient or caller", "Source", "Owner", "Due date", "Outcome", "Actions"]
        .map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{records.map((row) => <tr key={row.id} data-enquiry-id={row.id}>
          <td><strong>{row.name}</strong><small>{row.phone}</small>{row.requested && <small>Requested · {new Date(row.requested.at).toLocaleString("en-IN", {timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short"})} IST</small>}</td><td>{sources[row.source]}</td>
          <td>{row.assignee}</td><td>{row.due_date}</td><td>{row.outcome || "—"}</td>
          <td><div className="row-actions">
            {!row.completed_at && <>
              <button className="action" onClick={() => edit(row)}>Edit enquiry</button>
              {row.requested && row.patient_id ? <><Form label="Confirm requested appointment" submit={async () => {
                await post(scope + "appointments/", {
                  enquiry: row.id, patient: row.patient_id, department: row.requested?.department,
                  doctor: row.requested?.doctor, scheduled_at: row.requested?.at,
                });
                refresh();
                setNotice("Appointment confirmed and OPD token assigned.");
                return "";
              }} />
              <button className="action" onClick={() => open("appointments", `patient-${row.patient_id}-enquiry-${row.id}`)}>
                Choose another slot
              </button></> : <>
                <button className="action" onClick={() => open("patients", `enquiry-${row.id}`)}>Register patient</button>
                <button className="action" onClick={() => open("appointments", `enquiry-${row.id}`)}>Book existing patient</button>
              </>}
            </>}
            {!!row.appointment_id && <span>V-{row.appointment_id}</span>}
          </div></td>
        </tr>)}</tbody>
      </table>
    </div> : <p className="empty-state" role="status">No enquiries in this view.</p>}</Data>
    {editing && <Drawer title={current ? "Edit enquiry" : "New enquiry"} close={() => edit(undefined)}>
      <Data state={staff}>{(people) => <Form label="Save enquiry" submit={async (form) => {
        const row = await post<Enquiry>(scope + (current ? `enquiries/${current.id}/` : "enquiries/"), Object.fromEntries(form));
        const today = clinicDate();
        setPeriod(row.completed_at ? "completed" : row.due_date === today ? "today" : row.due_date < today ? "overdue" : "upcoming");
        edit(undefined); setNotice("Enquiry saved."); refresh(); return "";
      }}>
        {!current && <>
          <label>Caller or patient name<input name="name" maxLength={150} required /></label>
          <label>Phone<input name="phone" type="tel" maxLength={30} /></label>
          <label>Source<select name="source" required>{Object.entries(sources).map(([id, label]) =>
            <option key={id} value={id}>{label}</option>)}</select></label>
        </>}
        <label>Assign to<select name="assignee_id" defaultValue={current?.assignee_id ?? ""} required>
          <option value="">Select reception staff</option>
          {people.map((person) => <option key={person.id} value={person.id}>{staffDisplayName(person.username)}</option>)}
        </select></label>
        <label>Due date (IST)<input name="due_date" type="date" required defaultValue={current?.due_date ?? clinicDate()} /></label>
        <label>Call notes<textarea name="notes" maxLength={2000} defaultValue={current?.notes} /></label>
        {current && <>
          <label>Outcome<input name="outcome" maxLength={500} defaultValue={current.outcome} /></label>
          <label className="check-control"><input type="checkbox" name="complete" value="true" /> Mark completed</label>
        </>}
      </Form>}</Data>
    </Drawer>}
  </section>;
}
