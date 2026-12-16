import { staffDisplayName } from "./displayNames";
import { useRef, useState } from "react";
import { post, useResource } from "./live";
import { clinicDate, Data, Form, type Props } from "./workflow";

type FileLink = { id: number; label: string };
type Staff = { user_id: number; user__username: string };
function StaffSelect({ name, label, staff, initial }: { name: string; label: string; staff: Staff[]; initial?: number }) {
  return <label>{label}<select name={name} required defaultValue={initial ?? ""}>
    <option value="">Select staff</option>{staff.map((row) => <option key={row.user_id} value={row.user_id}>{staffDisplayName(row.user__username)}</option>)}
  </select></label>;
}
function Files({ path, files, allowed, refresh }: { path: string; files: FileLink[]; allowed: boolean; refresh: () => void }) {
  return <>
    {!!files.length && <ul>{files.map((file) => <li key={file.id}>
      <a href={`/api/v1/${path}${file.id}/`}>{file.label}</a>
    </li>)}</ul>}
    {allowed && <Form label="Upload supporting document" reset submit={async (form) => {
      await post(path, form); refresh(); return "Document uploaded.";
    }}>
      <label>Document label<input name="label" required maxLength={100} /></label>
      <label>Private attachment<input type="file" name="file" accept=".pdf,.jpg,.jpeg,.png" required /></label>
    </Form>}
  </>;
}

type IncidentState = {may_review: boolean; reviewers: Staff[]; cases: {
  id: number; category: string; location: string; occurred_at: string; reporter: string; description: string;
  reviewer: string | null; due_date: string | null; closed_at: string | null; corrective_action: string; files: FileLink[];
}[]};
export function Incidents({scope, revision, refresh}: Props) {
  const path = scope + "operations/incidents/";
  const data = useResource<IncidentState>(path, revision);
  const [active, select] = useState(0);
  return <>
    <section className="panel"><h2>Report a safety incident or near miss</h2>
      <Form label="Submit incident report" reset submit={async (form) => {
        const fields = Object.fromEntries(form);
        await post(path, {...fields, occurred_at: String(fields.occurred_at) + ":00+05:30"});
        refresh(); return "Restricted incident report saved.";
      }}>
        <label>Category<select name="category">
          {["near miss", "safety incident", "equipment incident", "other"].map(value => <option key={value}>{value}</option>)}
        </select></label>
        <label>Location<input name="location" maxLength={120} required /></label>
        <label>Occurred at (IST)<input name="occurred_at" type="datetime-local" required /></label>
        <label>Description<textarea name="description" maxLength={3000} required /></label>
      </Form>
    </section>
    <section className="panel workflow-settings"><h2>Restricted incident worklist</h2>
      <Data state={data}>{({may_review, reviewers, cases}) => !cases.length ? <p>No visible cases.</p> : <ol className="timeline">
        {cases.map(row => <li key={row.id}>
          <strong>{row.category} · {row.location} · {row.closed_at ? "Closed" : "Open"}</strong>
          <p>Reported by {row.reporter} · {new Date(row.occurred_at).toLocaleString("en-IN", {timeZone: "Asia/Kolkata"})} IST</p>
          <button className="action" onClick={() => select(active === row.id ? 0 : row.id)}> {active === row.id ? "Hide case" : "Open case"}</button>
          {active === row.id && <>
            <p className="clinical-note">{row.description}</p>
            <p>Reviewer: {row.reviewer ?? "Unassigned"} · Due: {row.due_date ?? "Not set"}</p>
            {row.corrective_action && <p>{row.corrective_action}</p>}
            <Files path={path + `${row.id}/files/`} files={row.files} allowed={!row.closed_at} refresh={refresh} />
            {may_review && !row.closed_at && <Form label="Save review" submit={async (form) => {
              await post(path + `${row.id}/review/`, Object.fromEntries(form));
              refresh(); return "Incident review saved.";
            }}>
              <StaffSelect name="reviewer" label="Reviewer" staff={reviewers}
                initial={reviewers.find(person => person.user__username === row.reviewer)?.user_id} />
              <label>Due date<input name="due_date" type="date" defaultValue={row.due_date ?? clinicDate()} required /></label>
              <label>Corrective action<textarea name="corrective_action" maxLength={1000} defaultValue={row.corrective_action} /></label>
              <label className="check-control"><input name="close" type="checkbox" value="true" /> Close case</label>
            </Form>}
          </>}
        </li>)}
      </ol>}</Data>
    </section>
  </>;
}

