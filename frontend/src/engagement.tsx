import { patientDisplayName, staffDisplayName } from "./displayNames";
import { useState } from "react";
import { Drawer } from "./frontDesk";
import { post, useResource } from "./live";
import { Data, Form, PatientSearch, type Patient, type Props, type Visit } from "./workflow";

type Staff = { id: number; username: string };
type Contact = { id: number; clinician_name: string; facility_name: string; phone: string };
type Referral = {
  id: number; patient: string; patient_id: number; contact: string; direction: string; owner: number;
  owner_name: string; next_action: string; status: string; appointment: number | null;
};
type Feedback = {
  id: number; visit: number; patient: string; satisfaction: number; recommendation: number; complaint: string;
  owner: number | null; resolution: string; resolved_at: string | null;
};
type Review = { id: number; patient: string; visit: number; risk: string; reason: string; owner: string; reviewed_at: string | null };

function Owner({ staff, initial }: { staff: Staff[]; initial?: number | null }) {
  return <label>Owner<select name="owner" required defaultValue={initial ?? ""}><option value="">Select staff</option>
    {staff.map((person) => <option key={person.id} value={person.id}>{staffDisplayName(person.username)}</option>)}
  </select></label>;
}

export function Referrals({ scope, revision, refresh }: Props) {
  const root = scope + "referrals/";
  const contacts = useResource<Contact[]>(root + "contacts/", revision);
  const referrals = useResource<Referral[]>(root, revision);
  const owners = useResource<Staff[]>(scope + "follow-ups/assignees/", revision);
  const visits = useResource<Visit[]>(scope + "appointments/", revision);
  const [patient, choose] = useState<Patient>();
  const [editing, edit] = useState<Referral>();
  return <>
    <div className="clinic-columns">
      <section className="panel"><h2>Referring doctors and facilities</h2>
        <Form label="Add referral contact" reset submit={async (data) => {
          await post(root + "contacts/", Object.fromEntries(data)); refresh(); return "Referral contact saved.";
        }}>
          <label>Doctor name<input name="clinician_name" maxLength={150} /></label>
          <label>Facility name<input required name="facility_name" maxLength={150} /></label>
          <label>Phone<input name="phone" type="tel" maxLength={30} /></label>
        </Form>
        <Data state={contacts}>{(rows) => <ul>{rows.map((row) => <li key={row.id}>
          {[row.clinician_name, row.facility_name, row.phone].filter(Boolean).join(" · ")}
        </li>)}</ul>}</Data>
      </section>
      <section className="panel"><h2>New referral</h2><PatientSearch scope={scope} chosen={choose} />
        {patient && <p>{patientDisplayName(patient.name)} · P-{patient.id}</p>}
        <Data state={owners}>{(staff) => <Form label="Create referral" disabled={!patient || !contacts.value?.length}
          submit={async (data) => {
            await post(root, { ...Object.fromEntries(data), patient: patient?.id }); refresh(); return "Referral saved.";
          }}>
          <label>Direction<select name="direction"><option value="inbound">Inbound</option><option value="outbound">Outbound</option></select></label>
          <label>Referral contact<select name="contact" required><option value="">Select contact</option>
            {contacts.value?.map((row) => <option key={row.id} value={row.id}>{row.facility_name} {row.clinician_name}</option>)}
          </select></label>
          <Owner staff={staff} /><label>Next action<input name="next_action" required maxLength={240} /></label>
        </Form>}</Data>
      </section>
    </div>
    <section className="panel"><h2>Referral worklist</h2>
      <Data state={referrals}>{(rows) => rows.length ? <div className="clinic-table-wrap"><table className="desk-table">
        <thead><tr>{["Patient", "Source or destination", "Owner", "Progress", "Next action", "Actions"].map((label) => <th key={label}>{label}</th>)}</tr></thead>
        <tbody>{rows.map((row) => <tr key={row.id}><td>{patientDisplayName(row.patient)}</td><td>{row.contact} · {row.direction}</td>
          <td>{row.owner_name}</td><td>{row.status}</td><td>{row.next_action}</td>
          <td><button className="action" onClick={() => edit(row)}>Manage referral</button></td></tr>)}</tbody>
      </table></div> : <p>No referrals yet.</p>}</Data>
    </section>
    {editing && <Drawer title={`Referral · ${patientDisplayName(editing.patient)}`} close={() => edit(undefined)}>
      <Data state={owners}>{(staff) => <Form label="Save referral progress" submit={async (data) => {
        const values = Object.fromEntries(data);
        await post(root + `${editing.id}/`, { ...values, appointment: values.appointment || null });
        edit(undefined); refresh(); return "";
      }}>
        <Owner staff={staff} initial={editing.owner} />
        <label>Next action<input name="next_action" defaultValue={editing.next_action} required maxLength={240} /></label>
        <label>Linked appointment<select name="appointment" defaultValue={editing.appointment ?? ""}>
          <option value="">No appointment linked</option>{visits.value?.filter((row) => row.patient_id === editing.patient_id)
            .map((row) => <option value={row.id} key={row.id}>V-{row.id} · {new Date(row.scheduled_at).toLocaleString()}</option>)}
        </select></label>
      </Form>}</Data>
    </Drawer>}
  </>;
}

