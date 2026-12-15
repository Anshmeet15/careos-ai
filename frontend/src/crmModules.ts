import type { IconName } from "./icons";
import type { ClinicPage } from "./workflow";
import dashboard from "./module-icons/dashboard.png";
import patients from "./module-icons/patients.png";
import appointments from "./module-icons/appointments.png";
import queue from "./module-icons/queue.png";
import enquiries from "./module-icons/enquiries.png";
import followups from "./module-icons/followups.png";
import billing from "./module-icons/billing.png";
import insurance from "./module-icons/insurance.png";
import doctor from "./module-icons/doctor.png";
import pharmacy from "./module-icons/pharmacy.png";
import inventory from "./module-icons/inventory.png";
import inpatient from "./module-icons/inpatient.png";
import documents from "./module-icons/documents.png";

export const crmModuleImages: Partial<Record<ClinicPage, string>> = {
  dashboard, patients, appointments, queue, enquiries, followups, billing, insurance,
  "our-doctors": doctor, doctor, pharmacy, inventory, inpatient, documents,
};

type Module = {
  page: ClinicPage;
  label: string;
  icon: IconName;
  roles?: readonly string[];
  requiredRoles?: readonly string[];
};

export const crmGroups: { label: string; modules: readonly Module[] }[] = [
  { label: "Front Desk", modules: [
    { page: "ambulance", label: "Emergency Requests", icon: "bell", roles: ["admin", "reception"] },
    { page: "dashboard", label: "Dashboard", icon: "bars" },
    { page: "patients", label: "Patients", icon: "people", roles: ["reception"] },
    { page: "appointments", label: "Appointments", icon: "calendar", roles: ["reception"] },
    { page: "queue", label: "OPD Queue", icon: "people", roles: ["reception", "doctor", "clinician_reviewer"] },
    { page: "enquiries", label: "Enquiries", icon: "file", roles: ["reception"] },
    { page: "lab-requests", label: "Lab Requests", icon: "lab", roles: ["reception"] },
    { page: "contact-messages", label: "Contact Us", icon: "file", roles: ["reception", "admin"] },
    { page: "followups", label: "Follow-ups", icon: "calendar", roles: [] },
  ] },
  { label: "Finance", modules: [
    { page: "billing", label: "Billing", icon: "billing", roles: ["billing"] },
    { page: "insurance", label: "Insurance", icon: "file", roles: ["admin", "insurance"] },
  ] },
  { label: "Hospital Operations", modules: [
    { page: "our-doctors", label: "Our Doctors", icon: "people", roles: [] },
    { page: "doctor", label: "Doctor Desk", icon: "doctor", roles: ["doctor"] },
    { page: "review", label: "Note Review", icon: "file", roles: ["clinician_reviewer"] },
    { page: "laboratory", label: "Lab & Radiology", icon: "lab", roles: ["doctor", "clinician_reviewer", "lab_tech"] },
    { page: "pharmacy", label: "Pharmacy", icon: "pill", roles: ["pharmacy"] },
    { page: "inventory", label: "Inventory", icon: "box", roles: ["admin", "inventory"] },
    { page: "inpatient", label: "Beds & IPD", icon: "bed", roles: ["admin", "inpatient"] },
    { page: "care-review", label: "Care-team Review", icon: "doctor", roles: ["doctor", "clinician_reviewer"] },
    { page: "documents", label: "Documents", icon: "file", roles: ["reception", "doctor", "clinician_reviewer"] },
  ] },
  { label: "Patient Engagement", modules: [
    { page: "communications", label: "Communication Centre", icon: "file", roles: ["admin", "reception"] },
    { page: "referrals", label: "Referrals", icon: "people", roles: ["reception"] },
    { page: "feedback", label: "Feedback & Complaints", icon: "file", roles: ["reception"] },
    { page: "campaigns", label: "Campaigns", icon: "bell", roles: ["admin"] },
  ] },
  { label: "Operations tools", modules: [
    { page: "kiosk", label: "Check-in kiosk", icon: "calendar", roles: ["admin", "reception"] },
    { page: "opd-display", label: "Waiting-room display", icon: "people", roles: ["admin", "reception"] },
    { page: "handover", label: "Shift handover", icon: "file", roles: ["admin", "reception", "inpatient", "doctor", "clinician_reviewer"] },
    { page: "housekeeping", label: "Bed turnover", icon: "bed", roles: ["admin", "inpatient", "housekeeping"] },
    { page: "equipment", label: "Equipment maintenance", icon: "box", roles: [] },
    { page: "transport", label: "Patient transport", icon: "bed", roles: ["admin", "inpatient", "reception", "transport"] },
    { page: "purchasing", label: "Vendors and purchasing", icon: "billing", roles: ["admin", "inventory"] },
    { page: "international", label: "International patient desk", icon: "people", roles: ["admin", "international"] },
  ] },
  { label: "Administration", modules: [
    { page: "reports", label: "Reports", icon: "bars", roles: ["admin"] },
    { page: "setup", label: "Facility Setup", icon: "box", roles: ["admin"] },
    { page: "audit", label: "Audit History", icon: "file", roles: ["admin"] },
  ] },
];

export function canOpenModule(module: Module, roles: string[]) {
  if (module.requiredRoles?.some((role) => !roles.includes(role))) return false;
  if (!module.roles) return true;
  return module.roles.length ? module.roles.some((role) => roles.includes(role)) : roles.length > 0;
}
