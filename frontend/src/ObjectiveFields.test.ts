import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/vue';
import ObjectiveFields from './components/ObjectiveFields.vue';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('previews the server contract using the current world without drafting conditions or persisting a scenario', async () => {
  const fetcher = vi.fn(async () => ({ ok: true, json: async () => ({
    resolution: 'CONFLICT', scope: 'EXTERNAL_GRAPH', completeness: 'DOMAIN',
    proof: 'EXTERNAL_COVERAGE', parserVersion: 3, timing: { observationTick: 0 },
    reason: 'Expansion is disabled',
  }) }));
  vi.stubGlobal('fetch', fetcher);
  render(ObjectiveFields, { props: { lang: 'en', worldId: 'w1', modelId: '', maxSteps: 3, busy: false,
    validRounds: true, objective: 'Compare all source records at T0', conditions: [], generating: false } });
  await fireEvent.click(screen.getByRole('button', { name: 'Preview objective contract' }));
  const panel = await screen.findByRole('region', { name: 'Objective contract preview' });
  expect(panel.textContent).toContain('CONFLICT');
  expect(panel.textContent).toContain('Expansion is disabled');
  expect(fetcher).toHaveBeenCalledWith('/api/scenario-objectives/preview', expect.objectContaining({
    method: 'POST', body: JSON.stringify({ worldId: 'w1', objective: 'Compare all source records at T0' }),
  }));
});
