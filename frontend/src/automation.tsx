import { patientDisplayName } from "./displayNames";
import { post, useResource } from "./live";
import { Data, Form, type Props } from "./workflow";

type Rule = { trigger: string; label: string; enabled: boolean; offset_minutes: number };
type Task = { id: number; trigger: string; visit_id: number; patient: string; due_at: string; completed_at: string | null; outcome: string };

export function WorkflowSettings({ scope, revision, refresh }: Props) {
  const rules = useResource<Rule[]>(scope + "workflow-rules/", revision);
  return <section className="panel workflow-settings">
    <h2>Workflow automation</h2>
    <p className="muted">Rules queue internal reception tasks for new events. Message delivery is awaiting provider setup.</p>
    <Data state={rules}>{(items) => <div className="workflow-rule-grid">{items.map((rule) =>
      <Form key={rule.trigger} label={`Save ${rule.label.toLowerCase()}`} submit={async (data) => {
        await post(scope + "workflow-rules/", { ...Object.fromEntries(data), trigger: rule.trigger });
        refresh(); return "Rule saved.";
      }}>
        <label>{rule.label}<select name="enabled" defaultValue={String(rule.enabled)}>
          <option value="false">Disabled</option><option value="true">Enabled</option>
        </select></label>
        <label>{rule.trigger === "reminder" ? "Minutes before appointment" : "Minutes after event"}
          <input type="number" name="offset_minutes" min={0} max={10080} required defaultValue={rule.offset_minutes} />
        </label>
      </Form>)}</div>}</Data>
  </section>;
}

export function WorkflowTasks({ scope, revision, refresh }: Props) {
  const tasks = useResource<Task[]>(scope + "workflow-tasks/", revision);
  return <section className="panel workflow-settings">
    <h2>Scheduled workflow tasks</h2>
    <p className="muted">Record the result after completing a task.</p>
    <Data state={tasks}>{(rows) => rows.length ? <div className="workflow-rule-grid">{rows.map((row) =>
      <div key={row.id} className="panel">
        <h3>{row.trigger}</h3><p>{patientDisplayName(row.patient)} · V-{row.visit_id}</p>
        <p className="muted">Due {new Date(row.due_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })} IST</p>
        {row.completed_at ? <p>Completed · {row.outcome}</p> : <Form label="Complete task"
          disabled={new Date(row.due_at).getTime() > Date.now()} submit={async (data) => {
            await post(scope + `workflow-tasks/${row.id}/complete/`, Object.fromEntries(data));
            refresh(); return "Task completed.";
          }}><label>Outcome<input name="outcome" required maxLength={500} /></label></Form>}
      </div>)}</div> : <p className="empty-state">No workflow tasks queued.</p>}</Data>
  </section>;
}
