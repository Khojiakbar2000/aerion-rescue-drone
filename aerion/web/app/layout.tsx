import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: "AERION | Search & Rescue Vision Console",
  description: "Standalone computer vision search and rescue drone mission console.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
