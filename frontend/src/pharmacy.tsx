import { patientDisplayName } from "./displayNames";
import { useRef, useState, type ReactNode } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Medicine = { id: number; name: string; stock: number };
type Visit = { id: number; patient__name: string };
type Movement = { id: number; medicine_id: number; returned_from: number | null; medicine: string; visit: number | null; patient: string | null; quantity: number; remaining: number; created_at: string };

function StockForm({ path, visit, visitId, medicine, refresh }: {
  path: string; visit?: Visit[]; visitId?: string; medicine: Medicine; refresh: () => void;
}) {
  const request = useRef<{ id: string; signature: string } | null>(null);
  const dispensing = visit !== undefined;
  return <Form label={dispensing ? "Dispense medicine" : "Receive stock"} reset
    disabled={dispensing && !visit.length} submit={async (data) => {
      const quantity = Number(data.get("quantity"));
      const selected = dispensing ? { visit: Number(data.get("visit")) } : {};
      const signature = JSON.stringify([selected, quantity]);
      if (request.current?.signature !== signature) {
        const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
        request.current = { id, signature };
      }
      await post(path, { ...selected, quantity, request_id: request.current.id });
      request.current = null;
      refresh();
      return dispensing ? "Medicine dispensed." : "Stock received.";
    }}>
    {dispensing && <label>Signed visit<select name="visit" required
      defaultValue={visit.some((row) => String(row.id) === visitId) ? visitId : ""}>
      <option value="">Choose a signed visit</option>
      {visit.map((row) => <option key={row.id} value={row.id}>V-{row.id} · {patientDisplayName(row.patient__name)}</option>)}
    </select></label>}
    <label>Quantity<input name="quantity" type="number" min={1} max={1000000} step={1} required /></label>
    {dispensing && <p>Available stock: {medicine.stock}</p>}
  </Form>;
}

type Batch = { id: number; medicine_id: number; lot: string; expires_on: string; stock: number };
type Prescription = {
  id: number; visit_id: number; visit__patient__name: string; medicine_id: number;
  medicine__name: string; quantity: number; instructions: string;
};
type Stock = { medicines: Medicine[]; batches: Batch[] };

export function Prescribe({ scope, visit, refresh }: { scope: string; visit: number; refresh: () => void }) {
  const stock = useResource<Stock>(scope + "pharmacy/stock/");
  const [revision, update] = useState(0);
  const drafts = useResource<Prescription[]>(scope + `pharmacy/prescriptions/?visit=${visit}`, revision);
  const updated = () => { update(value => value + 1); refresh(); };
  return <section aria-label="Draft prescriptions">
    <Data state={stock}>{({ medicines }) => <Form label="Add draft medicine" reset
    disabled={!medicines.length} submit={async (data) => {
      await post(scope + "pharmacy/prescriptions/", { visit, ...Object.fromEntries(data) });
      updated(); return "Draft medicine added.";
    }}>
    <label>Medicine<select name="medicine" required><option value="">Select medicine</option>
      {medicines.map((medicine) => <option key={medicine.id} value={medicine.id}>{medicine.name}</option>)}</select></label>
    <label>Prescribed quantity<input type="number" min={1} max={1000000} name="quantity" required /></label>
    <label>Dosage and instructions<input name="instructions" maxLength={500} required /></label>
  </Form>}</Data>
    <Data state={drafts}>{items => items.map(item => {
      const path = scope + `appointments/${visit}/prescriptions/${item.id}/draft/`;
      return <details key={item.id}>
        <summary>{item.medicine__name} · {item.quantity}</summary>
        <Form label="Save draft medicine" submit={async data => {
          await post(path, { ...Object.fromEntries(data), action: "update" });
          updated();
          return "Draft medicine updated.";
        }}>
          <label>Quantity<input type="number" min={1} max={1000000} name="quantity" defaultValue={item.quantity} required /></label>
          <label>Dosage and instructions<input name="instructions" maxLength={500} defaultValue={item.instructions} required /></label>
        </Form>
        <Form label="Remove draft medicine" submit={async () => {
          await post(path, { action: "remove" });
          updated();
          return "";
        }} />
      </details>;
    })}</Data>
  </section>;
}

export function MedicineInventory({ scope, revision }: { scope: string; revision: number }) {
  const stock = useResource<Stock>(scope + "pharmacy/stock/", revision);
  return <section className="panel workflow-settings"><h2>Medicine inventory</h2>
    <Data state={stock}>{({ medicines, batches }) => medicines.length ? <div className="clinic-table-wrap">
      <table className="desk-table"><thead><tr><th scope="col">Medicine</th><th scope="col">Total stock</th><th scope="col">Batches and expiry</th></tr></thead>
        <tbody>{medicines.map((medicine) => <tr key={medicine.id}><td>{medicine.name}</td><td>{medicine.stock}</td>
          <td>{batches.filter((batch) => batch.medicine_id === medicine.id).map((batch) => <div key={batch.id}>
            {batch.lot} · {batch.stock} units · expires {batch.expires_on}
          </div>)}</td></tr>)}</tbody>
      </table></div> : <p>No medicines have been entered.</p>}</Data>
  </section>;
}

