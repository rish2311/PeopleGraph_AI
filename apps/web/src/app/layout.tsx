import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = { title: 'PeopleGraph AI', description: 'Free-first people discovery starter' };
export default function RootLayout({children}: Readonly<{children: React.ReactNode}>) {
  return <html lang="en"><body>{children}</body></html>;
}
