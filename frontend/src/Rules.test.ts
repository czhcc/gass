import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/vue';
import Rules from './components/Rules.vue';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('prepares a REQUEST_AGENT draft while server validation remains authoritative', async () => {
  const fetcher = vi.fn(async (_url: string, _options?: RequestInit) => ({ ok: true, status: 200, json: async () => [] }));
  vi.stubGlobal('fetch', fetcher);
  render(Rules, { props: { lang: 'en', worlds: [{ id: 'w', name: 'Example', domainCode: 'unit',
    version: 1, entityTypes: [], relationTypes: [], entities: [], relations: [] }] } });
  await fireEvent.update(screen.getByLabelText('World'), 'w');
  await fireEvent.update(screen.getByLabelText('Rule response'), 'REQUEST_AGENT');
  await fireEvent.update(screen.getByLabelText('Authorized Master ID'), 'master');
  await fireEvent.update(screen.getByLabelText('Reasoning objective'), 'Inspect A');
  await fireEvent.update(screen.getByLabelText('Object IDs'), 'A');
  await fireEvent.update(screen.getByLabelText('Delay in logical ticks'), '2');
  await fireEvent.click(screen.getByRole('button', { name: 'Validate' }));
  expect(fetcher.mock.calls.at(-1)?.[0]).toBe('/api/rules/validate');
  const rule = JSON.parse(String(fetcher.mock.calls.at(-1)?.[1]?.body));
  expect(rule.agentRequest).toMatchObject({ targetAgentId: 'master', objective: 'Inspect A', scopeIds: ['A'], delayTicks: 2 });
  expect(rule.actions).toEqual([]);
  expect(rule.grant.visibleEntityIds).toEqual(['A']);
});
