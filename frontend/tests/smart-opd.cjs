// Run only against the local synthetic CareOS environment.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.CAREOS_PLAYWRIGHT_MODULE || "playwright-core");

const root = new URL(process.env.CAREOS_TEST_URL || "http://127.0.0.1:15175/");
assert(["localhost", "127.0.0.1"].includes(root.hostname), "Use a loopback demo server.");
const route = (path) => new URL(path, root).href;

async function login(page, path) {
  await page.goto(route(path));
  await page.getByRole("button", { name: "Autofill demo login" }).click();
  await page.locator("dialog .entry-submit").click();
}

async function patientPage(page, name) {
  const menu = page.locator(".pc header .menu-toggle");
  if (await menu.isVisible() && await menu.getAttribute("aria-expanded") === "false") await menu.click();
  await page.locator(".pc nav").getByRole("button", { name, exact: true }).click();
}

async function staffPage(page, name) {
  const menu = page.getByRole("button", { name: "Expand hospital modules" });
  if (await menu.isVisible()) await menu.click();
  await page.locator("#module-navigation").getByRole("button", { name, exact: true }).click();
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [320, 1440]) {
      const options = { viewport: { width, height: 900 }, reducedMotion: "reduce" };
      const patient = await browser.newPage(options);
      const staff = await browser.newPage(options);
      for (const page of [patient, staff]) page.setDefaultTimeout(12000);
      await login(patient, "?patient=1&access=existing");
      await patient.locator(".pc-layout").waitFor();
      await patientPage(patient, "Book Appointment");
      await patient.getByRole("button", { name: "Choose time", exact: true }).first().click();
      const date = patient.getByRole("combobox", { name: "Available dates" });
      await date.selectOption({ index: 1 });
      const timeButton = patient.locator("main button[aria-pressed=false]").first();
      await timeButton.click();
      const sent = patient.waitForResponse(response => response.url().endsWith("/chart/appointment-requests/"));
      await patient.getByRole("button", { name: "Send appointment request" }).click();
      const request = await sent;
      assert([200, 201].includes(request.status()));
      const requestId = (await request.json()).id;
      const requested = patient.locator("main section").filter({ hasText: "Requested · awaiting confirmation" })
        .filter({ hasText: "Requested time" }).last();
      await requested.getByText(/^Requested time/).waitFor();

      await login(staff, "?crm=1&launch=1");
      await staff.locator(".live-shell").waitFor();
      await staffPage(staff, "Enquiries");
      const row = staff.locator(`tr[data-enquiry-id="${requestId}"]`);
      await row.getByRole("button", { name: "Confirm requested appointment" }).waitFor();
      const confirmed = staff.waitForResponse(response =>
        response.request().method() === "POST" && response.url().endsWith("/appointments/"));
      await row.getByRole("button", { name: "Confirm requested appointment" }).click();
      const response = await confirmed;
      assert.equal(response.status(), 201);
      assert.equal(response.request().postDataJSON().enquiry, requestId);
      const appointment = await response.json();
      assert(appointment.token);
      await staffPage(staff, "OPD Automation");
      await staff.getByRole("region", { name: "OPD automation" }).waitFor();
      const day = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata" }).format(new Date(appointment.scheduled_at));
      await staff.getByLabel("Date (IST)", { exact: true }).fill(day);
      await staff.getByRole("cell", { name: appointment.token, exact: true }).first().waitFor();

      await patientPage(patient, "Live Queue Status");
      await patient.getByRole("heading", { name: `Token ${appointment.token} Confirmed`, exact: true }).first().waitFor();
      assert(await patient.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      assert(await staff.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      console.log(`${width}px: request, reception confirmation, OPD dashboard and patient token passed`);
      await patient.close();
      await staff.close();
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
