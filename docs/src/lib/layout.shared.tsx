import type { BaseLayoutProps } from 'fumadocs-ui/layouts/shared';
import { NarthexMark } from '@/components/brand';

export function baseOptions(): BaseLayoutProps {
  return {
    nav: {
      title: (
        <span className="docs-brand">
          <NarthexMark />
          <span>narthex</span>
          <span className="docs-brand-muted">/ docs</span>
        </span>
      ),
      url: '/',
    },
  };
}
