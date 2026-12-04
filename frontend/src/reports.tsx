import { useState } from "react";
import { useResource } from "./live";
import { Data } from "./workflow";

type Kpis = {
  no_shows: number; opd_wait_minutes: number | null; opd_wait_sample: number; net_collections: string;
  outstanding: string; invoices_issued: number; occupancy_percent: number | null; pending_claims: number;
  referrals: number; completed_referrals: number; referral_conversion: number | null; satisfaction: number | null;
  nps: number | null; survey_responses: number; campaigns_executed: number; simulated_deliveries: number;
  campaign_suppressed: number;
};
type Report = {
  kpis: Kpis;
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

const display = (value: number | null, suffix = "") => value === null ? "Unavailable" : `${value}${suffix}`;

export function DashboardKpis({ scope, revision }: { scope: string; revision: number }) {
  const today = istDate.format(new Date()).split("/").reverse().join("-");
  const report = useResource<Report>(scope + `reports/summary/?start=${today}&end=${today}`, revision);
  return <section className="workflow-settings" aria-label="Management metrics">
    <Data state={report}>{({ kpis }) => <div className="clinic-columns">
      <Card label="Today’s performance" values={[["Mean OPD wait", display(kpis.opd_wait_minutes, " min")], ["No-shows", kpis.no_shows],
        ["Net collections", kpis.net_collections]]} />
      <Card label="Facility snapshot" values={[["Outstanding invoices", kpis.outstanding], ["Bed occupancy", display(kpis.occupancy_percent, "%")],
        ["Pending claims", kpis.pending_claims]]} />
    </div>}</Data>
  </section>;
}

export function Reports({ scope, departments }: { scope: string; departments: { id: number; name: string }[] }) {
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
        if (fields.get("department")) query.set("department", String(fields.get("department")));
        setPeriod("?" + query.toString());
        refresh((value) => value + 1);
      }}>
        <div className="appointment-date-fields">
          <label>From (DD/MM/YYYY)<input name="start" required pattern="[0-9]{2}/[0-9]{2}/[0-9]{4}" maxLength={10}
            defaultValue={"01" + today.slice(2)} /></label>
          <label>To (DD/MM/YYYY)<input name="end" required pattern="[0-9]{2}/[0-9]{2}/[0-9]{4}" maxLength={10}
            defaultValue={today} /></label>
          <label>Department<select name="department"><option value="">All departments</option>
            {departments.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
          </select></label>
        </div>
        <button className="action primary">Apply dates</button>
      </form>
      <p>Activity uses IST. Beds, stock, outstanding dues and pending claims show the latest snapshot. Campaigns, bed and stock snapshots are facility-wide.</p>
      <a className="action" href={`/api/v1/${scope}reports/summary/${period ? period + "&" : "?"}export=csv`}>Export KPI CSV</a>
    </section>
    <Data state={report}>{(data) => <>
      <p className="report-period" role="status">Showing {readable(data.start)} to {readable(data.end)} (IST)</p>
      <div className="clinic-columns">
        <Card label="OPD performance" values={[["Mean check-in to encounter start", display(data.kpis.opd_wait_minutes, " min")],
          ["Visits with both timestamps", data.kpis.opd_wait_sample], ["No-shows in range", data.kpis.no_shows]]} />
        <Card label="Collections and occupancy" values={[["Net collections in range", data.kpis.net_collections],
          ["Open invoice balance", data.kpis.outstanding], ["Invoices issued", data.kpis.invoices_issued],
          ["Bed occupancy now", display(data.kpis.occupancy_percent, "%")], ["Pending claims", data.kpis.pending_claims]]} />
        <Card label="Referrals and feedback" values={[["Referrals received or made", data.kpis.referrals],
          ["Linked visits completed", data.kpis.completed_referrals], ["Referral conversion", display(data.kpis.referral_conversion, "%")],
          ["Survey responses", data.kpis.survey_responses], ["Average satisfaction", display(data.kpis.satisfaction, "/5")],
          ["Net Promoter Score", display(data.kpis.nps)]]} />
        <Card label="Campaigns and care metrics" values={[["Campaigns run (simulated)", data.kpis.campaigns_executed],
          ["Simulated deliveries", data.kpis.simulated_deliveries], ["Suppressed recipients", data.kpis.campaign_suppressed],
          ["Patient lifetime value", "Unavailable"], ["Care plan adherence", "Unavailable"]]} />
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
