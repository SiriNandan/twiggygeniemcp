import type { Metadata } from "next";
import "./globals.css";
import ThemeProvider from "@/components/ThemeProvider";

export const metadata: Metadata = {
  title: "Twiggy Genie — Food That's Safe for You",
  description:
    "Tell the genie what you're craving, and it finds delicious Indian & global dishes tailored to your diet, allergens, and budget.",
};

const THEME_INIT_SCRIPT = `(function(){try{var s=localStorage.getItem("twiggy_theme");var p=(s==="light"||s==="dark"||s==="system")?s:"system";var r=p==="system"?(window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"):p;document.documentElement.dataset.theme=r;}catch(e){}})();`;

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen bg-cream font-sans text-ink antialiased selection:bg-turmeric/30 selection:text-ink">
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
