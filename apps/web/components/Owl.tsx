import type { Layout, Theme } from "@/lib/types";

export type OwlPose = "wave" | "cheer" | "point" | "think";

export const POSE_BY_LAYOUT: Record<Layout, OwlPose> = {
  cover: "wave", warmup: "cheer", objectives: "point", observe: "think",
  explore: "point", knowledge: "point", practice: "think", discussion: "wave",
  apply: "think", quiz: "cheer", summary: "cheer", homework: "wave",
};

/** Linh vật cú SVG, tư thế đổi theo loại slide; màu theo tông đang chọn. */
export default function Owl({ theme, pose, className }: { theme: Theme; pose: OwlPose; className?: string }) {
  const wing = (side: "left" | "right") => {
    const raised =
      pose === "cheer" || (pose === "wave" && side === "right") || (pose === "point" && side === "right");
    const transform = raised
      ? side === "right" ? "rotate(-140 150 95)" : "rotate(140 50 95)"
      : pose === "think" && side === "right"
        ? "rotate(-55 150 95)"
        : undefined;
    return (
      <ellipse
        cx={side === "left" ? 42 : 158} cy={118} rx={20} ry={46}
        fill={theme.owlWing} transform={transform}
      />
    );
  };
  return (
    <svg viewBox="0 0 200 230" className={className} style={{ width: "100%", height: "auto" }} role="img" aria-label="Linh vật cú">
      {wing("left")}
      {wing("right")}
      <polygon points="38,34 58,2 76,30" fill={theme.owlBody} />
      <polygon points="124,30 142,2 162,34" fill={theme.owlBody} />
      <ellipse cx={100} cy={112} rx={64} ry={92} fill={theme.owlBody} />
      <ellipse cx={100} cy={152} rx={38} ry={44} fill={theme.owlBelly} />
      <circle cx={76} cy={82} r={21} fill="#fff" />
      <circle cx={124} cy={82} r={21} fill="#fff" />
      <circle cx={76} cy={84} r={9} fill="#222" />
      <circle cx={124} cy={84} r={9} fill="#222" />
      <circle cx={79} cy={80} r={3} fill="#fff" />
      <circle cx={127} cy={80} r={3} fill="#fff" />
      <polygon points="88,104 112,104 100,122" fill={theme.accent} />
      <ellipse cx={76} cy={208} rx={16} ry={7} fill={theme.accent} />
      <ellipse cx={124} cy={208} rx={16} ry={7} fill={theme.accent} />
    </svg>
  );
}
