import { patientDisplayName, staffDisplayName } from "./displayNames";
import { useState } from "react";
import { post, useResource } from "./live";
import { QRCode } from "./qrCode";
import { Data, Form, type Props } from "./workflow";

const iso = (fields: FormData, name: string) => {
  const value = String(fields.get(name) ?? "");
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) throw new Error("Enter a date and time.");
  return value + ":00+05:30";
};
const clock = (value: string) => new Date(value).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) + " IST";
type Option = { id: number; name: string };
type Staff = { user_id: number; user__username: string };
function selectOptions(items: Option[]) {
  return items.map(({id, name}) => <option value={id} key={id}>{name}</option>);
}
function Select({ name, label, items, required = true }: { name: string; label: string; items: Option[]; required?: boolean }) {
  return <label>{label}<select name={name} required={required}><option value="">Select</option>{selectOptions(items)}</select></label>;
}
const staffOptions = (rows: Staff[]) => rows.map(({user_id, user__username}) => ({id: user_id, name: staffDisplayName(user__username)}));

type Asset = {id: number; asset_id: string; name: string; department: string; location: string; operational: boolean; service_due: string; overdue: boolean};
type EquipmentState = {assets: Asset[]; may_manage: boolean};
type Ticket = {id: number; description: string; technician: string | null; maintenance_date: string | null; completed_at: string | null; resolution: string};

function EquipmentIssue({ path, name, scope, assetId, mayManage, revision, refresh }: {
  path: string; name: string; scope: string; assetId: number; mayManage: boolean; revision: number; refresh: () => void;
}) {
  const tickets = useResource<{technicians: Staff[]; tickets: Ticket[]}>(mayManage ? path : null, revision);
  const facility = scope.split("/")[3];
  const qrLink = new URL(`?crm=1#equipment-issue-${facility}-${assetId}`, window.location.href).href;
  return <section className="panel workflow-settings"><h2>{name}</h2>
    <QRCode value={qrLink} label="Equipment issue reporting QR label" />
    <p><a href={qrLink}>Open equipment reporting link</a></p>
    <Form label="Report equipment issue" reset submit={async (form) => {
      await post(path, Object.fromEntries(form)); refresh(); return "Issue recorded. Equipment marked out of service.";
    }}><label>Issue description<textarea name="description" maxLength={1000} required /></label></Form>
    {mayManage && <Data state={tickets}>{({technicians, tickets: history}) => <>
      <h3>Service history</h3>
      {history.map((row) => <article className="panel workflow-settings" key={row.id}>
        <h4>{row.description}</h4><p>{row.technician ?? "Unassigned"} · {row.maintenance_date ?? "No maintenance date"}</p>
        {row.completed_at ? <p>Completed · {row.resolution}</p> : <Form label="Save maintenance" submit={async (form) => {
          const {technician, next_due, ...fields} = Object.fromEntries(form);
          await post(scope + `operations/equipment/tickets/${row.id}/service/`, {
            ...fields, ...(technician ? {technician} : {}), ...(next_due ? {next_due} : {}),
          }); refresh(); return "Service record updated.";
        }}>
          <Select name="technician" label="Technician" items={staffOptions(technicians)} required={!row.technician} />
          <label>Maintenance date<input type="date" name="maintenance_date" defaultValue={row.maintenance_date ?? ""} required /></label>
          <label>Work completed<input name="resolution" maxLength={500} defaultValue={row.resolution} /></label>
          <label>Next due date (enter to close ticket)<input type="date" name="next_due" /></label>
        </Form>}
      </article>)}
      {!history.length && <p>No service tickets yet.</p>}
    </>}</Data>}
  </section>;
}

