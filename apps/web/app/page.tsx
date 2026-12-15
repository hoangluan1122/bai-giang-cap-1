"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import sampleLesson from "../../../packages/shared/sample-lesson.json";
import SlidePreview from "@/components/SlidePreview";
import { api, type ExtractionEdit, type Health } from "@/lib/api";
import {
  CONFIDENCE_LABELS, LAYOUT_LABELS, LIMITS, THEMES, bulletBudget,
  type Extraction, type LessonPlan, type SlideSpec,
} from "@/lib/types";

const SAMPLE = sampleLesson as unknown as LessonPlan;
const STEPS = ["1 · Tải trang sách", "2 · Nội dung bài", "3 · Dàn ý & kịch bản", "4 · Trình chiếu & xuất file"];
const SUBJECTS = ["Đạo đức", "Tiếng Việt", "Toán", "Tự nhiên và Xã hội", "Khoa học", "Lịch sử và Địa lí", "Tin học", "Âm nhạc", "Mĩ thuật", "Tiếng Anh"];
const DRAFT_KEY = "bai-giang-cap-1:nhap";
const MAX_BYTES = 10 * 1024 * 1024;
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

interface Draft {
  savedAt: string; step: number; lessonId: string | null;
  form: { title: string; grade: number; subject: string; bookSeries: string; duration: number };
  extraction: Extraction | null; plan: LessonPlan | null; themeId: string;
}

const lines = (v: string) => v.split("\n").map((x) => x.trim()).filter(Boolean);

