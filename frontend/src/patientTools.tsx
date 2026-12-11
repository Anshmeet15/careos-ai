import { useState } from "react";
import { status } from "./workflow";

export type ToolsData = {
  queue: { id: number; department: string; status: string; ahead: number }[];
  medicines: { id: number; name: string; quantity: number; instructions: string; visit_at: string; visit_id: number }[];
  contacts: { emergency_phone: string; reception_phone: string; opd_hours: string; address: string };
};

// BMI is calculated in the browser; height and weight are not sent or saved.
export function Bmi() {
  const [height, setHeight] = useState("");
  const [weight, setWeight] = useState("");
  const cm = Number(height), kg = Number(weight);
  const bmi = cm >= 100 && cm <= 250 && kg >= 20 && kg <= 300 ? kg / (cm / 100) ** 2 : null;
  return <section className="panel clinic-form" id="bmi"><h2>BMI calculator</h2>
    <label>Height (cm)<input type="number" min="100" max="250" value={height} onChange={(e) => setHeight(e.target.value)} /></label>
    <label>Weight (kg)<input type="number" min="20" max="300" value={weight} onChange={(e) => setWeight(e.target.value)} /></label>
    <p role="status">{bmi ? `Your BMI is ${bmi.toFixed(1)}.` : "Enter height and weight."}</p>
    <p>For adults only. This is not a diagnosis; ask your doctor what the number means for you.</p>
  </section>;
}

export function QueueStatus({ queue, refresh }: Pick<ToolsData, "queue"> & { refresh: () => void }) {
  return <section className="panel" id="my-queue"><h2>Queue status</h2>
    {queue.length ? <ul className="portal-record-list">{queue.map((row) => <li key={row.id}>
      <strong>{row.department}</strong> · {status[row.status]}
      {row.status === "waiting" && ` · ${row.ahead} ahead of you`}
    </li>)}</ul> : <p>You are not checked in to a queue today.</p>}
    <button type="button" className="action" onClick={refresh}>Refresh queue</button>
  </section>;
}

export function Medicines({ medicines }: Pick<ToolsData, "medicines">) {
  return <section className="panel" id="my-medicines"><h2>My medicines</h2>
    {medicines.length ? <ul className="portal-record-list">{medicines.map((row) => <li key={row.id}>
      <strong>{row.name}</strong> · Quantity {row.quantity} · {row.instructions}
      {" "}(visit {new Date(row.visit_at).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata" })})
    </li>)}</ul> : <p>No prescriptions from signed visits yet.</p>}
  </section>;
}

export function HospitalContacts({ contacts }: Pick<ToolsData, "contacts">) {
  const phones = [["Emergency", contacts.emergency_phone], ["Reception", contacts.reception_phone]];
  return <section className="panel" id="contacts"><h2>Hospital contacts</h2>
    {Object.values(contacts).some(Boolean) ? <dl className="portal-contacts">
      {phones.filter(([, phone]) => phone).map(([label, phone]) => <div key={label}>
        <dt>{label}</dt><dd><a href={`tel:${phone.replace(/[^\d+]/g, "")}`}>{phone}</a></dd>
      </div>)}
      {contacts.opd_hours && <div><dt>OPD hours</dt><dd>{contacts.opd_hours}</dd></div>}
      {contacts.address && <div><dt>Address</dt><dd>{contacts.address}</dd></div>}
    </dl> : <p>Contact details have not been configured for this facility.</p>}
  </section>;
}
