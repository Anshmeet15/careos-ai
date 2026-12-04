import { post, useResource } from "./live";
import { Data, Form, type Props } from "./workflow";

type Attempt = {
  id: number; adapter: string; succeeded: boolean; detail: string; at: string; actor: string;
  retry_of: number | null; retry_available: boolean;
};
type IntegrationState = {
  adapters: { id: string; name: string; ownership: string; status: string; latest: Attempt | null }[];
  history: Attempt[];
};

export function Integrations({ scope, revision, refresh }: Props) {
  const path = scope + "integrations/";
  const state = useResource<IntegrationState>(path, revision);
  return <Data state={state}>{({ adapters, history }) => <>
    <section className="panel">
      <h2>System connections</h2>
      <p>Mock checks exercise the local adapter only. Live sync requires vendor credentials and a facility-approved data mapping.</p>
      <div className="workflow-rule-grid">
        {adapters.map((adapter) => <article className="panel" key={adapter.id}>
          <h3>{adapter.name}</h3><p className="status waiting">{adapter.status}</p>
          <p>{adapter.ownership}</p>
          {adapter.latest && <p className="muted">Latest check: {adapter.latest.detail}</p>}
          <Form label="Run mock check" submit={async (data) => {
            const result = await post<Attempt>(path, { adapter: adapter.id, simulate_failure: data.has("simulate_failure") });
            refresh(); return result.detail;
          }}>
            <label className="check-control"><input name="simulate_failure" type="checkbox" /> Simulate failure</label>
          </Form>
        </article>)}
      </div>
    </section>
    <section className="panel workflow-settings">
      <h2>Sync check and retry history</h2>
      {history.length ? <ol className="timeline">{history.map((row) => <li key={row.id}>
        <strong>{adapters.find(({ id }) => id === row.adapter)?.name} · {row.succeeded ? "Passed" : "Failed"}</strong>
        <span>{new Date(row.at).toLocaleString()} · {row.actor}{row.retry_of ? ` · Retry of check ${row.retry_of}` : ""}</span>
        <p>{row.detail}</p>
        {row.retry_available && <Form label="Retry mock check" submit={async () => {
          await post(path, { adapter: row.adapter, retry_of: row.id }); refresh(); return "Retry recorded.";
        }} />}
      </li>)}</ol> : <p>No adapter checks recorded.</p>}
    </section>
  </>}</Data>;
}