export default function Home() {
  const [step, setStep] = useState(0);
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState("");
  const [busy, setBusy] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const retryRef = useRef<(() => void) | null>(null);

  const [title, setTitle] = useState("Bài 3: Yêu lao động");
  const [grade, setGrade] = useState(4);
  const [subject, setSubject] = useState("Đạo đức");
  const [bookSeries, setBookSeries] = useState("Kết nối tri thức");
  const [duration, setDuration] = useState(35);
  const [files, setFiles] = useState<File[]>([]);
  const [serverPages, setServerPages] = useState<string[]>([]);
  const [lessonId, setLessonId] = useState<string | null>(null);
  const [extraction, setExtraction] = useState<Extraction | null>(null);
  const [plan, setPlan] = useState<LessonPlan | null>(null);
  const [themeId, setThemeId] = useState(THEMES[0].id);
  const [slideIdx, setSlideIdx] = useState(0);
  const [showAnswer, setShowAnswer] = useState(false);
  const [musicOn, setMusicOn] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [savedAt, setSavedAt] = useState("");

  const theme = THEMES.find((t) => t.id === themeId) || THEMES[0];
  const localImages = useMemo(() => files.map((f) => URL.createObjectURL(f)), [files]);
  useEffect(() => () => localImages.forEach((u) => URL.revokeObjectURL(u)), [localImages]);
  // Ảnh đã lên máy chủ là nguồn chính (còn sau khi tải lại trang); ảnh cục bộ chỉ để xem trước.
  const pageImages = serverPages.length ? serverPages : localImages;
  const totalMinutes = plan?.slides.reduce((a, s) => a + (Number(s.minutes) || 0), 0) || 0;

  useEffect(() => {
    api.health().then(setHealth).catch((e) => setHealthError(e instanceof Error ? e.message : String(e)));
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      if (raw) setDraft(JSON.parse(raw) as Draft);
    } catch { /* nháp hỏng: bỏ qua */ }
  }, []);

  // Tự lưu nháp trên máy này mỗi khi nội dung đổi (không cần mạng).
  useEffect(() => {
    if (!extraction && !plan) return;
    const t = window.setTimeout(() => {
      const d: Draft = {
        savedAt: new Date().toISOString(), step, lessonId,
        form: { title, grade, subject, bookSeries, duration }, extraction, plan, themeId,
      };
      try { localStorage.setItem(DRAFT_KEY, JSON.stringify(d)); setSavedAt(new Date().toLocaleTimeString("vi-VN")); }
      catch { /* bộ nhớ trình duyệt đầy: bỏ qua, vẫn còn nút lưu lên máy chủ */ }
    }, 800);
    return () => window.clearTimeout(t);
  }, [extraction, plan, step, lessonId, title, grade, subject, bookSeries, duration, themeId]);

  useEffect(() => {
    if (!busy) return;
    setElapsed(0);
    const t = window.setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [busy]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (step !== 3 || !plan) return;
      if (e.key === "ArrowRight") { setSlideIdx((i) => Math.min(plan.slides.length - 1, i + 1)); setShowAnswer(false); }
      if (e.key === "ArrowLeft") { setSlideIdx((i) => Math.max(0, i - 1)); setShowAnswer(false); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step, plan]);

  const run = (label: string, fn: () => Promise<void>) => {
    const attempt = async () => {
      setBusy(label); setError(""); setNotice("");
      try { await fn(); retryRef.current = null; }
      catch (e) { setError(e instanceof Error ? e.message : String(e)); retryRef.current = () => void attempt(); }
      finally { setBusy(""); }
    };
    return attempt();
  };

  const loadServerPages = async (id: string) => {
    const lesson = await api.getLesson(id);
    setServerPages(lesson.pages.map((p) => api.pageUrl(id, p.stored_name)));
    return lesson;
  };

  const restoreDraft = () => run("Đang mở bản nháp…", async () => {
    if (!draft) return;
    setTitle(draft.form.title); setGrade(draft.form.grade); setSubject(draft.form.subject);
    setBookSeries(draft.form.bookSeries); setDuration(draft.form.duration);
    setExtraction(draft.extraction); setPlan(draft.plan); setThemeId(draft.themeId);
    setLessonId(draft.lessonId); setStep(draft.step); setSlideIdx(0); setDraft(null);
    if (draft.lessonId) {
      try { await loadServerPages(draft.lessonId); }
      catch { setLessonId(null); throw new Error("Đã mở nháp, nhưng máy chủ không còn bài này (ảnh trang sách mất). Nội dung vẫn sửa được; khi xuất PowerPoint sẽ tạo bài mới không kèm ảnh."); }
    }
    setNotice("Đã mở bản nháp đã lưu trên máy này.");
  });

  const openSample = () => {
    setPlan(structuredClone(SAMPLE));
    setTitle(SAMPLE.title); setGrade(SAMPLE.grade); setSubject(SAMPLE.subject);
    setDuration(SAMPLE.duration_min); setSlideIdx(0); setShowAnswer(false);
    setLessonId(null); setServerPages([]); setExtraction(null);
    setStep(3); setError("");
    setNotice("Đã mở bài mẫu “Yêu lao động”: 13 slide, 35 phút. Bấm xuất PowerPoint để tải file thật.");
  };

  const pickFiles = (list: File[]) => {
    const bad = list.find((f) => !IMAGE_TYPES.includes(f.type));
    const big = list.find((f) => f.size > MAX_BYTES);
    setError(
      list.length > 6 ? "Chỉ chọn tối đa 6 ảnh trang sách."
        : bad ? `File “${bad.name}” không phải ảnh JPG/PNG/WebP.`
          : big ? `Ảnh “${big.name}” lớn hơn 10 MB. Hãy chụp lại hoặc giảm dung lượng.` : "");
    setFiles(list.filter((f) => IMAGE_TYPES.includes(f.type) && f.size <= MAX_BYTES).slice(0, 6));
    // Đổi ảnh = bài mới trên máy chủ, tránh lẫn ảnh cũ.
    setLessonId(null); setServerPages([]);
  };

  const readPages = async (id: string) => {
    const { extraction: ext, ai_mode } = await api.extract(id);
    setExtraction(ext);
    setStep(1);
    setNotice(ai_mode === "demo"
      ? "Máy chủ đang ở chế độ DEMO (chưa có khóa Gemini): chưa đọc được ảnh, hãy tự nhập nội dung trang sách ở bước này."
      : "AI đã đọc trang sách. Hãy rà lại từng mục, nhất là phần “Cần rà lại”, trước khi tạo dàn ý.");
  };

  const uploadAndRead = () => run("Đang tải trang sách và đọc nội dung…", async () => {
    let id = lessonId;
    if (!id) {
      if (files.length < 2 || files.length > 6) throw new Error("Hãy chọn từ 2 đến 6 ảnh trang sách.");
      if (!title.trim()) throw new Error("Hãy nhập tên bài.");
      const lesson = await api.createLesson({ title, grade, subject, book_series: bookSeries, duration_min: duration });
      await api.uploadPages(lesson.id, files);
      id = lesson.id;
      setLessonId(id);
      await loadServerPages(id);
    }
    await readPages(id); // lỗi ở đây: “Thử lại” chỉ đọc lại, không tạo bài trùng
  });

  const editAsServer = (ext: Extraction): ExtractionEdit => ({
    text: ext.text, key_points: ext.key_points, picture_descriptions: ext.picture_descriptions,
    exercises: ext.exercises, questions_in_book: ext.questions_in_book, hard_words: ext.hard_words,
    needs_review: ext.needs_review,
  });

  const saveAndPlan = () => run("Đang soạn dàn ý bài giảng…", async () => {
    if (!lessonId || !extraction) throw new Error("Chưa có bài giảng trên máy chủ. Hãy làm bước 1 trước.");
    if (!extraction.text.trim()) throw new Error("Nội dung trang sách đang trống. Hãy nhập nội dung trước khi tạo dàn ý.");
    await api.updateExtraction(lessonId, editAsServer(extraction));
    const { plan: p, ai_mode } = await api.createPlan(lessonId);
    setPlan(p); setSlideIdx(0); setStep(2);
    setNotice(ai_mode === "demo"
      ? "Dàn ý DEMO xác định (chưa gắn khóa Gemini), chưa bám nội dung sách thật. Sửa nội dung từng slide ở bước này."
      : "AI đã soạn dàn ý và qua kiểm định tự động. Hãy đọc kỹ câu hỏi, đáp án, lời dẫn trước khi dạy.");
  });

  const saveDraftToServer = () => run("Đang lưu nháp…", async () => {
    if (!lessonId) { setNotice("Đã lưu nháp trên máy này (bài chưa có trên máy chủ)."); return; }
    if (step === 1 && extraction) await api.updateExtraction(lessonId, editAsServer(extraction));
    if (step >= 2 && plan) await api.updatePlan(lessonId, plan.slides, themeId);
    setNotice("Đã lưu nháp trên máy này và trên máy chủ.");
  });

  const savePlan = () => run("Đang kiểm tra và lưu dàn ý…", async () => {
    if (!plan) return;
    if (totalMinutes !== plan.duration_min)
      throw new Error(`Tổng thời lượng đang là ${totalMinutes} phút, phải đúng ${plan.duration_min} phút.`);
    if (lessonId) {
      const { plan: saved } = await api.updatePlan(lessonId, plan.slides, themeId);
      setPlan({ ...saved, review_notes: saved.review_notes ?? plan.review_notes });
      setNotice("Dàn ý đã qua kiểm định và được lưu lên máy chủ.");
    } else {
      setNotice("Đang sửa bài mẫu trên trình duyệt. Khi xuất PowerPoint, hệ thống sẽ kiểm định và tạo bài trên máy chủ.");
    }
    setStep(3);
  });

  const exportPptx = () => run("Đang xuất PowerPoint…", async () => {
    if (!plan) throw new Error("Chưa có dàn ý để xuất.");
    let id = lessonId;
    if (!id) {
      const lesson = await api.createLesson({
        title: plan.title, grade: plan.grade, subject: plan.subject,
        book_series: plan.book_series, duration_min: plan.duration_min,
      });
      id = lesson.id; setLessonId(id);
    }
    await api.updatePlan(id, plan.slides, themeId);
    const blob = await api.exportPptx(id, themeId);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${plan.title.replace(/[^\p{L}\p{N}]+/gu, "-")}.pptx`;
    a.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 2000);
    setNotice(`Đã tạo file PowerPoint ${plan.slides.length} slide kèm ghi chú giáo viên (${Math.round(blob.size / 1024)} KB). Trình duyệt đang tải xuống.`);
  });

  const patchSlide = (i: number, patch: Partial<SlideSpec>) => {
    if (!plan) return;
    setPlan({ ...plan, slides: plan.slides.map((s, k) => (k === i ? { ...s, ...patch } : s)) });
  };
  const patchContent = (i: number, patch: Partial<SlideSpec["slide_content"]>) => {
    if (!plan) return;
    patchSlide(i, { slide_content: { ...plan.slides[i].slide_content, ...patch } });
  };
  const patchExtraction = (patch: Partial<Extraction>) => extraction && setExtraction({ ...extraction, ...patch });

  const isDemo = health?.ai_mode === "demo";
  const reviewNotes = plan?.review_notes ?? [];

  return (
    <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold">Bài giảng cấp 1 từ trang sách</h1>
          <p className="mt-1 text-[15px] text-emerald-900/70">
            Chụp 2–6 trang sách → duyệt dàn ý tiết {duration} phút → slide đẹp, đủ ý dạy, xuất PowerPoint kèm ghi chú giáo viên.
          </p>
        </div>
        <div className="rounded-xl bg-white px-4 py-3 text-sm shadow-sm">
          {health ? (
            health.ai_mode === "gemini"
              ? <span className="font-semibold text-emerald-700">Máy chủ sẵn sàng · AI Gemini thật ({health.gemini_model})</span>
              : <span className="font-semibold text-amber-700">Máy chủ sẵn sàng · CHẾ ĐỘ DEMO (chưa có khóa Gemini)</span>
          ) : (
            <span className="font-semibold text-red-700">Máy chủ chưa chạy — xem hướng dẫn trong README</span>
          )}
        </div>
      </header>

      {draft && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900">
          <span>Có bản nháp “{draft.form.title}” lưu lúc {new Date(draft.savedAt).toLocaleString("vi-VN")}.</span>
          <button onClick={restoreDraft} className="rounded-lg bg-sky-700 px-3 py-1.5 font-bold text-white">Mở bản nháp</button>
          <button onClick={() => { localStorage.removeItem(DRAFT_KEY); setDraft(null); }} className="font-semibold underline">Bỏ nháp</button>
        </div>
      )}
      {healthError && !health && (
        <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{healthError}</div>
      )}
      {error && (
        <div role="alert" className="mt-4 flex flex-wrap items-center gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800">
          <span className="flex-1">{error}</span>
          {retryRef.current && !busy && (
            <button onClick={() => retryRef.current?.()} className="rounded-lg bg-red-700 px-3 py-1.5 font-bold text-white">Thử lại</button>
          )}
        </div>
      )}
      {notice && <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900">{notice}</div>}
      {busy && (
        <div role="status" className="mt-4 flex items-center gap-3 rounded-xl bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900">
          <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-amber-700 border-t-transparent" />
          {busy} {elapsed}s
          {!isDemo && elapsed > 8 && <span className="font-normal">· AI soạn dàn ý thường mất 1–3 phút, đừng đóng trang.</span>}
        </div>
      )}

      <nav className="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {STEPS.map((label, i) => (
          <button key={label} onClick={() => setStep(i)}
            className={`rounded-xl px-3 py-3 text-sm font-bold shadow-sm transition ${step === i ? "bg-emerald-700 text-white" : "bg-white text-emerald-900 hover:bg-emerald-50"}`}>
            {label}
          </button>
        ))}
      </nav>
      {savedAt && (extraction || plan) && (
        <div className="mt-2 text-right text-xs text-emerald-900/60">Nháp tự lưu trên máy này lúc {savedAt}</div>
      )}

      {step === 0 && (
        <section className="mt-6 rounded-2xl bg-white p-5 shadow-sm sm:p-7">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-extrabold">Bước 1 · Thông tin bài và trang sách</h2>
            <button onClick={openSample} className="rounded-xl bg-amber-400 px-4 py-2.5 font-bold text-amber-950 shadow-sm hover:bg-amber-300">
              Mở bài mẫu “Yêu lao động”
            </button>
          </div>
          <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Field label="Tên bài">
              <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
            </Field>
            <Field label="Lớp">
              <select className="input" value={grade} onChange={(e) => setGrade(Number(e.target.value))}>
                {[1, 2, 3, 4, 5].map((g) => <option key={g} value={g}>Lớp {g}</option>)}
              </select>
            </Field>
            <Field label="Môn">
              <select className="input" value={subject} onChange={(e) => setSubject(e.target.value)}>
                {SUBJECTS.map((s) => <option key={s}>{s}</option>)}
              </select>
            </Field>
            <Field label="Bộ sách">
              <input className="input" value={bookSeries} onChange={(e) => setBookSeries(e.target.value)} />
            </Field>
            <Field label="Thời lượng (phút)">
              <input type="number" min={15} max={60} className="input"
                value={duration} onChange={(e) => setDuration(Number(e.target.value))} />
            </Field>
          </div>

          <label className="mt-6 block cursor-pointer rounded-2xl border-2 border-dashed border-emerald-600/40 bg-emerald-50/60 px-5 py-8 text-center hover:bg-emerald-50">
            <span className="block text-lg font-extrabold text-emerald-800">Chọn 2–6 ảnh trang sách (đúng thứ tự trang)</span>
            <span className="mt-1 block text-sm text-emerald-900/70">JPG, PNG hoặc WebP, mỗi ảnh tối đa 10 MB. Chụp thẳng, đủ sáng, không lóa.</span>
            <input type="file" accept="image/jpeg,image/png,image/webp" multiple className="hidden"
              onChange={(e) => pickFiles(Array.from(e.target.files || []))} />
          </label>
          {pageImages.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-3">
              {pageImages.map((src, i) => (
                <figure key={src} className="text-center text-xs font-semibold">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={src} alt={`Trang sách ${i + 1}`} className="h-36 w-28 rounded-lg object-cover shadow" />
                  <figcaption className="mt-1">Trang {i + 1}</figcaption>
                </figure>
              ))}
              <div className="self-center text-sm font-semibold">
                {serverPages.length ? `Đã tải ${serverPages.length} trang lên máy chủ` : `Đã chọn ${files.length} trang`}
              </div>
            </div>
          )}
          <button onClick={uploadAndRead} disabled={!!busy}
            className="btn-primary mt-6">
            {lessonId ? "Đọc lại nội dung trang sách" : "Tải trang và đọc nội dung"}
          </button>
          <p className="mt-3 text-sm text-emerald-900/60">
            Ảnh trang sách được gửi tới máy chủ của hệ thống{isDemo ? "" : " và gửi cho Google Gemini để đọc chữ, tranh, bài tập"}.
            Hệ thống không dùng ảnh để huấn luyện mô hình. Giáo viên luôn rà lại nội dung trước khi dạy.
          </p>
        </section>
      )}

      {step === 1 && (
        <section className="mt-6 rounded-2xl bg-white p-5 shadow-sm sm:p-7">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-extrabold">Bước 2 · Nội dung đọc từ trang sách</h2>
            {extraction && !extraction.is_demo && (
              <span className={`rounded-full px-3 py-1 text-sm font-bold ${extraction.confidence === "cao" ? "bg-emerald-100 text-emerald-800" : extraction.confidence === "trung_binh" ? "bg-amber-100 text-amber-900" : "bg-red-100 text-red-800"}`}>
                Mức chắc chắn: {CONFIDENCE_LABELS[extraction.confidence]}
              </span>
            )}
          </div>
          {!extraction ? (
            <p className="mt-4 text-emerald-900/70">Chưa có nội dung. Hãy làm bước 1, hoặc mở bài mẫu ở bước 1 để xem trước.</p>
          ) : (
            <>
              {extraction.is_demo && (
                <div className="mt-4 rounded-xl bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900">DEMO · {extraction.demo_note}</div>
              )}
              {extraction.needs_review.length > 0 && (
                <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
                  <b>Cần rà lại trước khi dạy:</b>
                  <ul className="ml-5 mt-1 list-disc">{extraction.needs_review.map((n) => <li key={n}>{n}</li>)}</ul>
                </div>
              )}
              <Field label="Chữ đọc được (sửa tay được; giữ dòng [Trang N] để AI ghi đúng nguồn)">
                <textarea rows={10} className="input" value={extraction.text}
                  onChange={(e) => patchExtraction({ text: e.target.value })} />
              </Field>
              <div className="grid gap-x-4 sm:grid-cols-2">
                <ListField label="Ý chính (mỗi dòng một ý)" value={extraction.key_points} onChange={(v) => patchExtraction({ key_points: v })} />
                <ListField label="Tranh trong sách" value={extraction.picture_descriptions} onChange={(v) => patchExtraction({ picture_descriptions: v })} />
                <ListField label="Bài tập trong sách" value={extraction.exercises} onChange={(v) => patchExtraction({ exercises: v })} />
                <ListField label="Câu hỏi in trong sách" value={extraction.questions_in_book} onChange={(v) => patchExtraction({ questions_in_book: v })} />
                <ListField label="Từ khó" value={extraction.hard_words} onChange={(v) => patchExtraction({ hard_words: v })} />
                <ListField label="Chỗ chưa chắc (xóa dòng khi đã rà xong)" value={extraction.needs_review} onChange={(v) => patchExtraction({ needs_review: v })} />
              </div>
              <div className="mt-6 flex flex-wrap gap-3">
                <button onClick={saveAndPlan} disabled={!!busy} className="btn-primary">Lưu và tạo dàn ý bài giảng</button>
                <button onClick={saveDraftToServer} disabled={!!busy} className="btn-secondary">Lưu nháp</button>
              </div>
            </>
          )}
        </section>
      )}

      {step === 2 && (
        <section className="mt-6 rounded-2xl bg-white p-5 shadow-sm sm:p-7">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-extrabold">Bước 3 · Dàn ý và kịch bản dạy</h2>
            {plan && (
              <span className={`rounded-full px-3 py-1 text-sm font-bold ${totalMinutes === plan.duration_min ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"}`}>
                {plan.slides.length} slide · {totalMinutes}/{plan.duration_min} phút
              </span>
            )}
          </div>
          {!plan ? (
            <p className="mt-4 text-emerald-900/70">Chưa có dàn ý. Hãy tạo từ bước 2 hoặc mở bài mẫu.</p>
          ) : (
            <>
              {plan.is_demo && <div className="mt-4 rounded-xl bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900">DEMO · {plan.demo_note}</div>}
              {reviewNotes.length > 0 && (
                <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
                  <b>Giáo viên cần kiểm tra lại:</b>
                  <ul className="ml-5 mt-1 list-disc">{reviewNotes.map((n) => <li key={n}>{n}</li>)}</ul>
                </div>
              )}
              <p className="mt-4 text-sm text-emerald-900/70">
                Nguồn ghi “Trang N” là ý lấy từ trang sách; nguồn ghi “Mở rộng” là ví dụ/gợi ý ngoài sách do AI đề xuất.
              </p>
              <div className="mt-3 space-y-3">
                {plan.slides.map((s, i) => (
                  <SlideEditor key={s.id} slide={s} index={i} open={i === 0}
                    onSlide={(patch) => patchSlide(i, patch)} onContent={(patch) => patchContent(i, patch)} />
                ))}
              </div>
              <div className="mt-6 flex flex-wrap gap-3">
                <button onClick={savePlan} disabled={!!busy} className="btn-primary">Kiểm tra, lưu và xem trình chiếu</button>
                <button onClick={saveDraftToServer} disabled={!!busy} className="btn-secondary">Lưu nháp</button>
              </div>
            </>
          )}
        </section>
      )}

      {step === 3 && (
        <section className="mt-6">
          {!plan ? (
            <div className="rounded-2xl bg-white p-7 shadow-sm">
              <p className="text-emerald-900/70">Chưa có bài giảng. Mở bài mẫu ở bước 1 hoặc tạo bài từ trang sách.</p>
              <button onClick={openSample} className="mt-4 rounded-xl bg-amber-400 px-4 py-2.5 font-bold text-amber-950">
                Mở bài mẫu “Yêu lao động”
              </button>
            </div>
          ) : (
            <>
              {plan.is_demo && (
                <div className="mb-3 rounded-xl bg-amber-50 px-4 py-2 text-sm font-semibold text-amber-900">DEMO · {plan.demo_note}</div>
              )}
              <div className="mb-4 flex flex-wrap items-center gap-2">
                {THEMES.map((t) => (
                  <button key={t.id} onClick={() => setThemeId(t.id)}
                    className={`rounded-full px-4 py-2 text-sm font-bold shadow-sm ${themeId === t.id ? "text-white" : "bg-white"}`}
                    style={themeId === t.id ? { background: t.primary } : { color: t.text }}>
                    {t.label}
                  </button>
                ))}
                <MusicButton on={musicOn} setOn={setMusicOn} />
                {(plan.slides[slideIdx].layout === "practice" || plan.slides[slideIdx].layout === "quiz") && (
                  <button onClick={() => setShowAnswer((v) => !v)}
                    className="rounded-full bg-white px-4 py-2 text-sm font-bold shadow-sm">
                    {showAnswer ? "Ẩn đáp án" : "Hiện đáp án"}
                  </button>
                )}
                <button onClick={exportPptx} disabled={!!busy} className="btn-primary ml-auto !py-2.5">
                  Xuất PowerPoint
                </button>
              </div>

              <SlidePreview plan={plan} slide={plan.slides[slideIdx]} index={slideIdx}
                theme={theme} showAnswer={showAnswer} pageImages={pageImages} />

              <div className="mt-4 flex items-center justify-between gap-3">
                <button onClick={() => { setSlideIdx((i) => Math.max(0, i - 1)); setShowAnswer(false); }}
                  disabled={slideIdx === 0}
                  className="rounded-xl bg-white px-5 py-2.5 font-bold shadow-sm disabled:opacity-40">← Slide trước</button>
                <div className="text-sm font-semibold text-emerald-900/70">
                  {LAYOUT_LABELS[plan.slides[slideIdx].layout]} · dùng phím ← → để chuyển
                </div>
                <button onClick={() => { setSlideIdx((i) => Math.min(plan.slides.length - 1, i + 1)); setShowAnswer(false); }}
                  disabled={slideIdx === plan.slides.length - 1}
                  className="rounded-xl bg-white px-5 py-2.5 font-bold shadow-sm disabled:opacity-40">Slide sau →</button>
              </div>

              <div className="mt-4 flex gap-2 overflow-x-auto pb-2">
                {plan.slides.map((s, i) => (
                  <button key={s.id} onClick={() => { setSlideIdx(i); setShowAnswer(false); }}
                    className={`shrink-0 rounded-lg px-3 py-2 text-xs font-bold shadow-sm ${i === slideIdx ? "bg-emerald-700 text-white" : "bg-white"}`}>
                    {i + 1}. {s.title}
                  </button>
                ))}
              </div>

              <details className="mt-2 rounded-2xl bg-white p-5 shadow-sm" open>
                <summary className="cursor-pointer font-extrabold">Kịch bản dạy slide này (ghi chú giáo viên — có trong speaker notes)</summary>
                <div className="mt-3 space-y-2 text-[15px] leading-relaxed">
                  <p><b>Mục đích:</b> {plan.slides[slideIdx].purpose}</p>
                  <p><b>Câu hỏi:</b> {plan.slides[slideIdx].teacher_question}</p>
                  <p><b>Đáp án dự kiến:</b> {plan.slides[slideIdx].expected_answer}</p>
                  <p><b>Lời dẫn:</b> {plan.slides[slideIdx].teacher_script}</p>
                  <p><b>Tổ chức lớp:</b> {plan.slides[slideIdx].class_organization}</p>
                  <p><b>Học sinh yếu:</b> {plan.slides[slideIdx].support_weak}</p>
                  <p><b>Học sinh khá:</b> {plan.slides[slideIdx].challenge_strong}</p>
                  <p><b>Nguồn:</b> {plan.slides[slideIdx].source_refs.join("; ")}</p>
                </div>
              </details>
            </>
          )}
        </section>
      )}

      <footer className="mt-10 pb-4 text-center text-sm text-emerald-900/50">
        MVP cấp 1 · Slide + bài giảng + nhạc nền · Chưa làm cấp 2 và video
      </footer>
    </main>
  );
}

