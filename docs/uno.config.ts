import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, presetTypography, presetWind4 } from 'unocss';

const require = createRequire(import.meta.url);
const docsRoot = dirname(fileURLToPath(import.meta.url));
const fumadocsRoot = dirname(require.resolve('fumadocs-ui/package.json'));
const patterns = [
  resolve(docsRoot, 'src/**/*.{ts,tsx,js,jsx,md,mdx,html}'),
  resolve(fumadocsRoot, 'dist/**/*.js'),
  resolve(fumadocsRoot, 'css/generated/{docs,shared}.css'),
];

// Fumadocs publishes Tailwind v4 class syntax. Normalize its spacing function
// and custom-property transition shorthand before UnoCSS parses the matchers.
const normalizeFumadocsMatcher = (matcher: string): string =>
  matcher
    .replace(/--spacing\(([^()]+)\)/g, 'calc(var(--spacing) * $1)')
    .replace(/--(fd-[\w-]+)_([\d.]+ms)/g, 'var(--$1)_$2')
    // Fumadocs 17.0.1's glass sidebar mask class has one extra closing parenthesis.
    .replace(
      '[mask-image:linear-gradient(to_bottom,transparent,white_16px,white_calc(100%-16px),transparent))]',
      '[mask-image:linear-gradient(to_bottom,transparent,white_16px,white_calc(100%-16px),transparent)]',
    );

const fdColors = {
  background: 'var(--color-fd-background)',
  foreground: 'var(--color-fd-foreground)',
  muted: 'var(--color-fd-muted)',
  'muted-foreground': 'var(--color-fd-muted-foreground)',
  popover: 'var(--color-fd-popover)',
  'popover-foreground': 'var(--color-fd-popover-foreground)',
  card: 'var(--color-fd-card)',
  'card-foreground': 'var(--color-fd-card-foreground)',
  border: 'var(--color-fd-border)',
  primary: 'var(--color-fd-primary)',
  'primary-foreground': 'var(--color-fd-primary-foreground)',
  secondary: 'var(--color-fd-secondary)',
  'secondary-foreground': 'var(--color-fd-secondary-foreground)',
  accent: 'var(--color-fd-accent)',
  'accent-foreground': 'var(--color-fd-accent-foreground)',
  ring: 'var(--color-fd-ring)',
  overlay: 'var(--color-fd-overlay)',
  info: 'var(--color-fd-info)',
  warning: 'var(--color-fd-warning)',
  error: 'var(--color-fd-error)',
  success: 'var(--color-fd-success)',
  idea: 'var(--color-fd-idea)',
  'diff-remove': 'var(--color-fd-diff-remove)',
  'diff-remove-symbol': 'var(--color-fd-diff-remove-symbol)',
  'diff-add': 'var(--color-fd-diff-add)',
  'diff-add-symbol': 'var(--color-fd-diff-add-symbol)',
};

export default defineConfig({
  presets: [
    presetWind4({ preflights: { reset: false } }),
    presetTypography(),
  ],
  theme: {
    colors: { fd: fdColors },
  },
  preprocess: [normalizeFumadocsMatcher],
  variants: [
    (matcher) => {
      if (!matcher.startsWith('layout:')) return matcher;
      return {
        matcher: matcher.slice('layout:'.length),
        selector: (selector) =>
          [
            '#nd-docs-layout:has(> SELECTOR)',
            '#nd-notebook-layout:has(> SELECTOR)',
            '#nd-home-layout:has(> SELECTOR)',
            '#nd-flux-layout:has(> SELECTOR)',
            '#fd-glass-layout:has(> SELECTOR)',
            '#fd-spacious-layout:has(> SELECTOR, > * > SELECTOR, > * > * > SELECTOR)',
          ]
            .map((layout) => layout.replaceAll('SELECTOR', selector))
            .join(', '),
      };
    },
  ],
  cli: {
    entry: {
      patterns,
      outFile: resolve(docsRoot, 'src/app/uno.generated.css'),
      splitCss: false,
    },
  },
});
