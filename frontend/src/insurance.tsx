import { patientDisplayName, staffDisplayName } from "./displayNames";
﻿import { useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Patient = { id: number; name: string };
type Policy = { id: number; payer: string; member_number: string };
type Bill = { id: number; kind: "bill" | "invoice"; visit: number; patient_id: number; patient: string; amount: string };
type Claim = { id: number; visit: number; bill: string; patient: string; payer: string; amount: string;
  status: "draft" | "submitted" | "approved" | "denied"; reference: string; admission: number | null;
  preauthorization: string; preauth_reference: string; missing_documents: string; document_owner: number | null;
  settlement_amount: string | null; settlement_reference: string };
const labels = { draft: "Draft", submitted: "Submitted externally", approved: "Approved", denied: "Denied" };

function Preauthorizations({ root, patient, policies, revision, refresh }: {
  root: string; patient: number; policies: Policy[]; revision: number; refresh: () => void;
}) {
  const path = root + `patients/${patient}/preauthorizations/`;
  const state = useResource<{
    admissions: { id: number; bed__ward: string; discharged_at: string | null }[];
    records: { id: number; admission: number; payer: string; status: string; reference: string }[];
  }>(path, revision);
  return <Data state={state}>{({ admissions, records }) => <>
    <h3>Admission pre-authorization</h3>
    {records.length > 0 && <ul>{records.map((row) => <li key={row.id}>
      Admission {row.admission} · {row.payer} · {row.status}{row.reference && ` · ${row.reference}`}
    </li>)}</ul>}
    {!admissions.length ? <p>No admissions available for this patient.</p> :
      <Form label="Save admission pre-authorization" disabled={!policies.length} submit={async (data) => {
        await post(path, Object.fromEntries(data)); refresh(); return "Admission pre-authorization saved.";
      }}>
        <label>Admission<select name="admission" required><option value="">Choose admission</option>
          {admissions.map((row) => <option value={row.id} key={row.id}>Admission {row.id} · {row.bed__ward}</option>)}
        </select></label>
        <label>Coverage<select name="coverage" required><option value="">Choose coverage</option>
          {policies.map((row) => <option value={row.id} key={row.id}>{row.payer} · {row.member_number.slice(-4)}</option>)}
        </select></label>
        <label>Decision<select name="status">
          <option value="pending">Pending</option><option value="requested">Requested</option>
          <option value="approved">Approved</option><option value="denied">Denied</option>
        </select></label>
        <label>External reference<input name="reference" maxLength={100} /></label>
      </Form>}
  </>}</Data>;
}

function Coverage({ root, revision, refresh }: { root: string; revision: number; refresh: () => void }) {
  const [patients, setPatients] = useState<Patient[]>();
  const [patient, select] = useState(0);
  const policies = useResource<Policy[]>(patient ? root + "coverage/?patient=" + patient : null, revision);
  return <section className="panel">
    <h2>Patient coverage</h2>
    <Form label="Find patient" submit={async (data) => {
      setPatients(await post<Patient[]>(root + "patient-search/", { query: data.get("query") }));
      select(0); return "";
    }}><label>Name or patient number<input name="query" maxLength={150} required /></label></Form>
    {patients && (patients.length ? <label>Patient<select name="patient" value={patient || ""}
      onChange={(event) => select(Number(event.target.value))}>
      <option value="">Choose a patient</option>
      {patients.map((row) => <option key={row.id} value={row.id}>{row.name} · P-{row.id}</option>)}
    </select></label> : <p role="status">No patients found.</p>)}
    {!!patient && <>
      <Data state={policies}>{(items) => items.length ? <ul>{items.map((item) =>
        <li key={item.id}>{item.payer} · member ending {item.member_number.slice(-4)}</li>)}</ul> :
        <p role="status">No coverage recorded.</p>}</Data>
      <Form key={patient} label="Save coverage" reset submit={async (data) => {
        await post(root + "coverage/", { patient, payer: data.get("payer"), member_number: data.get("member_number") });
        refresh(); return "Coverage saved.";
      }}>
        <label>Insurer or payer<input name="payer" maxLength={120} required /></label>
        <label>Member number<input name="member_number" maxLength={80} required /></label>
      </Form>
      <Preauthorizations root={root} patient={patient} policies={policies.value ?? []} revision={revision} refresh={refresh} />
    </>}
  </section>;
}

function ClaimForm({ root, revision, refresh }: { root: string; revision: number; refresh: () => void }) {
  const [selected, select] = useState("");
  const bills = useResource<Bill[]>(root + "bills/", revision);
  const bill = bills.value?.find((entry) => `${entry.kind}-${entry.id}` === selected);
  const policies = useResource<Policy[]>(bill ? root + "coverage/?patient=" + bill.patient_id : null, revision);
  return <section className="panel">
    <h2>Create claim draft</h2>
    <Data state={bills}>{(items) => items.length ? <label>Patient bill<select name="bill" value={selected}
      onChange={(event) => select(event.target.value)}>
      <option value="">Choose a bill</option>
      {items.map((item) => <option key={`${item.kind}-${item.id}`} value={`${item.kind}-${item.id}`}>{patientDisplayName(item.patient)} · V-{item.visit} · {item.kind} · {item.amount}</option>)}
    </select></label> : <p role="status">No unclaimed bills available.</p>}</Data>
    <Form key={selected} label="Create claim" disabled={!bill || !policies.value?.length}
      submit={async (data) => {
        if (bill) await post(root + "claims/", { [bill.kind]: bill.id, coverage: data.get("coverage") });
        refresh(); return "Claim draft created.";
      }}>
      {bill && <Data state={policies}>{(items) => items.length ? <label>Coverage<select name="coverage" required>
        <option value="">Choose coverage</option>
        {items.map((item) => <option key={item.id} value={item.id}>{item.payer} · {item.member_number.slice(-4)}</option>)}
      </select></label> : <p role="status">Save this patient's coverage first.</p>}</Data>}
    </Form>
  </section>;
}

function ClaimTracking({ root, id, revision, refresh }: { root: string; id: number; revision: number; refresh: () => void }) {
  const path = root + `claims/${id}/`;
  const details = useResource<{ claim: Claim; staff: { user_id: number; user__username: string }[] }>(path + "tracking/", revision);
  return <Data state={details}>{({ claim, staff }) => <>
    {claim.admission && <p>Linked admission {claim.admission}</p>}
    <Form label="Save claim tracking" submit={async (data) => {
      const values = Object.fromEntries(data);
      await post(path + "tracking/", { ...values, document_owner: values.document_owner || null });
      refresh(); return "Claim tracking saved.";
    }}>
      <label>Pre-authorization<select name="preauthorization" defaultValue={claim.preauthorization}>
        <option value="">Unrecorded</option><option value="pending">Pending</option>
        <option value="requested">Requested</option><option value="approved">Approved</option><option value="denied">Denied</option>
      </select></label>
      <label>Pre-authorization reference<input name="preauth_reference" maxLength={100} defaultValue={claim.preauth_reference} /></label>
      <label>Missing documents<textarea name="missing_documents" maxLength={500} defaultValue={claim.missing_documents} /></label>
      <label>Document task owner<select name="document_owner" defaultValue={claim.document_owner ?? ""}>
        <option value="">Unassigned</option>
        {staff.map((person) => <option key={person.user_id} value={person.user_id}>{staffDisplayName(person.user__username)}</option>)}
      </select></label>
    </Form>
    {claim.settlement_amount ? <p>Settled · {claim.settlement_amount} · {claim.settlement_reference}</p> :
      claim.status === "approved" && <Form label="Record insurer settlement" submit={async (data) => {
        await post(path + "settlement/", Object.fromEntries(data));
        refresh(); return "Settlement recorded.";
      }}>
        <label>Settlement amount<input name="settlement_amount" type="number" min=".01" step=".01" required /></label>
        <label>Settlement reference<input name="settlement_reference" maxLength={100} required /></label>
      </Form>}
  </>}</Data>;
}

export function Insurance({ scope, intent }: { scope: string; intent?: string }) {
  const root = scope + "insurance/";
  const [revision, update] = useState(0);
  const [pending, filter] = useState(intent === "pending");
  const claims = useResource<Claim[]>(root + (pending ? "claims/?status=pending" : "claims/"), revision);
  const [selected, select] = useState(0);
  const [notice, setNotice] = useState("");
  const claim = claims.value?.find((row) => row.id === selected);
  const refresh = () => update((value) => value + 1);
  return <>
    <div className="clinic-columns">
      <Coverage root={root} revision={revision} refresh={refresh} />
      <ClaimForm root={root} revision={revision} refresh={() => { setNotice("Claim draft created."); refresh(); }} />
    </div>
    <section className="panel queue">
      <div className="section-header"><h2>{pending ? "Pending claims" : "Recent claims"}</h2>
        <button className="action" onClick={() => { filter(!pending); select(0); }}>{pending ? "Show all claims" : "Show pending claims"}</button></div>
      <button className="action" type="button" onClick={refresh}>Refresh claims</button>
      {notice && <p role="status">{notice}</p>}
      <Data state={claims}>{(rows) => rows.length ? <div className="clinic-table-wrap"><table>
        <thead><tr>{["Patient", "Bill", "Payer", "Amount", "Status", "Action"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{rows.map((row) => <tr key={row.id}>
          <td>{patientDisplayName(row.patient)}<small>V-{row.visit}</small></td><td>{row.bill}</td><td>{row.payer}</td>
          <td>{row.amount}</td><td>{labels[row.status]}</td>
          <td><button className="action" type="button" onClick={() => select(row.id)}>View claim</button></td>
        </tr>)}</tbody>
      </table></div> : <p role="status">{pending ? "No pending insurance claims." : "No insurance claims yet."}</p>}</Data>
      {claim && <div key={claim.id}>
        <h3>{claim.bill} · {patientDisplayName(claim.patient)}</h3>
        <p>Status: {labels[claim.status]}</p>
        {claim.reference && <p>Submission reference: {claim.reference}</p>}
        <ClaimTracking root={root} id={claim.id} revision={revision} refresh={refresh} />
        {["draft", "submitted"].includes(claim.status) && <Form
          label={claim.status === "draft" ? "Record submission" : "Record decision"}
          submit={async (data) => {
            await post(root + `claims/${claim.id}/status/`, claim.status === "draft"
              ? { status: "submitted", reference: data.get("reference") } : { status: data.get("decision") });
            refresh(); return "Claim status saved.";
          }}>
          {claim.status === "draft"
            ? <label>External submission reference<input name="reference" maxLength={100} required /></label>
            : <label>Insurer decision<select name="decision" required>
              <option value="">Choose a decision</option><option value="approved">Approved</option><option value="denied">Denied</option>
            </select></label>}
        </Form>}
      </div>}
    </section>
  </>;
}