export function Equipment({scope, departments, intent, revision, refresh}: Props) {
  const path = scope + "operations/equipment/";
  const data = useResource<EquipmentState>(path, revision);
  const [id, select] = useState(Number(intent ?? 0));
  const [filter, setFilter] = useState("all");
  return <Data state={data}>{({assets, may_manage}) => <>
    {id > 0 && <EquipmentIssue key={id} name={assets.find(asset => asset.id === id)?.name ?? "Equipment issue reporting"}
      path={path + `${id}/tickets/`} scope={scope} assetId={id} mayManage={may_manage} revision={revision} refresh={refresh} />}
    <section className="panel workflow-settings"><h2>Equipment register</h2>
      {may_manage && <Form label="Add asset" reset submit={async (form) => {
        await post(path, Object.fromEntries(form)); refresh(); return "Asset added.";
      }}>
        <label>Asset identifier<input name="asset_id" required maxLength={60} /></label>
        <label>Equipment name<input name="name" required maxLength={120} /></label>
        <Select name="department" label="Department" items={departments} />
        <label>Location<input name="location" required maxLength={120} /></label>
        <label>Service due<input name="service_due" type="date" required /></label>
      </Form>}
      <label>Worklist<select value={filter} onChange={(event) => setFilter(event.target.value)}>
        <option value="all">All assets</option><option value="overdue">Overdue service</option><option value="offline">Out of service</option>
      </select></label>
      <ul className="timeline">{assets.filter((row) => filter === "all" || (filter === "overdue" ? row.overdue : !row.operational))
        .map((row) => <li key={row.id}><strong>{row.name} · {row.asset_id}</strong>
          <p>{row.department} · {row.location} · {row.operational ? "Operational" : "Out of service"}</p>
          <p>Service due {row.service_due}{row.overdue && " · Overdue"}</p>
          <button className="action" onClick={() => select(row.id)}>Open asset and issue form</button>
        </li>)}</ul>
    </section>
  </>}</Data>;
}

