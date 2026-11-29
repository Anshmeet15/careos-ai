import { useRef, useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Medicine = { id: number; name: string; stock: number };
type Visit = { id: number; patient__name: string };
type Movement = { id: number; medicine: string; visit: number | null; patient: string | null; quantity: number; remaining: number; created_at: string };

function StockForm({ path, visit, medicine, refresh }: {
  path: string; visit?: Visit[]; medicine: Medicine; refresh: () => void;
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
    {dispensing && <label>Signed visit<select name="visit" required>
      <option value="">Choose a signed visit</option>
      {visit.map((row) => <option key={row.id} value={row.id}>V-{row.id} · {row.patient__name}</option>)}
    </select></label>}
    <label>Quantity<input name="quantity" type="number" min={1} max={1000000} step={1} required /></label>
    {dispensing && <p>Available stock: {medicine.stock}</p>}
  </Form>;
}

export function Pharmacy({ scope }: { scope: string }) {
  const root = scope + "pharmacy/";
  const [revision, update] = useState(0);
  const [selected, select] = useState(0);
  const catalog = useResource<Medicine[]>(root + "medicines/", revision);
  const visits = useResource<Visit[]>(root + "visits/", revision);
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
        <h3>Dispense to a patient visit</h3>
        <Data state={visits}>{(rows) => <>
          {!rows.length && <p role="status">No signed visits are available.</p>}
          <StockForm medicine={item} visit={rows} path={root + "medicines/" + item.id + "/movements/"} refresh={refresh} />
        </>}</Data>
      </section>)}
    </div>
    <section className="panel queue">
      <h2>Recent stock movements</h2>
      <Data state={history}>{(rows) => rows.length ? <div className="clinic-table-wrap"><table>
        <thead><tr>{["Medicine", "Movement", "Visit", "Quantity", "Stock after"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{rows.map((row) => <tr key={row.id}>
          <td>{row.medicine}</td><td>{row.visit === null ? "Received" : "Dispensed"}</td>
          <td>{row.visit === null ? "—" : `V-${row.visit} · ${row.patient}`}</td><td>{row.quantity}</td><td>{row.remaining}</td>
        </tr>)}</tbody>
      </table></div> : <p role="status">No stock movements yet.</p>}</Data>
    </section>
  </>;
}
