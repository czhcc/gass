import { afterEach, expect, it } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/vue';
import EventDetails from './components/EventDetails.vue';
import EntityDetails from './components/EntityDetails.vue';
import ObjectiveContractView from './components/ObjectiveContractView.vue';
import type { RunEvent } from './types';

afterEach(cleanup);

it('identifies the entity selected in the current or historical object view', async () => {
  const entity = { id: 'fixture-d', type: 'DEVICE', name: '备用设备 D', properties: {} };
  const { rerender } = render(EntityDetails, { props: { entity, lang: 'zh' } });
  expect(screen.getByRole('heading', { name: entity.name }).getAttribute('data-testid')).toBe('object-name');
  await rerender({ entity: { ...entity, name: '历史设备 D' }, live: false });
  expect(screen.getByRole('heading', { name: '历史设备 D' })).toBeTruthy();
  expect(screen.queryByRole('heading', { name: entity.name })).toBeNull();
});

it('keeps the frozen contract status separately readable from the explanation', () => {
  render(ObjectiveContractView, { props: { lang: 'en', frozen: true, contract: {
    resolution: 'CONFLICT', scope: 'EXTERNAL_GRAPH', parserVersion: 3, reason: 'Expansion is disabled',
  } } });
  const status = screen.getByTestId('proof-resolution');
  expect(status.textContent?.trim()).toBe('CONFLICT');
  expect(within(screen.getByRole('region', { name: 'Frozen objective contract' }))
    .getByText('Expansion is disabled').hidden).toBe(false);
  expect(status.textContent).not.toContain('Expansion is disabled');
});

it('shows only the matching frozen revision name for the selected event', async () => {
  const event: RunEvent = { runId: 'parent', sequence: 3, eventType: 'RULE_ACTION_SCHEDULED',
    simulationTime: 1, agentId: null, payload: { ruleId: 'rule-1', ruleRevision: 2, ruleName: 'unverified payload' } };
  const frozenRules = [{ id: 'rule-1', revision: 1, name: 'Old revision' },
    { id: 'rule-1', revision: 2, name: 'Frozen revision' }];
  const { rerender } = render(EventDetails, { props: { lang: 'en', context: { events: [event] }, event, frozenRules } });
  expect(screen.getByTestId('workflow-label').textContent?.trim()).toBe('Frozen revision');
  expect(screen.getByText('rule-1 @2')).toBeTruthy();
  expect(screen.queryByText('Old revision')).toBeNull();
  await rerender({ frozenRules: [frozenRules[0]] });
  expect(screen.queryByTestId('workflow-label')).toBeNull();
  expect(screen.getByText('rule-1 @2')).toBeTruthy();
});
