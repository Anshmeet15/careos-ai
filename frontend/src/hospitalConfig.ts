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
    "General Medicine": { description: "A place to start for general health concerns and follow-up visits." },
  },
  faqs: [
    [
      "How do I book an appointment?",
      "Sign in, choose Book Appointment and choose a department, doctor and time in IST. Review the details and confirm. Your visit appears in My appointments.",
    ],
    [
      "How do I register as a new patient?",
      "Choose User Login, then Register. Enter your name, birth date and mobile number. Email is optional. Follow the verification steps to access services on this website.",
    ],
    [
      "Where can I find my lab reports?",
      "Select View Lab Reports under Services. Only reports released by your care team appear here.",
    ],
    [
      "How can I check my OPD queue position?",
      "After check-in, select Track OPD Queue to see how many visits are ahead of you.",
    ],
    ["Where are my previous prescriptions?", "Select View Prescriptions to see prescriptions from signed visits."],
    [
      "What if I forget my username?",
      "Select User Login, choose Password and then Use name and date of birth. Enter your original password. If you still need help, contact reception.",
    ],
  ],
};