export function SurveyFields() {
  return <>
    <label>Overall satisfaction (1–5)<input type="number" min={1} max={5} required name="satisfaction" /></label>
    <label>Likelihood to recommend (0–10)<input type="number" min={0} max={10} required name="recommendation" /></label>
    <label>Complaint or concern<textarea name="complaint" maxLength={1000} /></label>
  </>;
}

export function PatientFeedback({ scope, revision, refresh }: Props) {
  const path = scope + "feedback/";
  const results = useResource<Feedback[]>(path, revision);
  const visits = useResource<Visit[]>(scope + "appointments/", revision);
  const staff = useResource<Staff[]>(scope + "follow-ups/assignees/", revision);
  const [editing, edit] = useState<Feedback>();
  return <>
    <section className="panel"><h2>Record post-visit feedback</h2>
      <Form label="Save feedback" reset submit={async (data) => {
        await post(path, Object.fromEntries(data)); refresh(); return "Feedback saved.";
      }}>
        <label>Completed visit<select name="visit" required><option value="">Select visit</option>
          {visits.value?.filter((row) => row.status === "complete").map((row) =>
            <option key={row.id} value={row.id}>V-{row.id} · {patientDisplayName(row.patient)}</option>)}
        </select></label>
        <SurveyFields />
      </Form>
    </section>
    <section className="panel workflow-settings"><h2>Feedback and complaints</h2>
      <Data state={results}>{(rows) => rows.length ? <ol className="timeline">{rows.map((row) => <li key={row.id}>
        <strong>{patientDisplayName(row.patient)} · V-{row.visit}</strong><span>Satisfaction {row.satisfaction}/5 · Recommendation {row.recommendation}/10</span>
        {row.complaint && <><p>{row.complaint}</p>
          <p>{row.resolved_at ? `Resolved · ${row.resolution}` : row.owner ? "Assigned" : "Unassigned"}</p>
          {!row.resolved_at && <button className="action" onClick={() => edit(row)}>Manage complaint</button>}
        </>}
      </li>)}</ol> : <p>No feedback recorded.</p>}</Data>
    </section>
    {editing && <Drawer title={`Complaint · ${patientDisplayName(editing.patient)}`} close={() => edit(undefined)}>
      <Data state={staff}>{(people) => <Form label="Save complaint" submit={async (data) => {
        await post(path + `${editing.id}/resolve/`, Object.fromEntries(data)); edit(undefined); refresh(); return "";
      }}>
        <Owner staff={people} initial={editing.owner} />
        <label>Resolution<textarea name="resolution" maxLength={1000} defaultValue={editing.resolution} /></label>
        <label className="check-control"><input type="checkbox" name="complete" value="true" /> Mark resolved</label>
      </Form>}</Data>
    </Drawer>}
  </>;
}

export function CareReviewDesk({ scope, revision, refresh }: Props) {
  const path = scope + "care-review/";
  const reviews = useResource<Review[]>(path, revision);
  const visits = useResource<Visit[]>(scope + "appointments/", revision);
  const staff = useResource<{ user_id: number; user__username: string }[]>(path + "staff/", revision);
  return <>
    <section className="panel"><h2>Assign a clinical review</h2>
      <p className="muted">Risk levels are assigned by clinicians. Predictive scoring is disabled.</p>
      <Data state={staff}>{(people) => <Form label="Create review" reset submit={async (data) => {
        await post(path, Object.fromEntries(data)); refresh(); return "Review assigned.";
      }}>
        <label>Source visit<select name="visit" required><option value="">Select visit</option>
          {visits.value?.map((row) => <option key={row.id} value={row.id}>V-{row.id} · {patientDisplayName(row.patient)}</option>)}
        </select></label>
        <label>Risk level<select name="risk"><option value="routine">Routine</option>
          <option value="elevated">Elevated</option><option value="high">High</option></select></label>
        <label>Reason<textarea name="reason" maxLength={500} required /></label>
        <Owner staff={people.map((row) => ({ id: row.user_id, username: row.user__username }))} />
      </Form>}</Data>
    </section>
    <section className="panel workflow-settings"><h2>Care-team review worklist</h2>
      <Data state={reviews}>{(rows) => rows.length ? <ol className="timeline">{rows.map((row) => <li key={row.id}>
        <strong>{patientDisplayName(row.patient)} · V-{row.visit} · {row.risk}</strong><span>Owner {row.owner}</span><p>{row.reason}</p>
        {row.reviewed_at ? <p>Reviewed</p> : <Form label="Mark reviewed" submit={async () => {
          await post(path + `${row.id}/complete/`, {}); refresh(); return "Review completed.";
        }} />}
      </li>)}</ol> : <p>No reviews assigned.</p>}</Data>
    </section>
  </>;
}
