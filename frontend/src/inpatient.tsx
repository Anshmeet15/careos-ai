import { useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Bed = { id: number; ward: string; room:string; label: string; occupied: boolean; needs_cleaning: boolean };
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

type Checklist = {
  staff: { user_id: number; user__username: string }[];
  tasks: { task: string; label: string; owner: number | null; completed_at: string | null; detail: string }[];
};

function DischargeChecklist({ path, revision, refresh }: { path: string; revision: number; refresh: () => void }) {
  const checklist = useResource<Checklist>(path, revision);
  return <section className="workflow-settings" aria-label="Discharge worklist">
    <h3>Discharge worklist</h3>
    <Data state={checklist}>{({ staff, tasks }) => <div className="workflow-rule-grid">
      {tasks.map((task) => <div className="panel" key={task.task}>
        <h4>{task.label}</h4><p className="muted">{task.completed_at ? "Complete" : task.owner ? "Pending" : "Unassigned"}</p>
        <Form label="Save task" submit={async (data) => {
          await post(path, { task: task.task, ...Object.fromEntries(data) });
          refresh(); return "Task saved.";
        }}>
          <label>Owner<select name="owner" defaultValue={task.owner ?? ""} required>
            <option value="">Choose staff</option>
            {staff.map((user) => <option key={user.user_id} value={user.user_id}>{user.user__username}</option>)}
          </select></label>
          <label>Status<select name="complete" defaultValue={String(!!task.completed_at)}>
            <option value="false">Pending</option><option value="true">Complete</option>
          </select></label>
          <label>Task note<input name="detail" maxLength={240} defaultValue={task.detail} /></label>
        </Form>
      </div>)}
    </div>}</Data>
  </section>;
}

export function Inpatient({ scope, intent, openHousekeeping }: { scope: string; intent?: string; openHousekeeping?: () => void }) {
  const root = scope + "inpatient/";
  const [filter, filterBeds] = useState(intent ?? "all");
  const [revision, update] = useState(0);
  const [selected, manage] = useState(0);
  const [notice, setNotice] = useState("");
  const beds = useResource<Bed[]>(root + "beds/", revision);
  const visits = useResource<Visit[]>(root + "visits/", revision);
  const admissions = useResource<Admissions>(root + "admissions/", revision);
  const refresh = () => update((value) => value + 1);
  const available = beds.value?.filter((bed) => !bed.occupied && !bed.needs_cleaning) ?? [];
  const current = admissions.value?.active.find((row) => row.id === selected);
  return <>
    {openHousekeeping && <button className="action" onClick={openHousekeeping}>Bed turnover and housekeeping</button>}
    <button type="button" className="action" onClick={refresh}>Refresh beds and admissions</button>
    {notice && <p role="status">{notice}</p>}
    <div className="clinic-columns">
      <section className="panel queue">
        <h2>Bed availability</h2>
        <label>Bed status<select value={filter} onChange={(event) => filterBeds(event.target.value)}>
          <option value="all">All beds</option><option value="occupied">Occupied</option><option value="available">Available</option>
        </select></label>
        <Form label="Add bed" reset submit={async (data) => {
          await post(root + "beds/", { ward: data.get("ward"), room:data.get("room"), label: data.get("bed_label") });
          refresh(); return "Bed saved.";
        }}>
          <label>Ward<input name="ward" maxLength={100} required /></label>
          <label>Room number<input name="room" maxLength={60}/></label>
          <label>Bed label<input name="bed_label" maxLength={60} required /></label>
        </Form>
        <Data state={beds}>{(rows) => rows.length ? <>
          <p>{available.length} ready · {rows.filter((bed) => bed.occupied).length} occupied · {rows.filter((bed) => bed.needs_cleaning).length} in housekeeping</p>
          {((filter === "available" && !available.length) || (filter === "occupied" && available.length === rows.length))
            && <p role="status">No {filter} beds.</p>}
          <table><thead><tr><th scope="col">Ward</th><th scope="col">Bed</th><th scope="col">Status</th></tr></thead>
            <tbody>{rows.filter((bed) => filter === "all" || (filter === "occupied" ? bed.occupied : !bed.occupied && !bed.needs_cleaning)).map((bed) => <tr key={bed.id}>
              <td>{bed.ward} {bed.room}</td><td>{bed.label}</td>
              <td><span className={bed.occupied || bed.needs_cleaning ? "status waiting" : "status consulting"}>{bed.occupied ? "Occupied" : bed.needs_cleaning ? "Pending housekeeping" : "Available"}</span></td>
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
        <DischargeChecklist path={root + `admissions/${current.id}/checklist/`} revision={revision} refresh={refresh} />
        <Form label="Record discharge" submit={async () => {
          if (!window.confirm("Record discharge and free the assigned bed?")) return "";
          await post(root + `admissions/${current.id}/change/`, { action: "discharge", version: current.version });
          setNotice("Discharge recorded. Housekeeping must clear the bed before the next admission."); manage(0); refresh(); return "";
        }} />
      </div>}
    </section>
    <section className="panel queue">
      <h2>Recent discharges</h2>
      <Data state={admissions}>{(result) => <AdmissionList rows={result.recent} />}</Data>
    </section>
  </>;
}
