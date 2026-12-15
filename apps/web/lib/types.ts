export type Layout =
  | "cover" | "warmup" | "objectives" | "observe" | "explore" | "knowledge"
  | "practice" | "discussion" | "apply" | "quiz" | "summary" | "homework";

export interface SlideContent {
  headline: string;
  bullets: string[];
  question: string;
  options: string[];
  correct_options: number[];
}

export interface SlideSpec {
  id: string;
  layout: Layout;
  title: string;
  minutes: number;
  purpose: string;
  slide_content: SlideContent;
  teacher_question: string;
  expected_answer: string;
  teacher_script: string;
  class_organization: string;
  support_weak: string;
  challenge_strong: string;
  source_refs: string[];
}

export interface LessonPlan {
  title: string;
  grade: number;
  subject: string;
  book_series: string;
  duration_min: number;
  is_demo: boolean;
  demo_note: string;
  review_notes: string[];
  slides: SlideSpec[];
}

export interface Extraction {
  page_title: string;
  text: string;
  key_points: string[];
  picture_descriptions: string[];
  exercises: string[];
  questions_in_book: string[];
  hard_words: string[];
  needs_review: string[];
  confidence: "cao" | "trung_binh" | "thap";
  is_demo: boolean;
  demo_note: string;
}

export const LAYOUT_LABELS: Record<Layout, string> = {
  cover: "Bìa",
  warmup: "Khởi động",
  objectives: "Mục tiêu",
  observe: "Quan sát tranh",
  explore: "Khám phá",
  knowledge: "Kiến thức cần nhớ",
  practice: "Luyện tập",
  discussion: "Thảo luận cặp",
  apply: "Vận dụng",
  quiz: "Kiểm tra nhanh",
  summary: "Tổng kết",
  homework: "Dặn dò",
};

export interface Theme {
  id: string;
  label: string;
  bg: string; sky: string; hill: string; hill2: string;
  primary: string; accent: string; card: string;
  text: string; muted: string;
  owlBody: string; owlBelly: string; owlWing: string;
}

/** Tông màu dùng chung với backend (apps/api/app/schemas.py THEMES). */
export const THEMES: Theme[] = [
  { id: "vuon-xanh", label: "Vườn xanh", bg: "#EAF7E3", sky: "#BDE8C3", hill: "#7BC47F", hill2: "#4E9B57", primary: "#1E7A46", accent: "#F2A93B", card: "#FFFFFF", text: "#173D28", muted: "#4A6B57", owlBody: "#8A5A33", owlBelly: "#F5E0C0", owlWing: "#6E4423" },
  { id: "bien-troi", label: "Biển trời", bg: "#E3F2FD", sky: "#A9D6F5", hill: "#6FB7E8", hill2: "#3E8CC7", primary: "#1565A6", accent: "#FF8A5B", card: "#FFFFFF", text: "#123A57", muted: "#47657C", owlBody: "#5B7C99", owlBelly: "#EAF3FA", owlWing: "#41617E" },
  { id: "nang-am", label: "Nắng ấm", bg: "#FFF4DE", sky: "#FFE0A8", hill: "#F5C26B", hill2: "#E89B3C", primary: "#B45F06", accent: "#D94F30", card: "#FFFFFF", text: "#4A2E12", muted: "#7A5B38", owlBody: "#9C6B30", owlBelly: "#FFF0D6", owlWing: "#7A4F1D" },
];

export const CONFIDENCE_LABELS: Record<Extraction["confidence"], string> = {
  cao: "Đọc rõ", trung_binh: "Có vài chỗ chưa chắc", thap: "Đọc chưa chắc — cần rà kỹ",
};

/** Ngân sách chữ mặt slide — khớp apps/api/app/schemas.py (LAYOUT_BULLET_BUDGET...). */
export const LIMITS = { title: 50, headline: 60, question: 100, option: 60, options: 4 };
export function bulletBudget(layout: Layout): [number, number] {
  const b: Partial<Record<Layout, [number, number]>> = {
    cover: [2, 40], objectives: [3, 60], summary: [3, 60], knowledge: [3, 55],
    practice: [1, 60], quiz: [1, 60], homework: [4, 60],
  };
  return b[layout] ?? [4, 60];
}

/** Ảnh trang sách cho slide — cùng luật với pptx_export.page_index_for. */
export function pageIndexFor(plan: LessonPlan, index: number, nPages: number): number | null {
  const slide = plan.slides[index];
  if (!nPages || (slide.layout !== "observe" && slide.layout !== "explore")) return null;
  for (const ref of slide.source_refs) {
    const m = ref.match(/^\s*Trang\s+(\d+)/i);
    if (m && +m[1] >= 1 && +m[1] <= nPages) return +m[1] - 1;
  }
  if (slide.layout !== "observe") return null;
  const cursor = plan.slides.slice(0, index).filter((s) => s.layout === "observe").length;
  return cursor % nPages;
}
