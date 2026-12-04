# CareOS synthetic workspace

The bundled CSV contains 30 simulated profiles from the [Synthea SyntheticMass sample download](https://synthetichealth.github.io/downloads.html). The source archive has SHA-256 `2d96d9ea4dc099f433e648d6403a8651b5c5362c8d706ac8aeffb98ed33b5426`. The sample was drawn from living synthetic adults born in 1930–2005, sorted by source ID and sampled with Python seed 4926. Only source ID, name, and date of birth were retained. Numeric name suffixes were removed. The seed command creates its own placeholder phone numbers and simulated workflows. It does not import Synthea clinical findings or send messages.

On a local database with migrations applied, run the existing `seed_demo` command if the demo facility and staff account are needed. Then run:

```sh
python manage.py seed_demo_workspace --grant-demo-roles
```

Use `--staff USERNAME` to select an existing dedicated synthetic administrator. The role flag grants module roles only at Demo Main Facility. The command commits all records together and uses an audit marker to avoid creating duplicates on reruns. Today's records are dated when the command first runs in India Standard Time, and older demo activity is preserved on reruns.

Start at the public hospital portal, launch the CRM, and sign in with the synthetic staff account. Check Dashboard for the seeded appointments and OPD activity, Patients for the directory, Billing for balances, and the operations modules for assigned work. Consent starts as an unapproved training draft. The seed does not configure external providers.

Run `python manage.py seed_demo_portal_examples` after the workspace seed to add released training reports and clearly labeled prescription placeholders to completed visits for three imported demo patients. Portal accounts still need to be provisioned through the staff Patient Portal tool. Each account can see only the records for its linked patient.
