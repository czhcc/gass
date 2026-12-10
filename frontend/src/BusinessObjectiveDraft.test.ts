import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/vue';
import BusinessObjectiveDraft from './components/BusinessObjectiveDraft.vue';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('uses the existing goal without soliciting internal configuration and localizes clarification', async () => {
  const fetcher = vi.fn(async () => ({ ok: true, json: async () => ({
    mode: 'COMPARE', origin: 'DETERMINISTIC', subjects: [], schemes: [], observations: [],
    issues: ['IMPACT_DEFINITION'], proofOnly: false,
  }) }));
  vi.stubGlobal('fetch', fetcher);
  render(BusinessObjectiveDraft, { props: { lang: 'zh', scenario: {
    name: '案例', worldId: 'w', objective: '控制哪一个传播节点，可以最大程度减少传播范围？',
  }, modelId: '' } });
  await fireEvent.click(screen.getByRole('button', { name: '生成业务评价草案' }));
  expect(await screen.findByText('请说明怎样算作受到传播影响，例如收到并转发，还是仅收到。')).toBeTruthy();
  expect(screen.queryByText('IMPACT_DEFINITION')).toBeNull();
  expect(screen.queryByRole('button', { name: '确认业务草案' })).toBeNull();
  expect(fetcher.mock.calls).toHaveLength(1);
});
