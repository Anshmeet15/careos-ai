import { useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Request = {
  id: number; patient: string; patient_id: number | null; phone: string; address: string;
  items: { name: string }[]; mode: "centre" | "home" | "callback";
  status: "pending" | "confirmed"; preferred: string | null; created: string; uploaded: boolean;
};

const modes = { centre: "Centre visit", home: "Home collection", callback: "Callback" };
const labels = { confirmed: "Confirm request", contacted: "Mark contacted", declined: "Decline request",
  completed: "Mark completed", cancelled: "Cancel request" };
const date = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" });

export function LabRequestDesk({ scope }: { scope: string }) {
  const [revision, refresh] = useState(0);
  const path = scope + "lab-requests/";
  const data = useResource<Request[]>(path, revision);
  function reload() { refresh((value) => value + 1); }
  return <section className="panel">
    <p>Website and patient portal requests awaiting contact, confirmation or collection.</p>
    <button type="button" className="action" onClick={reload}>Refresh requests</button>
    <Data state={data}>{(rows) => rows.length ? rows.map((row) => {
      const actions: (keyof typeof labels)[] = row.status === "confirmed"
        ? ["completed", "cancelled"] : [row.mode === "callback" ? "contacted" : "confirmed", "declined"];
      return <section className="panel" key={row.id} aria-label={`Lab request #${row.id}`}>
        <h2>Lab request #{row.id} · {row.status === "pending" ? "Pending" : "Confirmed"}</h2>
        <p>{row.patient} · {row.patient_id ? "Patient portal" : "Website guest"} · {modes[row.mode]}</p>
        <p>{row.items.map((item) => item.name).join(", ") || "No test selected"}</p>
        <p>{row.preferred ? "Preferred" : "Requested"} · {date.format(new Date(row.preferred ?? row.created))} IST</p>
        {row.phone && <p><a href={`tel:${row.phone}`}>{row.phone}</a></p>}
        {row.address && <p>{row.address}</p>}
        {row.uploaded && <a href={`/api/v1/${path}${row.id}/prescription/`}>Download prescription</a>}
        <Form key={row.status} label="Update request" submit={async (form) => {
          await post(path, { id: row.id, status: form.get("status") });
          reload();
          return "Request updated.";
        }}>
          <label>Action<select name="status" required defaultValue="">
            <option value="">Select an action</option>
            {actions.map((action) => <option key={action} value={action}>{labels[action]}</option>)}
          </select></label>
        </Form>
      </section>;
    }) : <p role="status">No pending or confirmed lab requests.</p>}</Data>
  </section>;
}
