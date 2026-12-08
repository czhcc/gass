import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/vue';
import BusinessEvaluationPanel from './components/BusinessEvaluationPanel.vue';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('shows the frozen objective and an unknown value separately from the existing engine result', async () => {
  const fetcher = vi.fn(async () => ({ ok: true, json: async () => ({
    status: 'EVIDENCE_INSUFFICIENT', tick: 3, version: 6, sequence: 42, coverageRevision: 2,
    legacyOutcome: 'NO_CONDITIONS',
    contract: { revision: 2, objective: 'Will the process recover?', mode: 'COMPARE', schemes: ['Baseline', 'Backup'], tick: 3, scope: 'SELECTED_OBJECTS', subjectIds: ['c'], definitions: [], criteria: [] },
    subjects: [{ id: 'c', name: 'Production process' }],
    values: [{ metricId: 'recovered', name: 'Recovered process', status: 'UNKNOWN', unit: 'objects', missing: 1 },
      { metricId: 'balance', name: 'Bank balance', group: 'USD', value: '5000', status: 'VALUE', unit: 'MINOR', missing: 0 }],
  }) }));
  vi.stubGlobal('fetch', fetcher);
  render(BusinessEvaluationPanel, { props: { lang: 'en', runId: 'child', sequence: 42, version: 6 } });
  expect(await screen.findByText('Will the process recover?')).toBeTruthy();
  expect(screen.getByText('Production process')).toBeTruthy();
  expect(screen.getByText('Unknown')).toBeTruthy();
  expect(screen.getByText('5000 minor currency units')).toBeTruthy();
  expect(screen.getByText('No engine conditions')).toBeTruthy();
  expect(fetcher).toHaveBeenCalledWith('/api/runs/child/business-evaluation?sequence=42&version=6', expect.anything());
});
