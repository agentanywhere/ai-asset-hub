import type { Metadata } from 'next';
import './globals.css';
import './tailwind.css';
import { Toaster } from '@/components/ui/sonner';
import { THEME_BOOTSTRAP_SCRIPT } from '@/lib/theme';

export const metadata: Metadata = {
  title: 'AI Asset Hub',
  description: 'Central platform to store, catalog, govern and discover AI assets (models, datasets, prompts, applications, tools, artifacts).',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Blocking: apply stored dark class before first paint to avoid FOUC / mismatch. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOTSTRAP_SCRIPT }} />
      </head>
      <body>
        {children}
        <Toaster />
      </body>
    </html>
  );
}