type PurchaseState = {
  may_configure: boolean; approval_limit: string | null;
  suppliers: {id: number; name: string; contact: string}[]; supplies: {id: number; name: string}[];
  orders: {id: number; supply: string; quantity: number; remaining: number; purpose: string;
    requester: string; order: string | null; can_approve: boolean; approved_quote: number | null;
    quotes: {id: number; supplier: string; unit_price: string; reference: string}[];
    receipts: {id: number; quantity: number; reference: string}[]}[];
};
function ReceiptForm({path, remaining, refresh}: {path: string; remaining: number; refresh: () => void}) {
  const pending = useRef<{id: string; signature: string} | undefined>(undefined);
  return <Form label="Confirm delivery" reset submit={async (form) => {
    const fields = Object.fromEntries(form);
    const signature = JSON.stringify(fields);
    if (pending.current?.signature !== signature) {
      const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), value => value.toString(16).padStart(2,"0")).join("");
      pending.current = {id, signature};
    }
    await post(path, {...fields, request_id: pending.current.id});
    pending.current = undefined; refresh(); return "Delivery recorded and Inventory updated.";
  }}>
    <label>Quantity received<input name="quantity" type="number" min={1} max={remaining} required /></label>
    <label>Supplier invoice reference (optional)<input name="invoice_reference" maxLength={100} /></label>
  </Form>;
}

