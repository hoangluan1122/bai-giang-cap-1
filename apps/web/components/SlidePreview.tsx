"use client";

import { LAYOUT_LABELS, pageIndexFor, type LessonPlan, type SlideSpec, type Theme } from "@/lib/types";
import Owl, { POSE_BY_LAYOUT } from "./Owl";

/**
 * Xem trước slide 16:9. Bố cục riêng cho từng loại hoạt động, cùng tông màu
 * và cùng SlideSpec với bộ xuất PPTX ở backend.
 * Cỡ chữ dùng đơn vị cqw (theo bề ngang khung) để không tràn khi thu nhỏ.
 */
export default function SlidePreview({
  plan, slide, index, theme, showAnswer, pageImages,
}: {
  plan: LessonPlan;
  slide: SlideSpec;
  index: number;
  theme: Theme;
  showAnswer: boolean;
  pageImages: string[];
}) {
  const c = slide.slide_content;
  const total = plan.slides.length;
  const page = pageIndexFor(plan, index, pageImages.length);
  const img = page === null ? null : pageImages[page];

  return (
    <div
      className="relative aspect-video w-full overflow-hidden rounded-2xl shadow-lg select-none"
      style={{ background: theme.bg, color: theme.text, containerType: "inline-size" }}
    >
      {/* nền nhiều lớp */}
      <div className="absolute rounded-full" style={{ background: theme.sky, width: "22cqw", height: "22cqw", right: "-6cqw", top: "-9cqw" }} />
      <div className="absolute rounded-full bg-white/90" style={{ width: "13cqw", height: "3.4cqw", left: "8cqw", top: "3.2cqw" }} />
      <div className="absolute rounded-full bg-white/80" style={{ width: "10cqw", height: "2.8cqw", left: "42cqw", top: "2.2cqw" }} />
      <div className="absolute rounded-[50%]" style={{ background: theme.hill, width: "62cqw", height: "20cqw", left: "-14cqw", bottom: "-13cqw" }} />
      <div className="absolute rounded-[50%]" style={{ background: theme.hill2, width: "66cqw", height: "19cqw", right: "-16cqw", bottom: "-13.5cqw" }} />

      {/* nhãn hoạt động */}
      <div
        className="absolute font-bold text-white"
        style={{ background: theme.primary, left: "4cqw", top: "4.5cqw", padding: "0.7cqw 1.6cqw", borderRadius: "2cqw", fontSize: "1.7cqw" }}
      >
        {LAYOUT_LABELS[slide.layout]} · {slide.minutes} phút
      </div>

      {/* cú nhỏ góc trên phải — cùng vị trí với bản PPTX ở các bố cục kín chữ */}
      {(slide.layout === "practice" || slide.layout === "quiz" || slide.layout === "knowledge") && (
        <div className="absolute" style={{ right: "3.5cqw", top: "4.5cqw", width: "7.5cqw" }}>
          <Owl theme={theme} pose={POSE_BY_LAYOUT[slide.layout]} />
        </div>
      )}
      <div className="absolute inset-0" style={{ padding: "10cqw 5cqw 7cqw" }}>
        {slide.layout === "cover" ? (
          <div className="flex h-full">
            <div style={{ width: "68%" }}>
              <div className="font-bold" style={{ color: theme.primary, fontSize: "2.6cqw" }}>
                {c.headline || `${plan.subject} lớp ${plan.grade}`}
              </div>
              <div className="font-extrabold leading-tight" style={{ fontSize: "5.6cqw" }}>{slide.title}</div>
              <div style={{ color: theme.muted, fontSize: "2.2cqw", marginTop: "1.6cqw" }}>
                {c.bullets.map((b) => <div key={b}>{b}</div>)}
              </div>
              {c.question && (
                <div className="font-bold" style={{ background: theme.card, borderRadius: "1.6cqw", padding: "1.4cqw 1.8cqw", marginTop: "2.4cqw", fontSize: "2.1cqw" }}>
                  {c.question}
                </div>
              )}
            </div>
            <div className="self-center shrink-0" style={{ width: "23cqw" }}><Owl theme={theme} pose={POSE_BY_LAYOUT[slide.layout]} /></div>
          </div>
        ) : slide.layout === "objectives" || slide.layout === "summary" ? (
          <div>
            <Title text={slide.title} theme={theme} />
            <div className="flex" style={{ gap: "2.4cqw", marginTop: "2.6cqw" }}>
              {c.bullets.slice(0, 3).map((b, i) => (
                <div key={i} style={{ background: theme.card, borderRadius: "1.8cqw", padding: "2cqw", flex: 1, minHeight: "17cqw" }}>
                  <div className="flex items-center justify-center rounded-full font-extrabold text-white"
                    style={{ background: theme.accent, width: "4.6cqw", height: "4.6cqw", fontSize: "2.4cqw" }}>{i + 1}</div>
                  <div className="font-bold" style={{ fontSize: "2.3cqw", marginTop: "1.6cqw" }}>{b}</div>
                </div>
              ))}
            </div>
            {c.question && <div className="font-bold" style={{ color: theme.primary, fontSize: "2.2cqw", marginTop: "2.4cqw" }}>{c.question}</div>}
            <div className="absolute" style={{ right: "3cqw", bottom: "5cqw", width: "11cqw" }}><Owl theme={theme} pose={POSE_BY_LAYOUT[slide.layout]} /></div>
          </div>
        ) : slide.layout === "knowledge" ? (
          <div>
            <Title text={slide.title} theme={theme} />
            <div className="mx-auto flex items-center justify-center rounded-[50%] font-extrabold text-white text-center"
              style={{ background: theme.primary, width: "30cqw", height: "11cqw", fontSize: "2.5cqw", marginTop: "1.6cqw", padding: "0 3cqw" }}>
              {c.headline || slide.title}
            </div>
            <div className="flex" style={{ gap: "2.4cqw", marginTop: "3cqw" }}>
              {c.bullets.slice(0, 3).map((b, i) => (
                <div key={i} className="font-bold" style={{ background: theme.card, borderRadius: "1.8cqw", padding: "2cqw", flex: 1, fontSize: "2.2cqw", minHeight: "10cqw" }}>{b}</div>
              ))}
            </div>
          </div>
        ) : slide.layout === "practice" || slide.layout === "quiz" ? (
          <div>
            <Title text={slide.title} theme={theme} />
            <div className="font-bold" style={{ background: theme.card, borderRadius: "1.8cqw", padding: "1.8cqw 2.2cqw", fontSize: "2.7cqw", marginTop: "1.8cqw" }}>
              {c.question || c.headline}
            </div>
            <div className="grid grid-cols-2" style={{ gap: "1.8cqw", marginTop: "2cqw" }}>
              {c.options.map((opt, i) => {
                const correct = showAnswer && c.correct_options.includes(i);
                return (
                  <div key={i} className="font-semibold"
                    style={{
                      background: correct ? theme.primary : theme.card,
                      color: correct ? "#fff" : theme.text,
                      border: correct ? "none" : `0.35cqw solid ${theme.sky}`,
                      borderRadius: "1.6cqw", padding: "1.6cqw 2cqw", fontSize: "2.2cqw",
                    }}>
                    {opt}{correct ? " ✓" : ""}
                  </div>
                );
              })}
            </div>
          </div>
        ) : slide.layout === "homework" ? (
          <div className="flex" style={{ gap: "3cqw" }}>
            <div style={{ flex: 1 }}>
              <Title text={slide.title} theme={theme} />
              <div style={{ background: theme.card, borderRadius: "1.8cqw", padding: "2.2cqw", marginTop: "2cqw" }}>
                {c.bullets.map((b) => (
                  <div key={b} className="flex items-center" style={{ gap: "1.4cqw", marginBottom: "1.6cqw", fontSize: "2.4cqw" }}>
                    <span style={{ border: `0.35cqw solid ${theme.primary}`, borderRadius: "0.5cqw", width: "2.6cqw", height: "2.6cqw", flexShrink: 0 }} />
                    {b}
                  </div>
                ))}
              </div>
            </div>
            <div className="self-center shrink-0" style={{ width: "23cqw" }}><Owl theme={theme} pose={POSE_BY_LAYOUT[slide.layout]} /></div>
          </div>
        ) : (
          <div className="flex h-full" style={{ gap: "3cqw" }}>
            <div style={{ flex: 1 }}>
              <Title text={slide.title} theme={theme} />
              {c.headline && (
                <div className="font-bold" style={{ color: theme.primary, fontSize: "2.5cqw", marginTop: "0.8cqw" }}>{c.headline}</div>
              )}
              <div style={{ background: theme.card, borderRadius: "1.8cqw", padding: "2cqw 2.4cqw", marginTop: "1.8cqw" }}>
                {c.bullets.map((b) => (
                  <div key={b} style={{ fontSize: "2.3cqw", marginBottom: "1cqw" }}>•&nbsp; {b}</div>
                ))}
              </div>
              {c.question && (
                <div className="font-bold text-white" style={{ background: theme.accent, borderRadius: "1.6cqw", padding: "1.4cqw 2cqw", marginTop: "1.8cqw", fontSize: "2.1cqw" }}>
                  {c.question}
                </div>
              )}
            </div>
            {img ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={img} alt="Trang sách" className="self-start object-cover"
                style={{ width: "27cqw", height: "34cqw", borderRadius: "1.6cqw", border: `0.5cqw solid ${theme.card}` }} />
            ) : (
              <div className="self-center shrink-0" style={{ width: "23cqw" }}><Owl theme={theme} pose={POSE_BY_LAYOUT[slide.layout]} /></div>
            )}
          </div>
        )}
      </div>

      {/* tiến trình */}
      <div className="absolute flex items-center" style={{ left: "4cqw", right: "4cqw", bottom: "2.6cqw", gap: "1.6cqw" }}>
        <div className="flex-1 overflow-hidden rounded-full bg-white/80" style={{ height: "1.1cqw" }}>
          <div style={{ background: theme.accent, height: "100%", width: `${((index + 1) / total) * 100}%` }} />
        </div>
        <div className="font-bold" style={{ fontSize: "1.7cqw" }}>{index + 1} / {total}</div>
      </div>
    </div>
  );
}

function Title({ text, theme }: { text: string; theme: Theme }) {
  return <div className="font-extrabold leading-tight" style={{ fontSize: "4.2cqw", color: theme.text }}>{text}</div>;
}