type TheatreState = {
  may_manage: boolean; may_add_room: boolean; rooms: Option[]; staff: Staff[]; equipment: Option[];
  visits: {id: number; patient__name: string; admission__id: number | null}[];
  bookings: {id: number; theatre: string; visit: number; patient: string; procedure: string; surgeon: string;
    anaesthetist: string; equipment: string[]; starts_at: string; ends_at: string; status: string; reason: string;
    preop_ready: boolean; consent: string}[];
};
export function Theatre({scope, revision, refresh}: Props) {
  const path = scope + "operations/theatre/";
  const [day, setDay] = useState("");
  const [selected, select] = useState(0);
  const data = useResource<TheatreState>(path, revision);
  return <Data state={data}>{({may_manage, may_add_room, rooms, staff, equipment, visits, bookings}) => <>
    {may_add_room && <section className="panel"><h2>Theatre room setup</h2>
      <Form label="Add theatre" reset submit={async (form) => { await post(path + "rooms/", Object.fromEntries(form));
        refresh(); return "Theatre room saved."; }}>
        <label>Room name<input name="name" required maxLength={100} /></label>
      </Form>
    </section>}
    {may_manage && <section className="panel workflow-settings"><h2>Schedule a procedure</h2>
      <Form label="Book theatre" submit={async (form) => {
        const {visit, ...fields} = Object.fromEntries(form);
        const admission = visits.find(row => String(row.id) === visit)?.admission__id;
        await post(path, {...fields, visit, equipment: form.getAll("equipment"),
          ...(admission ? {admission} : {}), starts_at: iso(form, "starts_at"), ends_at: iso(form, "ends_at")});
        refresh(); return "Theatre booked.";
      }}>
        <Select name="theatre" label="Theatre" items={rooms} />
        <Select name="visit" label="Patient visit" items={visits.map(row => ({id: row.id, name: `V-${row.id} · ${patientDisplayName(row.patient__name)}`}))} />
        <Select name="surgeon" label="Surgeon" items={staffOptions(staff)} />
        <Select name="anaesthetist" label="Anaesthesia clinician" items={staffOptions(staff)} />
        <label>Equipment (optional)<select name="equipment" multiple>{selectOptions(equipment)}</select></label>
        <label>Procedure<input name="procedure" maxLength={150} required /></label>
        <label>Starts (IST)<input name="starts_at" type="datetime-local" required /></label>
        <label>Ends (IST)<input name="ends_at" type="datetime-local" required /></label>
      </Form>
    </section>}
    <section className="panel workflow-settings"><h2>Theatre calendar</h2>
      <label>Calendar date (IST)<input type="date" value={day} onChange={(event) => setDay(event.target.value)} /></label>
      <ol className="timeline">{bookings.filter((row) => !day ||
        new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Kolkata", year:"numeric", month:"2-digit", day:"2-digit"}).format(new Date(row.starts_at)) === day)
        .map((row) => <li key={row.id}>
          <strong>{row.procedure} · {row.theatre} · {row.status}</strong>
          <p>{clock(row.starts_at)} → {clock(row.ends_at)}</p><p>{patientDisplayName(row.patient)} · V-{row.visit}</p>
          <p>{row.surgeon} · Anaesthesia: {row.anaesthetist}{row.equipment.length > 0 && ` · ${row.equipment.join(", ")}`}</p>
          <p>Checklist: {row.preop_ready ? "Ready" : "Pending"} · Consent: {row.consent}</p>
          {row.reason && <p>Last change: {row.reason}</p>}
          {may_manage && row.status !== "Cancelled" && <button className="action" onClick={() => select(selected === row.id ? 0 : row.id)}>Manage booking</button>}
          {selected === row.id && <>
            <Form label="Save pre-op readiness" submit={async (form) => {
              await post(path + `${row.id}/`, {action: "checklist", preop_ready: form.has("ready")});
              refresh(); return "Checklist updated.";
            }}><label className="check-control"><input type="checkbox" name="ready" defaultChecked={row.preop_ready} /> Checklist ready</label></Form>
            <Form label="Reschedule" submit={async (form) => {
              await post(path + `${row.id}/`, {action: "reschedule", reason: form.get("reason"),
                starts_at: iso(form, "starts_at"), ends_at: iso(form, "ends_at")});
              refresh(); return "Theatre rescheduled.";
            }}>
              <label>New start (IST)<input name="starts_at" type="datetime-local" required /></label>
              <label>New end (IST)<input name="ends_at" type="datetime-local" required /></label>
              <label>Rescheduling reason<input name="reason" maxLength={500} required /></label>
            </Form>
            <Form label="Record cancellation or postponement" submit={async (form) => {
              await post(path + `${row.id}/`, Object.fromEntries(form)); refresh(); return "Schedule updated.";
            }}>
              <label>Action<select name="action"><option value="postpone">Postpone</option><option value="cancel">Cancel</option></select></label>
              <label>Reason<input name="reason" maxLength={500} required /></label>
            </Form>
          </>}
        </li>)}</ol>
    </section>
  </>}</Data>;
}

type Template = {id: number; title: string; language: string; version: number; body: string; approved_at: string | null};
type ConsentState = {
  setup: string; visits: {id: number; patient__name: string}[];
  procedures: {id: number; visit_id: number; procedure: string}[];
  records: {id: number; visit: number; patient: string; template: string; version: number; language: string; signer: string;
    relationship: string; signed_at: string; withdrawn_at: string | null; withdrawal_reason: string}[];
};
export function Consent({ scope, roles, revision, refresh }: Props) {
  const path = scope + "operations/consent/";
  const [visit, select] = useState(0);
  const templates = useResource<Template[]>(path + "templates/", revision);
  const mayRecord = roles.some(role => ["consent", "doctor", "clinician_reviewer"].includes(role));
  const data = useResource<ConsentState>(mayRecord ? path : null, revision);
  return <>
    <section className="panel"><h2>Versioned consent forms</h2>
      {roles.includes("admin") && <Form label="Create template version" reset submit={async (form) => {
        await post(path + "templates/", Object.fromEntries(form)); refresh(); return "Version saved for approval.";
      }}>
        <label>Template title<input name="title" maxLength={120} required /></label>
        <label>Language variant<input name="language" maxLength={30} required /></label>
        <label>Template text<textarea name="body" maxLength={8000} required /></label>
      </Form>}
      <Data state={templates}>{(rows) => <ul className="timeline">{rows.map((row) => <li key={row.id}>
        <details><summary>{row.title} · {row.language} · Version {row.version} · {row.approved_at ? "Approved" : "Draft"}</summary>
          <p className="clinical-note">{row.body}</p>
        </details>
        {roles.includes("admin") && !row.approved_at && <Form label="Approve version" submit={async () => {
          await post(path + `templates/${row.id}/approve/`, {}); refresh(); return "Version approved.";
        }} />}
      </li>)}</ul>}</Data>
    </section>
    {mayRecord && <Data state={data}>{({setup, visits, procedures, records}) => <>
      <section className="panel workflow-settings"><h2>Record signed consent</h2><p>{setup}.</p>
        <Form label="Save signed form" submit={async (form) => {
          form.set("visit", String(visit)); form.set("signed_at", iso(form, "signed_at"));
          if (!form.get("procedure")) form.delete("procedure");
          await post(path, form); refresh(); return "Signed version preserved.";
        }}>
          <label>Patient visit<select value={visit || ""} onChange={(event) => select(Number(event.target.value))} required>
            <option value="">Select visit</option>{visits.map(row => <option key={row.id} value={row.id}>V-{row.id} · {patientDisplayName(row.patient__name)}</option>)}
          </select></label>
          <Select name="procedure" label="Procedure (optional)" required={false} items={procedures.filter(row => row.visit_id === visit)
            .map(row => ({id: row.id, name: row.procedure}))} />
          <Select name="template" label="Approved template" items={(templates.value ?? []).filter(row => row.approved_at)
            .map(row => ({id: row.id, name: `${row.title} · ${row.language} v${row.version}`}))} />
          <label>Signer<input name="signer" maxLength={150} required /></label>
          <label>Relationship<input name="relationship" maxLength={80} placeholder="Self, parent, guardian…" /></label>
          <label>Signed at (IST)<input name="signed_at" type="datetime-local" required /></label>
          <label>Signed evidence<input name="evidence" type="file" required accept=".pdf,.jpg,.jpeg,.png" /></label>
        </Form>
      </section>
      <section className="panel workflow-settings"><h2>Signed and withdrawn records</h2>
        <ol className="timeline">{records.map((row) => <li key={row.id}>
          <strong>{patientDisplayName(row.patient)} · V-{row.visit} · {row.template} v{row.version} ({row.language})</strong>
          <p>{row.signer}{row.relationship && ` · ${row.relationship}`} · {clock(row.signed_at)}</p>
          <a className="action" href={`/api/v1/${path}${row.id}/`}>Download signed evidence</a>
          {row.withdrawn_at ? <p>Withdrawn · {row.withdrawal_reason}</p> : <Form label="Record withdrawal" submit={async (form) => {
            await post(path + `${row.id}/`, Object.fromEntries(form)); refresh(); return "Consent withdrawn.";
          }}><label>Reason<input name="reason" maxLength={500} required /></label></Form>}
        </li>)}</ol>
      </section>
    </>}</Data>}
  </>;
}

type TransportState = {may_manage: boolean; staff: Staff[]; tasks: {id: number; mode: string; pickup: string; destination: string;
  requested_at: string; department: string; status: string; status_label: string; assignee: string | null; reason: string; visit: number | null}[]};
export function Transport({scope, departments, roles, revision, refresh}: Props) {
  const path = scope + "operations/transport/";
  const data = useResource<TransportState>(path, revision);
  return <Data state={data}>{({may_manage, staff, tasks}) => <>
    {may_manage && <section className="panel"><h2>Request patient transport</h2>
      <Form label="Request transport" reset submit={async (form) => {
        const {visit, ...fields} = Object.fromEntries(form);
        await post(path, {...fields, ...(visit ? {visit} : {}), requested_at: iso(form, "requested_at")});
        refresh(); return "Transport request saved.";
      }}>
        <Select name="department" label="Requesting department" items={departments} />
        <label>CareOS visit number (optional)<input type="number" name="visit" min={1} /></label>
        <label>Transport type<select name="mode"><option value="porter">Porter</option>
          <option value="wheelchair">Wheelchair</option><option value="stretcher">Stretcher</option></select></label>
        <label>Pickup location<input name="pickup" required maxLength={120} /></label>
        <label>Destination<input name="destination" required maxLength={120} /></label>
        <label>Requested time (IST)<input name="requested_at" type="datetime-local" required /></label>
      </Form>
    </section>}
    <section className="panel workflow-settings"><h2>Transport worklist</h2>
      <div className="workflow-rule-grid">{tasks.map((row) => <article className="panel" key={row.id}>
        <h3>{row.mode} · {row.status_label}</h3>
        <p>{row.pickup} → {row.destination}</p><p>{row.department} · {clock(row.requested_at)}</p>
        <p>{row.assignee ?? "Unassigned"}{row.visit && ` · V-${row.visit}`}</p>
        {row.reason && <p>{row.reason}</p>}
        {may_manage && ["requested", "assigned"].includes(row.status) && <Form label="Assign porter" submit={async (form) => {
          await post(path + `${row.id}/`, {action: "assign", ...Object.fromEntries(form)});
          refresh(); return "Porter assigned.";
        }}><Select name="assignee" label="Transport staff" items={staffOptions(staff)} /></Form>}
        {roles.includes("transport") && ["assigned", "picked_up"].includes(row.status) &&
          <Form label={row.status === "assigned" ? "Confirm pickup" : "Confirm arrival"} submit={async () => {
            await post(path + `${row.id}/`, {action: row.status === "assigned" ? "pickup" : "arrive"});
            refresh(); return "Transport status updated.";
          }} />}
        {may_manage && !["arrived", "cancelled"].includes(row.status) && <Form label="Cancel request" submit={async (form) => {
          await post(path + `${row.id}/`, {action: "cancel", reason: form.get("reason")});
          refresh(); return "Transport cancelled.";
        }}><label>Cancellation reason<input name="reason" required maxLength={240} /></label></Form>}
      </article>)}</div>
      {!tasks.length && <p>No transport requests in your worklist.</p>}
    </section>
  </>}</Data>;
}
