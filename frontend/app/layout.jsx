import "./globals.css";

export const metadata = {
  title: "OpsLens | Industrial Root Cause Analysis",
  description:
    "Multi-agent root cause analysis for industrial equipment, with a deterministic safety gateway and full audit trail.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans">{children}</body>
    </html>
  );
}
