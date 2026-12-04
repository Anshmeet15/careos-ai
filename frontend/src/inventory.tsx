import { MedicineInventory } from "./pharmacy";
﻿import { useRef, useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Supply = { id: number; name: string; unit: string; stock: number };
type Department = { id: number; name: string };
type Movement = { id: number; name: string; unit: string; quantity: number; department: string | null; remaining: number; created_at: string };

function MovementForm({ path, departments, refresh }: { path: string; departments?: Department[]; refresh: () => void }) {
  const request = useRef<{ key: string; signature: string } | null>(null);
  const issuing = departments !== undefined;
  return <Form label={issuing ? "Issue supplies" : "Receive supplies"} reset disabled={issuing && !departments.length}
    submit={async (data) => {
      const quantity = Number(data.get("quantity"));
      const destination = issuing ? { department: Number(data.get("department")) } : {};
      const signature = JSON.stringify([quantity, destination]);
      if (request.current?.signature !== signature) {
        const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
        request.current = { key, signature };
      }
      await post(path, { quantity, ...destination, request_id: request.current.key });
      request.current = null;
      refresh();
      return issuing ? "Supplies issued." : "Supplies received.";
    }}>
    {issuing && <label>Destination department<select name="department" required>
      <option value="">Choose a department</option>
      {departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}
    </select></label>}
    <label>Quantity<input name="quantity" type="number" required min={1} max={1000000} step={1} /></label>
  </Form>;
}

export function Inventory({ scope, departments, openPurchasing }: { scope: string; departments: Department[]; openPurchasing?: () => void }) {
  const root = scope + "inventory/";
  const [revision, update] = useState(0);
  const [selected, select] = useState(0);
  const supplies = useResource<Supply[]>(root + "supplies/", revision);
  const history = useResource<Movement[]>(root + "history/", revision);
  const refresh = () => update((value) => value + 1);
  const item = supplies.value?.find((row) => row.id === selected);
  return <>
    {openPurchasing && <button className="action" onClick={openPurchasing}>Vendors and purchasing</button>}
    <div className="clinic-columns">
      <section className="panel">
        <h2>Supplies catalog</h2>
        <Form label="Add supply" reset submit={async (data) => {
          const item = await post<Supply>(root + "supplies/", { name: data.get("supply_name"), unit: data.get("unit") });
          select(item.id); refresh(); return "Supply saved.";
        }}>
          <label>Supply name<input name="supply_name" maxLength={120} required /></label>
          <label>Unit<input name="unit" maxLength={40} placeholder="e.g., box" required /></label>
        </Form>
        <button type="button" className="action" onClick={refresh}>Refresh inventory</button>
        <Data state={supplies}>{(rows) => rows.length ? <label>Supply
          <select name="supply" value={item ? selected : ""} onChange={(event) => select(Number(event.target.value))}>
            <option value="">Choose a supply</option>
            {rows.map((row) => <option key={row.id} value={row.id}>{row.name} · {row.stock} {row.unit}</option>)}
          </select></label> : <p role="status">No supplies added at this facility.</p>}</Data>
      </section>
      {item && <section className="panel" key={item.id}>
        <h2>{item.name}</h2>
        <p>Available stock: {item.stock} {item.unit}</p>
        <h3>Receive stock</h3>
        <MovementForm path={root + "supplies/" + item.id + "/movements/"} refresh={refresh} />
        <h3>Issue to department</h3>
        {!departments.length && <p role="status">Create a department before issuing supplies.</p>}
        <MovementForm path={root + "supplies/" + item.id + "/movements/"} departments={departments} refresh={refresh} />
      </section>}
    </div>
    <section className="panel queue">
      <h2>Recent supply movements</h2>
      <Data state={history}>{(rows) => rows.length ? <div className="clinic-table-wrap"><table>
        <thead><tr>{["Supply", "Movement", "Department", "Quantity", "Stock after", "Date"].map((label) => <th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{rows.map((row) => <tr key={row.id}>
          <td>{row.name}</td><td>{row.department ? "Issued" : "Received"}</td><td>{row.department ?? "—"}</td>
          <td>{row.quantity} {row.unit}</td><td>{row.remaining}</td><td>{new Date(row.created_at).toLocaleString()}</td>
        </tr>)}</tbody>
      </table></div> : <p role="status">No supply movements yet.</p>}</Data>
    </section>
    <MedicineInventory scope={scope} revision={revision} />
  </>;
}