export function Purchasing({scope, revision, refresh}: Props) {
  const path = scope + "operations/purchases/";
  const data = useResource<PurchaseState>(path, revision);
  const [selected, select] = useState(0);
  return <Data state={data}>{({may_configure, approval_limit, suppliers, supplies, orders}) => <>
    <div className="clinic-columns">
      <section className="panel"><h2>Suppliers</h2>
        <Form label="Add supplier" reset submit={async (form) => {
          await post(path + "suppliers/", Object.fromEntries(form)); refresh(); return "Supplier saved.";
        }}>
          <label>Supplier name<input name="name" required maxLength={120} /></label>
          <label>Contact<input name="contact" maxLength={160} /></label>
        </Form>
        <ul>{suppliers.map(row => <li key={row.id}>{row.name}{row.contact && ` · ${row.contact}`}</li>)}</ul>
      </section>
      <section className="panel"><h2>Purchase requests</h2><p>Facility approval limit: {approval_limit ?? "Awaiting setup"}</p>
        {may_configure && <Form label="Set approval limit" submit={async (form) => {
          await post(path + "limit/", Object.fromEntries(form)); refresh(); return "Limit saved.";
        }}><label>Maximum order total<input name="amount" type="number" min=".01" step=".01" required /></label></Form>}
        <Form label="Create purchase request" reset submit={async (form) => {
          await post(path, Object.fromEntries(form)); refresh(); return "Request saved.";
        }}>
          <label>Inventory supply<select name="supply" required><option value="">Choose supply</option>
            {supplies.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
          <label>Requested quantity<input name="quantity" type="number" min={1} max={1000000} required /></label>
          <label>Purchase purpose<input name="purpose" required maxLength={500} /></label>
        </Form>
      </section>
    </div>
    <section className="panel"><h2>Quotes, orders, and deliveries</h2>
      {!orders.length && <p>No purchase requests.</p>}
      <ol className="timeline">{orders.map(row => <li key={row.id}>
        <strong>{row.order ?? "Request " + row.id} · {row.supply}</strong>
        <p>{row.quantity} ordered · {row.remaining} pending · Requested by {row.requester}</p><p>{row.purpose}</p>
        <button className="action" onClick={() => select(selected === row.id ? 0 : row.id)}>Manage purchase</button>
        {selected === row.id && <>
          <ul>{row.quotes.map(quote => <li key={quote.id}>{quote.supplier} · {quote.unit_price} per unit · {quote.reference}
            {quote.id === row.approved_quote && " · Approved"}</li>)}</ul>
          {!row.order && <Form label="Add supplier quote" reset submit={async (form) => {
            await post(path + `${row.id}/quote/`, Object.fromEntries(form)); refresh(); return "Quote recorded.";
          }}>
            <label>Supplier<select name="supplier" required><option value="">Choose supplier</option>
              {suppliers.map(supplier => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select></label>
            <label>Price per unit<input name="unit_price" type="number" min=".01" step=".01" required /></label>
            <label>Quote reference<input name="reference" required maxLength={100} /></label>
          </Form>}
          {!row.order && row.can_approve && <Form label="Approve purchase order" submit={async (form) => {
            await post(path + `${row.id}/approve/`, Object.fromEntries(form)); refresh(); return "Purchase order approved.";
          }}>
            <label>Selected quote<select name="quote" required><option value="">Choose quote</option>
              {row.quotes.map(quote => <option key={quote.id} value={quote.id}>{quote.supplier} · {quote.unit_price}</option>)}</select></label>
          </Form>}
          {row.order && row.remaining > 0 && <ReceiptForm key={row.id} remaining={row.remaining} path={path + `${row.id}/receipt/`} refresh={refresh} />}
          <ul>{row.receipts.map(receipt => <li key={receipt.id}>
            Receipt {receipt.id} · {receipt.quantity} received{receipt.reference && ` · Invoice ${receipt.reference}`}
          </li>)}</ul>
        </>}
      </li>)}</ol>
    </section>
  </>}</Data>;
}

type InternationalState = { enabled: boolean; may_configure: boolean; staff: Staff[]; cases: {
  id: number; enquiry: number; name: string; country: string; language: string; interpreter_needed: boolean; coordinator: string;
  coordinator_id: number; due_date: string; requested_appointment: string; next_action: string; appointment: number | null;
  patient: number | null; closed: boolean; documents: FileLink[];
}[]};
export function International({scope, roles, revision, refresh, open}: Props) {
  const path = scope + "operations/international/";
  const data = useResource<InternationalState>(path, revision);
  const [active, select] = useState(0);
  return <Data state={data}>{({enabled, may_configure, staff, cases}) => <>
    <section className="panel"><h2>International desk settings</h2>
      <p role="status">{enabled ? "Enabled at this facility" : "Awaiting facility setup"}</p>
      {may_configure && <Form key={String(enabled)} label="Save desk settings" submit={async (form) => {
        await post(path + "settings/", Object.fromEntries(form)); refresh(); return "Desk settings saved.";
      }}>
        <label>International desk<select name="enabled" defaultValue={String(enabled)}>
          <option value="false">Disabled</option><option value="true">Enabled</option></select></label>
      </Form>}
    </section>
    {enabled && <>
      <section className="panel workflow-settings"><h2>New international enquiry</h2>
        <Form label="Create international enquiry" reset submit={async (form) => {
          await post(path, Object.fromEntries(form)); refresh(); return "International enquiry saved.";
        }}>
          <label>Caller or patient name<input name="name" maxLength={150} required /></label>
          <label>Phone<input name="phone" type="tel" maxLength={30} /></label>
          <label>Source<select name="source"><option value="phone">Phone</option><option value="website">Website</option>
            <option value="whatsapp">WhatsApp</option></select></label>
          <label>Country<input name="country" maxLength={80} required /></label>
          <label>Preferred language<input name="language" maxLength={80} required /></label>
          <StaffSelect name="coordinator" label="Coordinator" staff={staff} />
          <label>Due date<input name="due_date" type="date" defaultValue={clinicDate()} required /></label>
          <label className="check-control"><input type="checkbox" name="interpreter_needed" value="true" /> Interpreter needed</label>
          <label>Requested appointment<input name="requested_appointment" maxLength={240} required /></label>
          <label>Next action<input name="next_action" maxLength={240} required /></label>
        </Form>
      </section>
      <section className="panel workflow-settings"><h2>International enquiry worklist</h2>
        <ol className="timeline">{cases.map(row => <li key={row.id}>
          <strong>{row.name} · {row.country} · {row.language}</strong>
          <p>{row.coordinator} · Due {row.due_date} · {row.interpreter_needed ? "Interpreter needed" : "No interpreter requested"}</p>
          <p>{row.requested_appointment} · Next: {row.next_action}</p>
          {row.appointment && <p>P-{row.patient} · V-{row.appointment}</p>}
          <div className="row-actions">
            <button className="action" onClick={() => select(active === row.id ? 0 : row.id)}>Manage enquiry and documents</button>
            {roles.includes("reception") && !row.closed && <>
              <button className="action" onClick={() => open("patients", `enquiry-${row.enquiry}`)}>Register patient</button>
              <button className="action" onClick={() => open("appointments", `enquiry-${row.enquiry}`)}>Book existing patient</button>
            </>}
          </div>
          {active === row.id && <>
            <Files path={path + `${row.id}/files/`} files={row.documents} allowed refresh={refresh} />
            <Form label="Save next action" submit={async (form) => {
              await post(path + `${row.id}/`, Object.fromEntries(form)); refresh(); return "Case updated.";
            }}>
              <StaffSelect name="coordinator" label="Coordinator" staff={staff} initial={row.coordinator_id} />
              <label>Interpreter<select name="interpreter_needed" defaultValue={String(row.interpreter_needed)}>
                <option value="true">Needed</option><option value="false">Not requested</option></select></label>
              <label>Requested appointment<input name="requested_appointment" maxLength={240} required defaultValue={row.requested_appointment} /></label>
              <label>Next action<input name="next_action" maxLength={240} required defaultValue={row.next_action} /></label>
            </Form>
          </>}
        </li>)}</ol>
        {!cases.length && <p>No international enquiries.</p>}
      </section>
    </>}
  </>}</Data>;
}
