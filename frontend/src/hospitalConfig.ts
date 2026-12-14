// Import approved images locally with esbuild. Keep unpublished content empty.
type Link = { label: string; href: string };
type PublicBrand = {
  name?: string;
  logo?: string;
  primary: string;
  accent: string;
  banner?: string;
  building?: string;
  introduction?: string;
  about: [string, string][];
  statistics: [string, string][];
  departments: Record<string, { description: string; image?: string; more?: string }>;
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
  primary: "#1d4ed8",
  accent: "#ff8b50",
  about: [],
  statistics: [],
  facilities: [],
  testimonials: [],
  articles: [],
  social: [],
  departments: {
    "General Medicine": { description: "A place to start for general health concerns and follow-up visits.", more:"Request an outpatient consultation, arrange a follow-up or review previous reports with a doctor." },
  },
  faqs: [
    ["How do I activate my patient account or recover access?", "Visit reception with identification. After verification, reception can recover your User ID and issue a one-time activation link to set a new password."],
    ["How do I book an appointment?", "Choose Book Appointment, enter your details and preferred time. Reception will call to confirm."],
    ["How do I request a lab test?", "Choose Lab Tests, add tests to your cart and select a centre visit or home collection."],
    ["Where can I find my lab reports?", "Choose Reports and verify your registered mobile number with an OTP. Only released reports are available."],
  ],
};
