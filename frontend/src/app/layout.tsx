// Tata letak akar aplikasi (font, tema, dan penyedia global).
import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { GoogleOAuthProvider } from "@react-oauth/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Asisten WICIDA — STMIK Widya Cipta Dharma",
  description: "Chatbot asisten untuk menjawab pertanyaan mahasiswa terkait Penelitian Ilmiah , Kuliah Kerja Praktek, Skripsi dan Non Skripsi di STMIK Widya Cipta Dharma",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="id" className={`${inter.variable}`}>
      <body>
        <GoogleOAuthProvider clientId={process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || ""}>
          {children}
        </GoogleOAuthProvider>
      </body>
    </html>
  );
}
