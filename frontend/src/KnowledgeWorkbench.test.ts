import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/vue';
import KnowledgeWorkbench from './components/KnowledgeWorkbench.vue';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('requires a real server preview and explicit approval and disables approval after the graph version changes', async () => {
  const preview = { inputVersion: 2, coverageRevision: 7, mappingRevision: 1, conflicts: ['local_a'],
    batch: { sourceVersion: 'v1', coverage: { completeness: 'PARTIAL' },
      entities: [{ externalId: 'backup-D', name: '备用设备 D' }], relations: [] } };
  const fetcher = vi.fn(async (url: string, _options?: RequestInit) => ({
    ok: true, json: async () => url.endsWith('/settings') ? { sources: ['mock'], pending: ['candidate'], maxDepth: 2, maxEntities: 3 } : preview,
  }));
  vi.stubGlobal('fetch', fetcher);
  const view = render(KnowledgeWorkbench, { props: { runId: 'r', version: 2, coverageRevision: 7, lang: 'en' } });
  await fireEvent.click(await screen.findByRole('button', { name: 'Review candidate candidate' }));
  await screen.findByText(/local_a/);
  expect(screen.getByTestId('candidate-object-name').textContent).toBe('备用设备 D');
  const approve = screen.getByRole('button', { name: 'Approve import' }) as HTMLButtonElement;
  expect(approve.disabled).toBe(false);
  await view.rerender({ runId: 'r', version: 2, coverageRevision: 8, lang: 'en' });
  expect(approve.disabled).toBe(true);
  await view.rerender({ runId: 'r', version: 3, coverageRevision: 7, lang: 'en' });
  expect(approve.disabled).toBe(true);
  expect(fetcher.mock.calls.every(([, options]) => options?.method === 'GET')).toBe(true);
});
