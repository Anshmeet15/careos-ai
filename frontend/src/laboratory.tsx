import { patientDisplayName } from "./displayNames";
import { useRef, useState } from "react";
import { post, useResource } from "./live";
import { Data, Form } from "./workflow";

type Order = {
  id: number; visit_id: number; patient: string; name: string; status: keyof typeof labels; modality: "lab" | "radiology";
  result: string; version: number; can_result: boolean; can_review: boolean; can_collect: boolean; can_release: boolean; has_report: boolean;
};
type Orders = { orders: Order[]; next_before: number | null };
type Visit = { id: number; patient: string; doctor_username: string; status: string };

const labels = { ordered: "Ordered", collected: "Sample or scan complete", released: "Released", resulted: "Awaiting review", reviewed: "Reviewed" };

function OrderForm({ scope, username, update }: { scope: string; username: string; update: () => void }) {
  const visits = useResource<Visit[]>(scope + "appointments/");
  const request = useRef<{ key: string; visit: string; name: string; modality: string } | undefined>(undefined);
  return <section className="panel">
    <h2>Order a test or scan</h2>
    <Data state={visits}>{(rows) => {
      const eligible = rows.filter((visit) => visit.doctor_username === username && ["consultation", "complete"].includes(visit.status));
      if (!eligible.length) return <p role="status">Start an assigned encounter to order a test.</p>;
      return <Form label="Place order" reset submit={async (data) => {
        const visit = String(data.get("visit")), name = String(data.get("name")).trim(), modality = String(data.get("modality"));
        if (!name) throw new Error("Enter a test name.");
        if (request.current?.visit !== visit || request.current.name !== name || request.current.modality !== modality) {
          const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
          request.current = { key, visit, name, modality };
        }
        await post(scope + "laboratory/orders/", { visit, name, modality, request_id: request.current.key });
        request.current = undefined;
        update();
        return "Lab order placed.";
      }}>
        <label>Visit<select name="visit" required>
          <option value="">Choose your encounter</option>
          {eligible.map((visit) => <option key={visit.id} value={visit.id}>V-{visit.id} · {patientDisplayName(visit.patient)}</option>)}
        </select></label>
        <label>Modality<select name="modality"><option value="lab">Laboratory</option><option value="radiology">Radiology</option></select></label>
        <label>Test or scan name<input name="name" maxLength={120} required /></label>
      </Form>;
    }}</Data>
  </section>;
}

function OrderDetail({ order, path, update }: { order: Order; path: string; update: () => void }) {
  return <section className="panel">
    <h2>{order.name}</h2>
    <p>{patientDisplayName(order.patient)} · V-{order.visit_id}</p>
    <p role="status">{labels[order.status]}</p>
    {order.status === "released" && <p>The patient can view this report in Medical Reports after signing in.</p>}
    {order.can_collect && <Form label={order.modality === "radiology" ? "Mark scan complete" : "Mark sample collected"} submit={async () => {
      await post(path + "collect/", {}); update(); return "Collection or scan recorded.";
    }} />}
    {order.has_report && <a className="action" href={`/api/v1/${path}report/`}>Download report</a>}
    {!order.has_report && order.can_result && <Form label="Upload report" submit={async (data) => {
      await post(path + "report/", data); update(); return "Report uploaded.";
    }}><label>Report image<input name="file" type="file" accept="image/png,image/jpeg" required /></label></Form>}
    {order.can_release && <Form label="Release report" submit={async () => {
      await post(path + "release/", {}); update(); return "Released to the patient portal.";
    }} />}
    {order.can_result ? <Form label="Save lab result" submit={async (data) => {
      await post(path + "result/", { version: order.version, result: data.get("result") });
      update();
      return "Result saved.";
    }}>
      <label>Result<textarea key={order.version} name="result" required defaultValue={order.result} maxLength={10000} /></label>
    </Form> : order.result && <pre className="clinical-note">{order.result}</pre>}
    {order.can_review && <Form label="Mark reviewed" submit={async () => {
      await post(path + "review/", { version: order.version }); update(); return "Result reviewed.";
    }} />}
  </section>;
}

export function Laboratory({ scope, username, roles }: { scope: string; username: string; roles: string[] }) {
  const [revision, refresh] = useState(0);
  const [before, page] = useState<number | null>(null);
  const [selected, choose] = useState(0);
  const path = scope + "laboratory/orders/";
  const data = useResource<Orders>(before ? path + "?before=" + before : path, revision);
  const update = () => refresh((value) => value + 1);
  const updateFirst = () => { page(null); choose(0); update(); };
  return <>
    {roles.includes("doctor") && <OrderForm scope={scope} username={username} update={updateFirst} />}
    <div className="clinic-columns lab-orders">
      <section className="panel">
        <h2>Lab and radiology orders</h2>
        <button type="button" className="action" onClick={update}>Refresh orders</button>
        <Data state={data}>{(result) => <>
          {result.orders.length ? <label>Order<select name="lab-order" value={selected || ""} onChange={(event) => choose(Number(event.target.value))}>
            <option value="">Choose an order</option>
            {result.orders.map((order) => <option key={order.id} value={order.id}>
              {order.name} · V-{order.visit_id} · {labels[order.status]}
            </option>)}
          </select></label> : <p role="status">No lab orders available.</p>}
          {before && <button className="action" type="button" onClick={() => { page(null); choose(0); }}>Newest orders</button>}
          {result.next_before && <button className="action" type="button" onClick={() => { page(result.next_before); choose(0); }}>Older orders</button>}
        </>}</Data>
      </section>
      {data.value?.orders.filter((order) => order.id === selected).map((order) =>
        <OrderDetail key={order.id} order={order} path={path + order.id + "/"} update={update} />)}
    </div>
  </>;
}