function SlideEditor({ slide: s, index: i, open, onSlide, onContent }: {
  slide: SlideSpec; index: number; open: boolean;
  onSlide: (patch: Partial<SlideSpec>) => void;
  onContent: (patch: Partial<SlideSpec["slide_content"]>) => void;
}) {
  const [maxBullets, maxLen] = bulletBudget(s.layout);
  const c = s.slide_content;
  const hasOptions = s.layout === "practice" || s.layout === "quiz";
  const tooLong = c.bullets.length > maxBullets || c.bullets.some((b) => b.length > maxLen)
    || s.title.length > LIMITS.title || c.headline.length > LIMITS.headline || c.question.length > LIMITS.question
    || c.options.length > LIMITS.options || c.options.some((o) => o.length > LIMITS.option);
  return (
    <details className={`rounded-xl border px-4 py-3 ${tooLong ? "border-red-300 bg-red-50/50" : "border-emerald-900/10 bg-emerald-50/40"}`} open={open}>
      <summary className="cursor-pointer font-bold">
        {i + 1}. [{LAYOUT_LABELS[s.layout]}] {s.title} · {s.minutes} phút
        {tooLong && <span className="ml-2 text-sm text-red-700">— chữ trên slide quá dài</span>}
      </summary>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <Field label="Tiêu đề slide" count={[s.title.length, LIMITS.title]}>
          <input className="input bg-white" value={s.title} onChange={(e) => onSlide({ title: e.target.value })} />
        </Field>
        <Field label="Thời lượng (phút)">
          <input type="number" min={1} max={15} className="input bg-white"
            value={s.minutes} onChange={(e) => onSlide({ minutes: Number(e.target.value) })} />
        </Field>
        <Field label="Mục đích hoạt động">
          <textarea rows={2} className="input bg-white" value={s.purpose} onChange={(e) => onSlide({ purpose: e.target.value })} />
        </Field>
        <Field label="Dòng nhấn trên slide" count={[c.headline.length, LIMITS.headline]}>
          <input className="input bg-white" value={c.headline} onChange={(e) => onContent({ headline: e.target.value })} />
        </Field>
        <Field label={`Ý trên mặt slide (mỗi dòng một ý, tối đa ${maxBullets} ý × ${maxLen} ký tự)`}
          count={[Math.max(0, ...c.bullets.map((b) => b.length)), maxLen]}>
          <LinesArea rows={3} value={c.bullets} onChange={(bullets) => onContent({ bullets })} />
        </Field>
        <Field label="Câu hỏi in trên slide" count={[c.question.length, LIMITS.question]}>
          <textarea rows={2} className="input bg-white" value={c.question} onChange={(e) => onContent({ question: e.target.value })} />
        </Field>
        {hasOptions && (
          <Field label={`Các lựa chọn (mỗi dòng một lựa chọn, 2–${LIMITS.options}) và đáp án đúng`}>
            <LinesArea rows={4} value={c.options}
              onChange={(options) => onContent({ options, correct_options: c.correct_options.filter((k) => k < options.length) })} />
            <div className="mt-2 flex flex-wrap gap-3 text-sm">
              {c.options.map((o, k) => (
                <label key={k} className="flex items-center gap-1.5 font-semibold">
                  <input type="checkbox" checked={c.correct_options.includes(k)}
                    onChange={(e) => onContent({
                      correct_options: e.target.checked
                        ? [...c.correct_options, k].sort((a, b) => a - b)
                        : c.correct_options.filter((x) => x !== k),
                    })} />
                  Đúng: {o.slice(0, 2)}
                </label>
              ))}
            </div>
          </Field>
        )}
        <Field label="Câu hỏi giáo viên hỏi nguyên văn">
          <textarea rows={3} className="input bg-white" value={s.teacher_question} onChange={(e) => onSlide({ teacher_question: e.target.value })} />
        </Field>
        <Field label="Đáp án dự kiến">
          <textarea rows={3} className="input bg-white" value={s.expected_answer} onChange={(e) => onSlide({ expected_answer: e.target.value })} />
        </Field>
        <Field label="Lời dẫn / chuyển ý">
          <textarea rows={3} className="input bg-white" value={s.teacher_script} onChange={(e) => onSlide({ teacher_script: e.target.value })} />
        </Field>
        <Field label="Tổ chức lớp">
          <textarea rows={2} className="input bg-white" value={s.class_organization} onChange={(e) => onSlide({ class_organization: e.target.value })} />
        </Field>
        <Field label="Gợi ý cho học sinh yếu">
          <textarea rows={2} className="input bg-white" value={s.support_weak} onChange={(e) => onSlide({ support_weak: e.target.value })} />
        </Field>
        <Field label="Thử thách cho học sinh khá">
          <textarea rows={2} className="input bg-white" value={s.challenge_strong} onChange={(e) => onSlide({ challenge_strong: e.target.value })} />
        </Field>
        <Field label="Nguồn ý (mỗi dòng một nguồn: “Trang N: …” hoặc “Mở rộng: …”)">
          <LinesArea rows={2} value={s.source_refs} onChange={(source_refs) => onSlide({ source_refs })} />
        </Field>
      </div>
    </details>
  );
}

