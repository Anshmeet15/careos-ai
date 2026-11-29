import { useEffect, useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Patient = { id: number; name: string };
type Attachment = {
  id: number; title: string; job: string; status: "queued" | "running" | "ready" | "failed";
  uploaded_at: string; text?: string; version?: number;
};
const labels = { queued: "Queued", running: "Extracting text", ready: "Draft ready", failed: "OCR failed" };

function Draft({ document, save }: { document: Attachment; save: (data: FormData) => Promise<string> }) {
  return <Form label="Save corrected draft" submit={save}>
    <label>OCR text<textarea name="text" defaultValue={document.text ?? ""} maxLength={50000} /></label>
  </Form>;
}

function AttachmentDetail({ path, canUpload, refresh }: { path: string; canUpload: boolean; refresh: () => void }) {
  const [revision, update] = useState(0);
  const data = useResource<Attachment>(path, revision);
  const status = data.value?.status;
  useEffect(() => {
    if (status !== "queued" && status !== "running") return;
    const timer = window.setInterval(() => update((n) => n + 1), 1500);
    return () => window.clearInterval(timer);
  }, [status]);

  return <Data state={data}>{(document) => <section className="panel">
    <h2>{document.title}</h2>
    <p role="status"><span className={`status ${document.status === "ready" ? "consulting" : "waiting"}`}>{labels[document.status]}</span></p>
    <p>Job ID <code>{document.job}</code></p>
    <p><a href={`/api/v1/${path}original/`}>Download original image</a></p>
    {document.status === "failed" && <>
      <p>OCR could not extract text. The original is still available.</p>
      {canUpload && <Form label="Retry OCR" submit={async () => {
        await post(path + "retry/", {}); update((n) => n + 1); refresh(); return "OCR retried.";
      }} />}
    </>}
    {document.status === "ready" && document.version !== undefined &&
      <Draft key={document.version} document={document} save={async (form) => {
        await post(path, { text: form.get("text"), version: document.version });
        update((n) => n + 1); return "Draft saved.";
      }} />}
  </section>}</Data>;
}

function History({ path, canUpload }: { path: string; canUpload: boolean }) {
  const [selected, select] = useState(0);
  const [revision, update] = useState(0);
  const history = useResource<Attachment[]>(path, revision);
  const [latest, setLatest] = useState<Attachment>();
  const refresh = () => update((n) => n + 1);
  return <div className="clinic-columns">
    <section className="panel">
      <h2>Attachment history</h2>
      {canUpload && <Form label="Upload and extract text" reset submit={async (data) => {
        const attachment = await post<Attachment>(path, data);
        setLatest(attachment); select(attachment.id); refresh(); return "Image uploaded.";
      }}>
        <label>Document title<input name="title" required maxLength={120} /></label>
        <label>English document image<input name="image" type="file" accept="image/png,image/jpeg" required /></label>
        <p>PNG or JPEG. One image, up to 8 MiB and 12 megapixels.</p>
      </Form>}
      <Data state={history}>{(rows) => {
        const available = latest && !rows.some((row) => row.id === latest.id) ? [latest, ...rows] : rows;
        return available.length ? <label>Attachment
          <select value={selected || ""} onChange={(event) => select(Number(event.target.value))}>
            <option value="">Choose an attachment</option>
            {available.map((row) => <option key={row.id} value={row.id}>{row.title} · {new Date(row.uploaded_at).toLocaleString()}</option>)}
          </select>
        </label> : <p role="status">No attachments for this patient.</p>;
      }}</Data>
    </section>
    {!!selected && <AttachmentDetail key={selected} path={path + selected + "/"} canUpload={canUpload} refresh={refresh} />}
  </div>;
}

export function Documents({ scope, roles }: { scope: string; roles: string[] }) {
  const [patients, setPatients] = useState<Patient[]>();
  const [patient, select] = useState(0);
  const path = scope + "documents/";
  return <>
    <section className="panel documents-search">
      <h2>Find patient documents</h2>
      <p>Attachments are optional. Clinical notes can be typed in Doctor Desk.</p>
      <Form label="Find patient" submit={async (data) => {
        setPatients(await post<Patient[]>(path + "patient-lookup/", Object.fromEntries(data)));
        select(0); return "";
      }}>
        <label>Name or patient number<input name="query" maxLength={150} required /></label>
      </Form>
      {patients && (patients.length ? <label>Patient<select name="document-patient" value={patient || ""}
        onChange={(event) => select(Number(event.target.value))}>
        <option value="">Choose a patient</option>
        {patients.map(({ id, name }) => <option key={id} value={id}>{name} · P-{id}</option>)}
      </select></label> : <p role="status">No matching patients.</p>)}
    </section>
    {!!patient && <History key={patient} path={path + `patients/${patient}/`}
      canUpload={roles.includes("reception") || roles.includes("doctor")} />}
  </>;
}
