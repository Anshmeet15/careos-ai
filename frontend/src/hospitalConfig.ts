// Import approved images locally with esbuild. Keep unpublished content empty.
import cardiologyPhoto from "./hospital-photos/department-cardiology.webp";
import criticalCarePhoto from "./hospital-photos/hospital-ward.webp";
import dermatologyPhoto from "./hospital-photos/department-dermatology.webp";
import emergencyPhoto from "./hospital-photos/department-emergency.webp";
import endocrinologyPhoto from "./hospital-photos/department-endocrinology.webp";
import generalMedicinePhoto from "./hospital-photos/department-general-medicine.webp";
import pediatricsPhoto from "./hospital-photos/department-pediatrics.webp";
import radiologyPhoto from "./hospital-photos/department-radiology.webp";

type Link = { label: string; href: string };
type PublicBrand = {
  name?: string;
  logo?: string;
  primary?: string;
  accent?: string;
  banner?: string;
  building?: string;
  introduction?: string;
  about: [string, string][];
  statistics: [string, string][];
  departments: Record<string, { description?: string; image?: string; imagePosition?: string; more?: string }>;
  facilities: { name: string; description: string; image: string; action: Link }[];
  testimonials: { quote: string; displayName: string; date: string; department: string; rating?: number }[];
  articles: { title: string; image: string; author: string; date: string; category: string; href: string }[];
  social: Link[];
  email?: string;
  whatsapp?: string;
  mapImage?: string;
  directions?: string;
  visitingHours?: string;
  privacy?: string;
  terms?: string;
  faqs: [string, string][];
};

export const brand: PublicBrand = {
  about: [],
  statistics: [],
  facilities: [],
  testimonials: [],
  articles: [],
  social: [],
  departments: {
    Cardiology: { image: cardiologyPhoto, imagePosition: "90% 50%" },
    "Critical Care": { image: criticalCarePhoto },
    Dermatology: { image: dermatologyPhoto, imagePosition: "50% 30%" },
    "Emergency Medicine": { image: emergencyPhoto, imagePosition: "66% 50%" },
    Endocrinology: { image: endocrinologyPhoto },
    "General Medicine": {
      image: generalMedicinePhoto,
      imagePosition: "70% 50%",
      description: "A place to start for general health concerns and follow-up visits.",
      more: "Request an outpatient consultation, arrange a follow-up or review previous reports with a doctor.",
    },
    Pediatrics: { image: pediatricsPhoto, imagePosition: "36% 50%" },
    Radiology: { image: radiologyPhoto, imagePosition: "90% 50%" },
  },
  faqs: [
    ["How do I activate my patient account or recover access?", "Visit reception with identification. After verification, reception can recover your User ID and issue a one-time activation link to set a new password."],
    ["How do I book an appointment?", "Choose Book Appointment, enter your details and preferred time. Reception will call to confirm."],
    ["How do I request a lab test?", "Choose Lab Tests, add tests to your cart and select a centre visit or home collection."],
    ["Where can I find my lab reports?", "Choose Reports and verify your registered mobile number with an OTP. Only released reports are available."],
  ],
};