function Field({ label, count, children }: { label: string; count?: [number, number]; children: React.ReactNode }) {
  return (
    <label className="mt-4 block first:mt-0">
      <span className="mb-1.5 flex justify-between gap-2 text-sm font-bold">
        <span>{label}</span>
        {count && <span className={count[0] > count[1] ? "text-red-700" : "font-normal text-emerald-900/50"}>{count[0]}/{count[1]}</span>}
      </span>
      {children}
    </label>
  );
}

function ListField({ label, value, onChange }: { label: string; value: string[]; onChange: (v: string[]) => void }) {
  return <Field label={label}><LinesArea rows={4} value={value} onChange={onChange} /></Field>;
}

/** Ô “mỗi dòng một mục”: giữ chữ thô khi gõ để Enter tạo dòng mới không bị nuốt. */
function LinesArea({ value, onChange, rows }: { value: string[]; onChange: (v: string[]) => void; rows: number }) {
  const [raw, setRaw] = useState(value.join("\n"));
  const joined = value.join("\n");
  useEffect(() => {
    setRaw((r) => (lines(r).join("\n") === joined ? r : joined)); // chỉ đồng bộ khi dữ liệu đổi từ ngoài
  }, [joined]);
  return (
    <textarea rows={rows} className="input bg-white" value={raw}
      onChange={(e) => { setRaw(e.target.value); onChange(lines(e.target.value)); }} />
  );
}

