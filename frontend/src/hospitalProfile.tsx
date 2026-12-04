import { post, useResource } from "./live";
import { Data, Form, type Props } from "./workflow";

type Profile = {
  name: string; tagline: string; description: string; specialties: string; address: string;
  reception_phone: string; emergency_phone: string; opd_hours: string;
  logo: string | null; cover_photo: string | null;
};

function asset(scope: string, path: string) {
  return "/api/v1/" + scope + path;
}

const fields = [
  ["name", "Hospital name", 150],
  ["tagline", "Tagline", 160],
  ["description", "About our hospital", 1200],
  ["specialties", "Key specialties (comma separated)", 400],
  ["address", "Address", 300],
  ["reception_phone", "Reception contact number", 40],
  ["emergency_phone", "Emergency contact number", 40],
  ["opd_hours", "OPD hours", 200],
] as const;

export function HospitalProfileEditor({ scope, revision, refresh }: Pick<Props, "scope" | "revision" | "refresh">) {
  const profile = useResource<Profile>(scope + "hospital-profile/", revision);
  return <section className="panel hospital-profile-editor">
    <h2>Hospital Profile</h2>
    <Data state={profile}>{(record) => <Form label="Save hospital profile" submit={async (data) => {
      for (const field of ["logo", "cover_photo"]) {
        const file = data.get(field);
        if (!(file instanceof File) || !file.size) data.delete(field);
      }
      const updated = await post<Profile>(scope + "hospital-profile/", data);
      refresh();
      return `${updated.name || "Hospital profile"} saved.`;
    }}>
      <div key={JSON.stringify(record)} className="hospital-profile-fields">
        {fields.map(([name, label, limit]) => <label key={name}>{label}
          {name === "description" || name === "address"
            ? <textarea name={name} maxLength={limit} defaultValue={record[name]} rows={3} />
            : <input name={name} maxLength={limit} defaultValue={record[name]} type={name.endsWith("_phone") ? "tel" : "text"} />}
        </label>)}
        {(["logo", "cover_photo"] as const).map((field) => <div className="branding-field" key={field}>
          <label>{field === "logo" ? "Hospital logo" : "Cover photo"}
            <input type="file" name={field} accept="image/png,image/jpeg" /></label>
          <small>PNG or JPEG, up to 4 MiB.</small>
          {record[field] && <>
            <img src={asset(scope, record[field])} alt={field === "logo" ? "Current logo" : "Current cover photo"} />
            <label className="branding-remove"><input type="checkbox" name={`remove_${field}`} value="true" />Remove current image</label>
          </>}
        </div>)}
      </div>
    </Form>}</Data>
  </section>;
}
