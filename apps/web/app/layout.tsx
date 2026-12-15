import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Bài giảng cấp 1 từ trang sách",
  description: "Chụp trang sách, duyệt dàn ý tiết 35 phút, xuất slide PowerPoint kèm ghi chú giáo viên.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi">
      <body>{children}</body>
    </html>
  );
}
