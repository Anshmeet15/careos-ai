import { useState } from "react";
import { useResource } from "./live";
import { Data } from "./workflow";

type Report = {
  start: string; end: string;
  appointments: { total: number; completed: number; cancelled: number };
  billing: { issued: number; total: string };
  laboratory: { ordered: number; reviewed: number };
  pharmacy: { items: number; out_of_stock: number; dispenses: number };
  inventory: { items: number; out_of_stock: number; issues: number };
  beds: { total: number; occupied: number; available: number; admitted: number; discharged: number };
  insurance: { total: number; approved: number; denied: number };
};

function Card({ label, values }: { label: string; values: [string, number | string][] }) {
  return <section className="panel"><h2>{label}</h2><dl className="report-values">
    {values.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
  </dl></section>;
}

const istDate = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric" });

export function Reports({ scope }: { scope: string }) {
  const today = istDate.format(new Date());
  const [period, setPeriod] = useState("");
  const [revision, refresh] = useState(0);
  const report = useResource<Report>(scope + "reports/summary/" + period, revision);
  const readable = (date: string) => date.split("-").reverse().join("/");
  return <>
    <section className="panel" aria-label="Report dates">
      <form className="clinic-form" onSubmit={(event) => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        const iso = (name: string) => String(fields.get(name)).split("/").reverse().join("-");
        const query = new URLSearchParams({ start: iso("start"), end: iso("end") });
        setPeriod("?" + query.toString());
        refresh((value) => value + 1);
      }}>
        <div className="appointment-date-fields">
          <label>From (DD/MM/YYYY)<input name="start" required pattern="[0-9]{2}/[0-9]{2}/[0-9]{4}" maxLength={10}
            defaultValue={"01" + today.slice(2)} /></label>
          <label>To (DD/MM/YYYY)<input name="end" required pattern="[0-9]{2}/[0-9]{2}/[0-9]{4}" maxLength={10}
            defaultValue={today} /></label>
        </div>
        <button className="action primary">Apply dates</button>
      </form>
      <p>Activity uses the selected dates in IST. Bed occupancy and stock availability reflect the latest snapshot.</p>
    </section>
    <Data state={report}>{(data) => <>
      <p className="report-period" role="status">Showing {readable(data.start)} to {readable(data.end)} (IST)</p>
      <div className="clinic-columns">
        <Card label="Appointments" values={[["Scheduled in range", data.appointments.total], ["Completed", data.appointments.completed], ["Cancelled", data.appointments.cancelled]]} />
        <Card label="Billing" values={[["Bills issued", data.billing.issued], ["Total billed", data.billing.total]]} />
        <Card label="Laboratory" values={[["Tests ordered", data.laboratory.ordered], ["Reviewed among these", data.laboratory.reviewed]]} />
        <Card label="Beds & IPD" values={[["Beds now", data.beds.total], ["Occupied now", data.beds.occupied], ["Available now", data.beds.available],
          ["Admissions in range", data.beds.admitted], ["Discharges in range", data.beds.discharged]]} />
        <Card label="Pharmacy" values={[["Medicines now", data.pharmacy.items], ["Out of stock now", data.pharmacy.out_of_stock], ["Dispensing records", data.pharmacy.dispenses]]} />
        <Card label="Inventory" values={[["Supply items now", data.inventory.items], ["Out of stock now", data.inventory.out_of_stock], ["Department issues", data.inventory.issues]]} />
        <Card label="Insurance" values={[["Claims created", data.insurance.total], ["Approved among these", data.insurance.approved], ["Denied among these", data.insurance.denied]]} />
      </div>
    </>}</Data>
  </>;
}
