import { patientDisplayName } from "./displayNames";
import { CareOSLogo } from "./branding";
import { useState } from "react";
import { post, useResource } from "./live";
import { Data, Form, type Props } from "./workflow";

type Encounter = { id: number; patient__name: string; admission__id: number | null };
type Transaction = { id: number; kind: string; amount: string; receipt: string; reference: string; created_at: string };
type Invoice = {
  id: number; number: string; patient: string; visit: number; admission: number | null; issued_at: string | null;
  total: string; received: string; balance: string; credit: string;
  items: { description: string; amount: string }[]; transactions: Transaction[];
};

function ChargeForm({ path, update }: { path: string; update: (invoice: Invoice) => void }) {
  const [lines, setLines] = useState(1);
  return <Form label="Issue invoice" submit={async (data) => {
    const items = Array.from({ length: lines }, (_, index) => ({
      description: data.get(`item-${index}`), amount: data.get(`amount-${index}`),
    }));
    update(await post<Invoice>(path, { items }));
    return "Invoice issued.";
  }}>
    {Array.from({ length: lines }, (_, index) => <div className="bill-line" key={index}>
      <label>Charge {index + 1}<input name={`item-${index}`} maxLength={150} required /></label>
      <label>Amount<input name={`amount-${index}`} type="number" min=".01" max="9999999.99" step=".01" required /></label>
    </div>)}
    {lines < 20 && <button className="action" type="button" onClick={() => setLines(lines + 1)}>Add charge</button>}
  </Form>;
}

function Account({ invoice, path, mayRefund, update }: {
  invoice: Invoice; path: string; mayRefund: boolean; update: (invoice: Invoice) => void;
}) {
  const [requestId, setRequestId] = useState(() => Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join(""));
  const [receipt, setReceipt] = useState<Transaction>();
  return <>
    <div className="section-header"><h2>{invoice.number} · {patientDisplayName(invoice.patient)}</h2>
      <p>{invoice.admission ? `IPD · Admission ${invoice.admission}` : `OPD · V-${invoice.visit}`}</p></div>
    <dl className="report-values">
      {Object.entries({ "Total charges": invoice.total, "Net receipts": invoice.received,
        "Outstanding balance": invoice.balance, "Available credit": invoice.credit }).map(([label, value]) =>
        <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
    {invoice.issued_at ? <article className={receipt ? undefined : "receipt"}>
      <CareOSLogo />
      <h3>Invoice {invoice.number}</h3><p>{patientDisplayName(invoice.patient)} · {new Date(invoice.issued_at).toLocaleString()}</p>
      <ul>{invoice.items.map(({ description, amount }, index) => <li key={index}>{description} · {amount}</li>)}</ul>
      <p>Total {invoice.total} · Outstanding {invoice.balance}</p>
    </article> : <ChargeForm path={path} update={update} />}
    {receipt && <article className="receipt">
      <CareOSLogo />
      <h3>{receipt.kind === "refund" ? "Refund record" : "Payment receipt"} {receipt.receipt}</h3>
      <p>{patientDisplayName(invoice.patient)} · {invoice.number}</p><p>{receipt.amount} · {new Date(receipt.created_at).toLocaleString()}</p>
    </article>}
    {(invoice.issued_at || receipt) && <div className="row-actions">
      <button className="action" onClick={() => window.print()}>Print {receipt ? "receipt" : "invoice"}</button>
      {receipt && <button className="action" onClick={() => setReceipt(undefined)}>Show invoice</button>}
    </div>}
    <Form label="Record transaction" reset submit={async (data) => {
      update(await post<Invoice>(path + "transactions/", { ...Object.fromEntries(data), request_id: requestId }));
      setRequestId(Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join(""));
      return "Transaction recorded.";
    }}>
      <label>Transaction type<select name="kind">
        <option value="deposit">Deposit</option>{invoice.issued_at && <option value="payment">Payment</option>}
        {mayRefund && <option value="refund">Refund</option>}
      </select></label>
      <label>Amount<input name="amount" type="number" min=".01" step=".01" required /></label>
      <label>Reference or refund reason<input name="reference" maxLength={100} /></label>
    </Form>
    <h3>Transaction history</h3>
    {invoice.transactions.length ? <div className="clinic-table-wrap"><table className="desk-table">
      <thead><tr>{["Receipt", "Type", "Amount", "Reference", "Actions"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
      <tbody>{invoice.transactions.map((entry) => <tr key={entry.id}>
        <td>{entry.receipt}</td><td>{entry.kind}</td><td>{entry.amount}</td><td>{entry.reference || "—"}</td>
        <td><button className="action" onClick={() => setReceipt(entry)}>View record</button></td></tr>)}</tbody>
    </table></div> : <p>No transactions recorded.</p>}
  </>;
}

export function EncounterBilling({ scope, roles, revision }: Props) {
  const root = scope + "finance/";
  const encounters = useResource<Encounter[]>(root + "encounters/", revision);
  const [invoice, update] = useState<Invoice>();
  const [choice, select] = useState("");
  return <section className="panel workflow-settings">
    <h2>Invoices and payments</h2>
    <Data state={encounters}>{(visits) => <Form label="Open account" disabled={!choice} submit={async () => {
      const [visit, admission] = choice.split(":");
      update(await post<Invoice>(root + "invoices/", { visit, ...(admission ? { admission } : {}) }));
      return "";
    }}>
      <label>Visit or admission<select value={choice} onChange={(event) => select(event.target.value)}>
        <option value="">Select visit or admission</option>
        {visits.map((visit) => <optgroup key={visit.id} label={patientDisplayName(visit.patient__name)}>
          <option value={String(visit.id)}>OPD · V-{visit.id}</option>
          {visit.admission__id && <option value={`${visit.id}:${visit.admission__id}`}>IPD · Admission {visit.admission__id}</option>}
        </optgroup>)}
      </select></label>
    </Form>}</Data>
    {invoice && <Account key={invoice.id} invoice={invoice} path={root + `invoices/${invoice.id}/`} update={update}
      mayRefund={roles.includes("admin")} />}
  </section>;
}
