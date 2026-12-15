import { useEffect, useState, type FormEvent } from "react";
import { post, useResource } from "./live";
import { ambulanceMap, ambulanceStatuses, type AmbulanceState } from "./ambulanceRequest";

type QueueItem = AmbulanceState & {
  name: string; phone: string; alternate_phone: string; address: string; locality: string;
  latitude: string | null; longitude: string | null; emergency_type: string; notes: string;
  allowed_statuses: string[];
};

export function useAmbulancePoll() {
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setRevision((value) => value + 1), 5000);
    return () => clearInterval(timer);
  }, []);
  return [revision, () => setRevision((value) => value + 1)] as const;
}

function RequestCard({ row, path, refresh }: { row: QueueItem; path: string; refresh: () => void }) {
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function update(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    const data = Object.fromEntries(new FormData(event.currentTarget));
    try {
      await post(path + row.reference + "/", { ...data, status: target, expected: row.status });
      setTarget("");
      refresh();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not update request.");
    } finally { setBusy(false); }
  }
  const open = row.status !== "picked_up" && row.status !== "unavailable";
  const hasCoordinates = row.latitude !== null && row.longitude !== null;
  const pickup = hasCoordinates ? [row.latitude, row.longitude].join(",") : row.address + ", " + row.locality;
  return <article className="panel ambulance-queue-card">
    <h2>{row.name}</h2>
    <p><span className={open ? "ambulance-priority" : ""}>{open ? "Emergency request · " : ""}{row.emergency_type}</span> · <strong>{ambulanceStatuses[row.status]}</strong></p>
    <p className="ambulance-reference">EM-{row.reference}</p>
    <address>{row.address}<br />{row.locality}</address>
    <div className="row-actions">
      <a href={ambulanceMap(pickup)} target="_blank" rel="noopener noreferrer">
        {hasCoordinates ? "Open pickup point on Google Maps" : "Search pickup address on Google Maps"}
      </a>
      <a href={"tel:" + row.phone}>Call patient · {row.phone}</a>
      {row.alternate_phone && <a href={"tel:" + row.alternate_phone}>Alternate · {row.alternate_phone}</a>}
    </div>
    {row.notes && <p>{row.notes}</p>}
    {row.assignment && <p>Ambulance {row.assignment.vehicle} · {row.assignment.driver} · <a href={"tel:" + row.assignment.driver_phone}>{row.assignment.driver_phone}</a></p>}
    {row.allowed_statuses.length > 0 && <form className="clinic-form" onSubmit={update}>
      <label>Update status<select value={target} required onChange={(event) => setTarget(event.target.value)}>
        <option value="">Select action</option>
        {row.allowed_statuses.map((status) => <option key={status} value={status}>{ambulanceStatuses[status]}</option>)}
      </select></label>
      {target === "assigned" && <>
        <label>Available ambulance registration<input name="vehicle" maxLength={24} required /></label>
        <label>Driver name<input name="driver" maxLength={120} required /></label>
        <label>Driver phone<input name="driver_phone" type="tel" required /></label>
        <label><input type="checkbox" required /> I confirmed this ambulance and driver are available.</label>
      </>}
      <button type="submit" className="action primary" disabled={!target || busy}>{busy ? "Saving…" : "Confirm status"}</button>
      {error && <p role="alert" className="error">{error}</p>}
    </form>}
    <details><summary>Request history</summary>
      <ol>{row.history.map(({ status, at }, index) => <li key={index}>{ambulanceStatuses[status]} · <time dateTime={at}>{new Date(at).toLocaleString()}</time></li>)}</ol>
    </details>
  </article>;
}

export function AmbulanceDesk({ scope }: { scope: string }) {
  const [revision, refresh] = useAmbulancePoll();
  const path = scope + "ambulance/";
  const queue = useResource<{ requests: QueueItem[]; outstanding: number }>(path, revision);
  return <section aria-label="Ambulance dispatch queue">
    <p role="status">{queue.value ? queue.value.outstanding + " requests awaiting confirmation. Refreshes every 5 seconds." : queue.error ? "Emergency requests could not be loaded." : "Loading emergency requests…"}</p>
    {queue.error && <p className="error" role="alert">{queue.error}</p>}
    {queue.value?.requests.length === 0 && <p>No ambulance requests at this facility.</p>}
    {queue.value?.requests.map((row) => <RequestCard key={row.reference + row.status} row={row} path={path} refresh={refresh} />)}
  </section>;
}