/** Nhạc nền nhẹ bằng WebAudio, mặc định tắt, không cần file nhạc. */
function MusicButton({ on, setOn }: { on: boolean; setOn: (v: boolean) => void }) {
  const ctxRef = useRef<AudioContext | null>(null);
  const timerRef = useRef<number | null>(null);

  const stop = useCallback(() => {
    if (timerRef.current) window.clearInterval(timerRef.current);
    timerRef.current = null;
    ctxRef.current?.close().catch(() => undefined);
    ctxRef.current = null;
  }, []);

  useEffect(() => () => stop(), [stop]);

  const toggle = () => {
    if (on) { stop(); setOn(false); return; }
    const ctx = new AudioContext();
    ctxRef.current = ctx;
    const gain = ctx.createGain();
    gain.gain.value = 0.045;
    gain.connect(ctx.destination);
    const notes = [523.25, 587.33, 659.25, 783.99, 659.25, 587.33, 523.25, 440];
    let i = 0;
    const play = () => {
      const osc = ctx.createOscillator();
      osc.type = "sine";
      osc.frequency.value = notes[i % notes.length];
      osc.connect(gain);
      osc.start();
      osc.stop(ctx.currentTime + 0.55);
      i += 1;
    };
    play();
    timerRef.current = window.setInterval(play, 620);
    setOn(true);
  };

  return (
    <button onClick={toggle} className="rounded-full bg-white px-4 py-2 text-sm font-bold shadow-sm">
      {on ? "Tắt nhạc nền" : "Bật nhạc nền"}
    </button>
  );
}
