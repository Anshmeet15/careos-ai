import { Icon } from "./icons";

export function isPortalSection(hash: string) {
  return hash.startsWith("#portal-");
}

const staffLaunch = "?crm=1&launch=1";

export function HospitalLanding() {
  const hash = window.location.hash;
  const launchUrl = staffLaunch + (isPortalSection(hash) ? "" : hash);

  return <div className="hospital-landing">
    <header className="landing-header" id="portal-top">
      <a href="./" className="landing-brand" aria-label="CareOS"><span aria-hidden="true">+</span> CareOS</a>
      <div className="row-actions landing-access"><a className="landing-staff-link" href="?patient=1">Patient portal</a>
        <a className="landing-staff-link" href={launchUrl}>Staff access <span aria-hidden="true">↗</span></a></div>
    </header>
    <main className="landing-main">
      <section className="landing-hero" aria-labelledby="landing-title">
        <div className="landing-copy">
          <h1 id="landing-title">Welcome to the hospital portal.</h1>
          <p>Staff can launch CareOS to manage appointments, coordinate care, and run hospital operations.</p>
          <a className="action primary landing-launch" href={launchUrl}>Launch CareOS CRM <span aria-hidden="true">↗</span></a>
        </div>
        <figure className="landing-visual">
          <div className="landing-hospital-image" role="img" aria-label="Illustration of a modern hospital entrance" />
          <figcaption>Illustrative hospital image</figcaption>
        </figure>
      </section>
      <section className="landing-services" id="portal-workflows" aria-label="Staff workflows">
        <div id="portal-outpatient"><Icon name="calendar" /><span><strong>Outpatient care</strong><span>Appointments, registration, and OPD queues</span></span></div>
        <div id="portal-inpatient"><Icon name="bed" /><span><strong>Inpatient care</strong><span>Admissions, bed availability, and discharges</span></span></div>
        <div id="portal-operations"><Icon name="bars" /><span><strong>Hospital operations</strong><span>Inventory, insurance, and reporting</span></span></div>
      </section>
    </main>
    <footer className="landing-footer">
      <div className="landing-footer-inner">
        <div className="landing-footer-grid">
          <section className="landing-footer-about" id="portal-about" aria-labelledby="portal-about-title">
            <h2 className="landing-brand" id="portal-about-title"><span aria-hidden="true">+</span> About CareOS</h2>
            <p>CareOS is the hospital’s staff workspace for patient registration, appointments, care coordination, and daily operations.</p>
          </section>
          <nav aria-labelledby="portal-workflow-links">
            <h2 id="portal-workflow-links">Explore CareOS</h2>
            <ul>
              <li><a href="#portal-outpatient">Outpatient care</a></li>
              <li><a href="#portal-inpatient">Inpatient care</a></li>
              <li><a href="#portal-operations">Hospital operations</a></li>
            </ul>
          </nav>
          <nav aria-labelledby="portal-staff-links">
            <h2 id="portal-staff-links">Staff shortcuts</h2>
            <ul>
              <li><a href={launchUrl}>Staff sign-in</a></li>
            </ul>
          </nav>
          <section aria-labelledby="portal-access-title">
            <h2 id="portal-access-title">Need access?</h2>
            <p>Ask your facility administrator for a staff account or help with your sign-in.</p>
          </section>
        </div>
        <div className="landing-footer-bottom">
          <span>CareOS</span>
          <a href="#portal-top">Back to top <span aria-hidden="true">↑</span></a>
        </div>
      </div>
    </footer>
  </div>;
}
