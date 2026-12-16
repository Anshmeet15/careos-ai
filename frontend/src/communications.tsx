import { patientDisplayName } from "./displayNames";
import { useRef, useState } from "react";
import { post, useResource } from "./live";
import { AppointmentDateFields, Data, Form, PatientSearch, scheduledAt, type Patient, type Props } from "./workflow";

type Template = { id: number; title: string; language: string; body: string; approved_at: string | null };
type Consent = { channel: string; purpose: string; allowed: boolean };
type Message = { id: number; channel: string; purpose: string; body: string; status: string; created_at: string };
type Campaign = { id: number; title: string; channel: string; executed_at: string | null; scheduled_at: string; simulated: number; suppressed: number };
const channels = { call: "Phone call", sms: "SMS", email: "Email", whatsapp: "WhatsApp" };

function Channel({ calls = false }: { calls?: boolean }) {
  return <label>Channel<select name="channel">
    {Object.entries(channels).filter(([id]) => calls || id !== "call").map(([id, label]) => <option key={id} value={id}>{label}</option>)}
  </select></label>;
}

function Purpose() {
  return <label>Purpose<select name="purpose"><option value="care">Care coordination</option>
    <option value="campaign">Campaign</option></select></label>;
}

function Templates({ scope, revision, refresh }: Props) {
  const path = scope + "communications/templates/";
  const templates = useResource<Template[]>(path, revision);
  return <section className="panel workflow-settings"><h2>Message templates</h2>
    <Form label="Create template" reset submit={async (data) => {
      await post(path, Object.fromEntries(data)); refresh(); return "Draft template saved.";
    }}>
      <label>Title<input name="title" maxLength={120} required /></label>
      <label>Language<select name="language"><option value="en">English</option><option value="hi">Hindi</option></select></label>
      <label>Message<textarea name="body" required maxLength={1200} /></label>
    </Form>
    <Data state={templates}>{(rows) => rows.length ? <ul>{rows.map((row) => <li key={row.id}>
      <strong>{row.title}</strong> · {row.language.toUpperCase()} · {row.approved_at ? "Approved" : "Draft"}
      <p>{row.body}</p>
      {!row.approved_at && <Form label="Approve template" submit={async () => {
        await post(path + `${row.id}/approve/`, {}); refresh(); return "Template approved.";
      }} />}
    </li>)}</ul> : <p>No templates yet.</p>}</Data>
  </section>;
}

function PatientCommunication({ scope, patient, revision, refresh }: Pick<Props, "scope" | "revision" | "refresh"> & { patient: Patient }) {
  const base = scope + `communications/patients/${patient.id}/`;
  const consent = useResource<Consent[]>(base + "consent/", revision);
  const messages = useResource<Message[]>(base + "messages/", revision);
  const templates = useResource<Template[]>(scope + "communications/templates/", revision);
  const key = useRef("");
  const signature = useRef("");
  function requestId(data: object) {
    const values = JSON.stringify(data);
    if (signature.current !== values || !key.current) {
      signature.current = values;
      key.current = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
    }
    return key.current;
  }
  async function record(data: object) {
    const row = await post<{ status: string }>(base + "messages/", { ...data, request_id: requestId(data) });
    key.current = ""; refresh(); return row.status === "logged" ? "Call logged." : "Delivery simulated locally.";
  }
  return <>
    <section className="panel workflow-settings"><h2>{patientDisplayName(patient.name)} · P-{patient.id}</h2>
      <h3>Channel preferences and consent</h3>
      <Data state={consent}>{(rows) => rows.length ? <ul>{rows.map((row) => <li key={row.channel + row.purpose}>
        {channels[row.channel as keyof typeof channels]} · {row.purpose === "care" ? "Care coordination" : "Campaign"} · {row.allowed ? "Opted in" : "Opted out"}
      </li>)}</ul> : <p>No opt-ins recorded.</p>}</Data>
      <Form label="Save preference" submit={async (data) => {
        await post(base + "consent/", Object.fromEntries(data)); refresh(); return "Preference saved.";
      }}>
        <Channel calls /><Purpose />
        <label>Permission<select name="allowed"><option value="false">Opt out</option><option value="true">Opt in</option></select></label>
      </Form>
    </section>
    <div className="clinic-columns workflow-settings">
      <section className="panel"><h2>Manual call log</h2>
        <Form label="Log call" reset submit={(data) => record({ ...Object.fromEntries(data), channel: "call" })}>
          <Purpose /><label>Call notes<textarea name="body" maxLength={1200} required /></label>
        </Form>
      </section>
      <section className="panel"><h2>Test message</h2><p className="muted">Live providers are awaiting setup.</p>
        <Data state={templates}>{(items) => <Form label="Simulate delivery" submit={(data) => record(Object.fromEntries(data))}>
          <Channel /><Purpose /><label>Approved template<select name="template" required><option value="">Select a template</option>
            {items.filter((row) => row.approved_at).map((row) => <option key={row.id} value={row.id}>{row.title} · {row.language.toUpperCase()}</option>)}
          </select></label>
        </Form>}</Data>
      </section>
    </div>
    <section className="panel"><h2>Communication history</h2>
      <Data state={messages}>{(rows) => rows.length ? <ol className="timeline">{rows.map((row) => <li key={row.id}>
        <strong>{channels[row.channel as keyof typeof channels]} · {row.status}</strong>
        <span>{new Date(row.created_at).toLocaleString()}</span><p>{row.body}</p>
      </li>)}</ol> : <p>No communication recorded.</p>}</Data>
    </section>
  </>;
}

