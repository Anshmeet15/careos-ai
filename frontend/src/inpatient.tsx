import { useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Bed = { id: number; ward: string; label: string; occupied: boolean };
type Visit = { id: number; patient__name: string };
type Admission = {
  id: number; visit: number; patient: string; ward: string; bed_label: string;
  admitted_at: string; discharged_at: string | null; version: number;
};
type Admissions = { active: Admission[]; recent: Admission[] };

function BedOptions({ beds }: { beds: Bed[] }) {
  return <label>Available bed<select name="bed" required>
    <option value="">Choose an available bed</option>
    {beds.map((bed) => <option value={bed.id} key={bed.id}>{bed.ward} · {bed.label}</option>)}
  </select></label>;
}

function AdmissionList({ rows, manage }: { rows: Admission[]; manage?: (id: number) => void }) {
  if (!rows.length) return <p role="status">{manage ? "No active admissions." : "No recent discharges."}</p>;
  return <div className="clinic-table-wrap"><table>
    <thead><tr><th scope="col">Patient</th><th scope="col">Visit</th><th scope="col">Bed</th>
      <th scope="col">{manage ? "Admitted" : "Discharged"}</th>{manage && <th scope="col">Action</th>}</tr></thead>
    <tbody>{rows.map((row) => <tr key={row.id}>
      <td>{row.patient}</td><td>V-{row.visit}</td><td>{row.ward} · {row.bed_label}</td>
      <td>{new Date(row.discharged_at ?? row.admitted_at).toLocaleString()}</td>
      {manage && <td><button type="button" className="action" onClick={() => manage(row.id)}>Manage</button></td>}
    </tr>)}</tbody>
  </table></div>;
}

export function Inpatient({ scope }: { scope: string }) {
  const root = scope + "inpatient/";
  const [revision, update] = useState(0);
  const [selected, manage] = useState(0);
  const [notice, setNotice] = useState("");
  const beds = useResource<Bed[]>(root + "beds/", revision);
  const visits = useResource<Visit[]>(root + "visits/", revision);
  const admissions = useResource<Admissions>(root + "admissions/", revision);
  const refresh = () => update((value) => value + 1);
  const available = beds.value?.filter((bed) => !bed.occupied) ?? [];
  const current = admissions.value?.active.find((row) => row.id === selected);
  return <>
    <button type="button" className="action" onClick={refresh}>Refresh beds and admissions</button>
    {notice && <p role="status">{notice}</p>}
    <div className="clinic-columns">
      <section className="panel queue">
        <h2>Bed availability</h2>
        <Form label="Add bed" reset submit={async (data) => {
          await post(root + "beds/", { ward: data.get("ward"), label: data.get("bed_label") });
          refresh(); return "Bed saved.";
        }}>
          <label>Ward<input name="ward" maxLength={100} required /></label>
          <label>Bed label<input name="bed_label" maxLength={60} required /></label>
        </Form>
        <Data state={beds}>{(rows) => rows.length ? <>
          <p>{available.length} available · {rows.length - available.length} occupied</p>
          <table><thead><tr><th scope="col">Ward</th><th scope="col">Bed</th><th scope="col">Status</th></tr></thead>
            <tbody>{rows.map((bed) => <tr key={bed.id}>
              <td>{bed.ward}</td><td>{bed.label}</td>
              <td><span className={bed.occupied ? "status waiting" : "status consulting"}>{bed.occupied ? "Occupied" : "Available"}</span></td>
            </tr>)}</tbody></table>
        </> : <p role="status">No beds configured.</p>}</Data>
      </section>
      <section className="panel">
        <h2>Admit a patient</h2>
        <Data state={visits}>{(rows) => <>
          {!rows.length && <p role="status">Check in a visit before admitting a patient.</p>}
          {!available.length && <p role="status">No beds available.</p>}
          <Form label="Admit patient" reset disabled={!rows.length || !available.length} submit={async (data) => {
            await post(root + "admissions/", { visit: data.get("visit"), bed: data.get("bed") });
            refresh(); return "Patient admitted.";
          }}>
            <label>Checked-in visit<select name="visit" required>
              <option value="">Choose a visit</option>
              {rows.map((visit) => <option value={visit.id} key={visit.id}>V-{visit.id} · {visit.patient__name}</option>)}
            </select></label>
            <BedOptions beds={available} />
          </Form>
        </>}</Data>
      </section>
    </div>
    <section className="panel queue">
      <h2>Active admissions</h2>
      <Data state={admissions}>{(result) => <AdmissionList rows={result.active} manage={manage} />}</Data>
      {current && <div key={current.id}>
        <h3>Manage {current.patient} · V-{current.visit}</h3>
        <p>Current bed: {current.ward} · {current.bed_label}</p>
        <Form label="Transfer bed" reset disabled={!available.length} submit={async (data) => {
          await post(root + `admissions/${current.id}/change/`, { action: "transfer", bed: data.get("bed"), version: current.version });
          refresh(); return "Patient transferred.";
        }}><BedOptions beds={available} /></Form>
        <Form label="Record discharge" submit={async () => {
          if (!window.confirm("Record discharge and free the assigned bed?")) return "";
          await post(root + `admissions/${current.id}/change/`, { action: "discharge", version: current.version });
          setNotice("Discharge recorded. The bed is available."); manage(0); refresh(); return "";
        }} />
      </div>}
    </section>
    <section className="panel queue">
      <h2>Recent discharges</h2>
      <Data state={admissions}>{(result) => <AdmissionList rows={result.recent} />}</Data>
    </section>
  </>;
}
