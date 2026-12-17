import { loader } from 'fumadocs-core/source';
import { pageSchema } from 'fumadocs-core/source/schema';
import { defineDocs } from 'fumadocs-mdx/macro';
import { fumeroPlugin } from '@/components/mdx/pdx-plugin';

const docs = defineDocs({
  dir: 'src/content/docs',
  docs: { schema: pageSchema.loose() },
});

export const source = loader({
  baseUrl: '/docs',
  plugins: [fumeroPlugin()],
  source: docs.toFumadocsSource(),
});
