import type { Extraction, LessonPlan, SlideSpec } from "./types";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export class ApiError extends Error {}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError(
      `Không gọi được máy chủ tại ${API_URL}. Hãy chạy backend trước ` +
        "(xem README: uvicorn app.main:app --port 8000), rồi thử lại."
    );
  }
  if (!resp.ok) {
    let detail = `Máy chủ trả lỗi ${resp.status}.`;
    try {
      const data = await resp.json();
      if (data?.detail) detail = String(data.detail);
    } catch { /* giữ thông báo mặc định */ }
    throw new ApiError(detail);
  }
  return (await resp.json()) as T;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export interface Health { status: string; ai_mode: "gemini" | "demo"; gemini_model: string | null; note: string | null }

export interface LessonRecord {
  id: string; title: string; grade: number; subject: string; book_series: string;
  duration_min: number; status: string; theme: string;
  pages: { stored_name: string; filename: string; position: number }[];
  extraction: Extraction | null; plan: LessonPlan | null;
}

export type ExtractionEdit = Pick<Extraction,
  "text" | "key_points" | "picture_descriptions" | "exercises" | "questions_in_book" | "hard_words" | "needs_review">;

export const api = {
  health: () => request<Health>("/health"),
  createLesson: (body: { title: string; grade: number; subject: string; book_series: string; duration_min: number }) =>
    request<{ id: string }>("/api/lessons", json(body)),
  getLesson: (lessonId: string) => request<LessonRecord>(`/api/lessons/${lessonId}`),
  pageUrl: (lessonId: string, storedName: string) => `${API_URL}/api/lessons/${lessonId}/pages/${storedName}`,
  uploadPages: async (lessonId: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<{ total_pages: number }>(`/api/lessons/${lessonId}/pages`, {
      method: "POST", body: form,
    });
  },
  extract: (lessonId: string) =>
    request<{ extraction: Extraction; ai_mode: string }>(`/api/lessons/${lessonId}/extract`, { method: "POST" }),
  updateExtraction: (lessonId: string, edit: ExtractionEdit) =>
    request<{ extraction: Extraction }>(`/api/lessons/${lessonId}/extraction`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(edit),
    }),
  createPlan: (lessonId: string) =>
    request<{ plan: LessonPlan; ai_mode: string }>(`/api/lessons/${lessonId}/plan`, { method: "POST" }),
  updatePlan: (lessonId: string, slides: SlideSpec[], theme: string) =>
    request<{ plan: LessonPlan }>(`/api/lessons/${lessonId}/plan`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slides, theme }),
    }),
  exportPptx: async (lessonId: string, theme: string): Promise<Blob> => {
    let resp: Response;
    try {
      resp = await fetch(`${API_URL}/api/lessons/${lessonId}/export/pptx`, json({ theme }));
    } catch {
      throw new ApiError(`Không gọi được máy chủ tại ${API_URL}. Hãy chạy backend trước rồi thử lại.`);
    }
    if (!resp.ok) {
      let detail = `Xuất PowerPoint thất bại (lỗi ${resp.status}).`;
      try {
        const data = await resp.json();
        if (data?.detail) detail = String(data.detail);
      } catch { /* giữ mặc định */ }
      throw new ApiError(detail);
    }
    return resp.blob();
  },
};