function TrackedMovement({ path, label, children, refresh }: {
  path: string; label: string; children?: ReactNode; refresh: () => void;
}) {
  const key = useRef("");
  return <Form label={label} reset submit={async (data) => {
    if (!key.current) key.current = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      (byte) => byte.toString(16).padStart(2, "0")).join("");
    await post(path, { ...Object.fromEntries(data), request_id: key.current });
    key.current = ""; refresh(); return "Stock movement recorded.";
  }}>
    {children}
    <label>Quantity<input name="quantity" type="number" min={1} max={1000000} required /></label>
  </Form>;
}

export function Pharmacy({ scope, visitId }: { scope: string; visitId?: string }) {
  const root = scope + "pharmacy/";
  const [revision, update] = useState(0);
  const [selected, select] = useState(0);
  const catalog = useResource<Medicine[]>(root + "medicines/", revision);
  const visits = useResource<Visit[]>(root + "visits/", revision);
  const tracked = useResource<Stock>(root + "stock/", revision);
  const prescriptions = useResource<Prescription[]>(root + "prescriptions/", revision);
  const history = useResource<Movement[]>(root + "history/", revision);
  const refresh = () => update((value) => value + 1);
  return <>
    <div className="clinic-columns">
      <section className="panel">
        <h2>Medicine catalog</h2>
        <Form label="Add medicine" reset submit={async (data) => {
          const medicine = await post<Medicine>(root + "medicines/", { name: data.get("medicine_name") });
          select(medicine.id); refresh(); return "Medicine saved.";
        }}><label>Medicine name<input name="medicine_name" required maxLength={120} /></label></Form>
        <button type="button" className="action" onClick={refresh}>Refresh stock and visits</button>
        <Data state={catalog}>{(items) => items.length ? <label>Medicine
          <select name="medicine" value={items.some((item) => item.id === selected) ? selected : ""} onChange={(event) => select(Number(event.target.value))}>
            <option value="">Choose a medicine</option>
            {items.map((item) => <option key={item.id} value={item.id}>{item.name} · Stock {item.stock}</option>)}
          </select>
        </label> : <p role="status">No medicines in this facility.</p>}</Data>
      </section>
      {catalog.value?.filter((item) => item.id === selected).map((item) => <section className="panel" key={item.id}>
        <h2>{item.name}</h2>
        <h3>Receive stock</h3>
        <StockForm medicine={item} path={root + "medicines/" + item.id + "/movements/"} refresh={refresh} />
        <TrackedMovement path={root + `medicines/${item.id}/movements/`} label="Receive a batch" refresh={refresh}>
          <label>Batch or lot<input name="lot" required maxLength={80} /></label>
          <label>Expiry date<input name="expires_on" type="date" required /></label>
        </TrackedMovement>
        <h3>Dispense against a prescription</h3>
        <TrackedMovement path={root + `medicines/${item.id}/movements/`} label="Dispense from batch" refresh={refresh}>
          <label>Prescription<select name="prescription" required>
            <option value="">Choose prescription</option>
            {prescriptions.value?.filter((row) => row.medicine_id === item.id).map((row) => <option key={row.id} value={row.id}>
              {patientDisplayName(row.visit__patient__name)} · V-{row.visit_id} · {row.quantity} prescribed
            </option>)}
          </select></label>
          <label>Batch<select name="batch" required><option value="">Choose batch</option>
            {tracked.value?.batches.filter((batch) => batch.medicine_id === item.id).map((batch) =>
              <option key={batch.id} value={batch.id}>{batch.lot} · {batch.stock} units · {batch.expires_on}</option>)}
          </select></label>
        </TrackedMovement>
        <h3>Record a return</h3>
        <TrackedMovement path={root + `medicines/${item.id}/movements/`} label="Record return" refresh={refresh}>
          <label>Dispensing record<select name="returned_from" required><option value="">Choose dispensing record</option>
            {history.value?.filter((row) => row.medicine_id === item.id && row.visit && !row.returned_from).map((row) =>
              <option key={row.id} value={row.id}>V-{row.visit} · {patientDisplayName(row.patient ?? "—")} · {row.quantity} dispensed</option>)}
          </select></label>
          <label className="check-control"><input name="restock" type="checkbox" value="true" /> Return to available stock</label>
        </TrackedMovement>
        <h3>Dispense to a patient visit</h3>
        <Data state={visits}>{(rows) => <>
          {!rows.length && <p role="status">No signed visits are available.</p>}
          <StockForm medicine={item} visit={rows} visitId={visitId} path={root + "medicines/" + item.id + "/movements/"} refresh={refresh} />
        </>}</Data>
      </section>)}
    </div>
    <section className="panel queue">
      <h2>Recent stock movements</h2>
      <Data state={history}>{(rows) => rows.length ? <div className="clinic-table-wrap"><table>
        <thead><tr>{["Medicine", "Movement", "Visit", "Quantity", "Stock after"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{rows.map((row) => <tr key={row.id}>
          <td>{row.medicine}</td><td>{row.returned_from ? "Returned" : row.visit === null ? "Received" : "Dispensed"}</td>
          <td>{row.visit === null ? "—" : `V-${row.visit} · ${patientDisplayName(row.patient ?? "—")}`}</td><td>{row.quantity}</td><td>{row.remaining}</td>
        </tr>)}</tbody>
      </table></div> : <p role="status">No stock movements yet.</p>}</Data>
    </section>
  </>;
}
