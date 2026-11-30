import { useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Patient = { id: number; name: string };
type Policy = { id: number; payer: string; member_number: string };
type Bill = { id: number; visit: number; patient_id: number; patient: string; amount: string };
type Claim = { id: number; visit: number; bill: string; patient: string; payer: string; amount: string;
  status: "draft" | "submitted" | "approved" | "denied"; reference: string };
const labels = { draft: "Draft", submitted: "Submitted externally", approved: "Approved", denied: "Denied" };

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
    </>}
  </section>;
}

function ClaimForm({ root, revision, refresh }: { root: string; revision: number; refresh: () => void }) {
  const [selected, select] = useState(0);
  const bills = useResource<Bill[]>(root + "bills/", revision);
  const bill = bills.value?.find((entry) => entry.id === selected);
  const policies = useResource<Policy[]>(bill ? root + "coverage/?patient=" + bill.patient_id : null, revision);
  return <section className="panel">
    <h2>Create claim draft</h2>
    <Data state={bills}>{(items) => items.length ? <label>Patient bill<select name="bill" value={bill?.id ?? ""}
      onChange={(event) => select(Number(event.target.value))}>
      <option value="">Choose a bill</option>
      {items.map((item) => <option key={item.id} value={item.id}>{item.patient} · V-{item.visit} · {item.amount}</option>)}
    </select></label> : <p role="status">No unclaimed bills available.</p>}</Data>
    <Form key={bill?.id ?? "none"} label="Create claim" disabled={!bill || !policies.value?.length}
      submit={async (data) => {
        await post(root + "claims/", { bill: bill?.id, coverage: data.get("coverage") });
        refresh(); return "Claim draft created.";
      }}>
      {bill && <Data state={policies}>{(items) => items.length ? <label>Coverage<select name="coverage" required>
        <option value="">Choose coverage</option>
        {items.map((item) => <option key={item.id} value={item.id}>{item.payer} · {item.member_number.slice(-4)}</option>)}
      </select></label> : <p role="status">Save this patient's coverage first.</p>}</Data>}
    </Form>
  </section>;
}

export function Insurance({ scope }: { scope: string }) {
  const root = scope + "insurance/";
  const [revision, update] = useState(0);
  const claims = useResource<Claim[]>(root + "claims/", revision);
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
      <h2>Recent claims</h2>
      <button className="action" type="button" onClick={refresh}>Refresh claims</button>
      {notice && <p role="status">{notice}</p>}
      <Data state={claims}>{(rows) => rows.length ? <div className="clinic-table-wrap"><table>
        <thead><tr>{["Patient", "Bill", "Payer", "Amount", "Status", "Action"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{rows.map((row) => <tr key={row.id}>
          <td>{row.patient}<small>V-{row.visit}</small></td><td>{row.bill}</td><td>{row.payer}</td>
          <td>{row.amount}</td><td>{labels[row.status]}</td>
          <td><button className="action" type="button" onClick={() => select(row.id)}>View claim</button></td>
        </tr>)}</tbody>
      </table></div> : <p role="status">No insurance claims yet.</p>}</Data>
      {claim && <div key={claim.id}>
        <h3>{claim.bill} · {claim.patient}</h3>
        <p>Status: {labels[claim.status]}</p>
        {claim.reference && <p>Submission reference: {claim.reference}</p>}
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
