import { notFound } from 'next/navigation';
import { createRelativeLink } from 'fumadocs-ui/mdx';
import {
  BookOpen,
  Bot,
  Braces,
  Compass,
  Download,
  Lightbulb,
  SlidersHorizontal,
  Terminal,
  Wrench,
} from 'lucide-react';
import {
  DocsBody,
  DocsDescription,
  DocsPage,
  DocsTitle,
} from 'fumadocs-ui/layouts/docs/page';
import { getMDXComponents } from '@/components/mdx';
import { source } from '@/lib/source';

type Props = { params: Promise<{ slug?: string[] }> };

function hasAuthoredTitle(slug: string[] | undefined): boolean {
  const path = slug?.join('/');
  return path === 'tutorials/ten-minute-cli' || path === 'reference/api-reference';
}

function pageIcon(slug: string[] | undefined) {
  const path = slug?.join('/') ?? '';
  if (path === 'tutorials/ten-minute-cli') return Terminal;
  if (path === 'how-to/install') return Download;
  if (path === 'how-to/expose-mcp') return Bot;
  if (path === 'explanation/declarations') return Braces;
  if (path === 'explanation/inputs') return SlidersHorizontal;
  if (path === 'explanation/scope') return Compass;
  if (path === 'reference/toolchain') return Wrench;
  if (path.startsWith('reference/python-api/')) return Braces;
  if (path.startsWith('reference/')) return BookOpen;
  if (path.startsWith('tutorials/')) return Terminal;
  if (path.startsWith('how-to/')) return Wrench;
  if (path.startsWith('explanation/')) return Lightbulb;
  return BookOpen;
}

export default async function Page({ params }: Props) {
  const slug = (await params).slug;
  const page = source.getPage(slug);
  if (!page) notFound();

  const MDX = page.data.body;
  const { toc } = await page.data.load();
  const isToolchainPage = slug?.join('/') === 'reference/toolchain';
  const Icon = pageIcon(slug);
  const components = getMDXComponents({
    a: createRelativeLink(source, page),
    ...(hasAuthoredTitle(slug) ? { h1: () => null } : {}),
  });

  return (
    <DocsPage toc={toc} full={page.data.full}>
      <DocsTitle>
        <span className="docs-title-icon" aria-hidden="true">
          <Icon strokeWidth={1.8} />
        </span>
        {isToolchainPage ? (
          <>The <code className="font-mono text-[0.9em]">narthex</code> toolchain</>
        ) : page.data.title}
      </DocsTitle>
      {page.data.description ? <DocsDescription>{page.data.description}</DocsDescription> : null}
      <DocsBody className="dark:prose-invert">
        <MDX components={components} />
      </DocsBody>
    </DocsPage>
  );
}

export function generateStaticParams() {
  return source.generateParams();
}

export async function generateMetadata({ params }: Props) {
  const page = source.getPage((await params).slug);
  if (!page) notFound();
  return { title: page.data.title, description: page.data.description };
}
