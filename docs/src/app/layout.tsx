import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import { RootProvider } from 'fumadocs-ui/provider/next';
import Search from '@/components/search';
import '@unocss/reset/tailwind-v4.css';
import './fumadocs.css';
import './global.css';
import './uno.generated.css';

export const metadata: Metadata = {
  title: { default: 'Narthex — the CLI framework', template: '%s · Narthex' },
  description: 'Build typed Python command-line tools from one source of truth.',
  icons: { icon: '/narthex-mark.svg' },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="flex min-h-screen flex-col">
        <RootProvider search={{ SearchDialog: Search }}>{children}</RootProvider>
      </body>
    </html>
  );
}