export function Communications(props: Props) {
  const patientId = /^patient-(\d+)$/.exec(props.intent ?? "")?.[1];
  const preset = useResource<{ patient: Patient }>(patientId ? props.scope + `patients/${patientId}/` : null);
  const [chosen, choose] = useState<Patient>();
  const patient = chosen ?? preset.value?.patient;
  return <>
    {props.roles.includes("reception") && <>
      <section className="panel"><h2>Find patient</h2><PatientSearch scope={props.scope} chosen={choose} /></section>
      {patient && <PatientCommunication key={patient.id} {...props} patient={patient} />}
    </>}
    {props.roles.includes("admin") && <Templates {...props} />}
  </>;
}

export function Campaigns({ scope, revision, refresh, open }: Props) {
  const path = scope + "campaigns/";
  const templates = useResource<Template[]>(scope + "communications/templates/", revision);
  const campaigns = useResource<Campaign[]>(path, revision);
  return <>
    <section className="panel"><h2>Schedule campaign simulation</h2>
      <p>Choose specific patient IDs or use all patients at this facility. Only patients opted in to campaigns on the selected channel are eligible. Live providers are awaiting setup.</p>
      <button className="action" onClick={() => open("communications")}>Manage templates</button>
      <Data state={templates}>{(rows) => <Form label="Schedule campaign" submit={async (data) => {
        const patientIds = String(data.get("patient_ids") ?? "").trim().split(/[\s,]+/).filter(Boolean)
          .map((value) => value.replace(/^P-/i, ""));
        if (patientIds.some((id) => !/^\d+$/.test(id))) throw new Error("Use patient IDs such as P-23 or 23.");
        await post(path, { title: data.get("title"), template: data.get("template"), channel: data.get("channel"),
          patient_ids: patientIds, scheduled_at: scheduledAt(data) });
        refresh(); return "Campaign scheduled.";
      }}>
        <label>Campaign name<input name="title" required maxLength={120} /></label>
        <Channel /><label>Approved template<select name="template" required><option value="">Select a template</option>
          {rows.filter((row) => row.approved_at).map((row) => <option key={row.id} value={row.id}>{row.title}</option>)}
        </select></label>
        <label>Patient IDs (optional, separated by commas)<input name="patient_ids" maxLength={2400} /></label>
        <AppointmentDateFields />
      </Form>}</Data>
    </section>
    <section className="panel workflow-settings"><h2>Campaign results</h2>
      <Data state={campaigns}>{(rows) => rows.length ? <div className="workflow-rule-grid">{rows.map((row) =>
        <section className="panel" key={row.id}><h3>{row.title}</h3>
          <p>{row.channel} · {new Date(row.scheduled_at).toLocaleString()}</p>
          {row.executed_at ? <p>{row.simulated} simulated · {row.suppressed} opted out or missing consent</p> : <>
            <Form label="Test send" submit={async () => { await post(path + `${row.id}/run/`, { test: true }); return "Test simulated."; }} />
            <Form label="Run due campaign" submit={async () => { await post(path + `${row.id}/run/`, {}); refresh(); return "Campaign simulated."; }} />
          </>}
        </section>)}</div> : <p>No campaigns scheduled.</p>}</Data>
    </section>
  </>;
}
