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

it('lets a user save an investigation without naming a replacement or setting an evaluation', async () => {
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => ({ ok: true, json: async () => ({
    mode: 'ANALYSIS', kind: 'ALTERNATIVE_DISCOVERY', origin: 'DETERMINISTIC',
    subjects: [{ name: '设备 A', type: 'DEVICE' }], schemes: [], observations: [],
    issues: [JSON.parse(String(init.body)).clarification ? 'DISCOVERY_ONLY' : 'DISCOVERY_SUBJECT'], proofOnly: false,
  }) })));
  const pending = vi.fn();
  const investigate = vi.fn();
  render(BusinessObjectiveDraft, { props: { lang: 'zh', modelId: '',
    scenario: { worldId: 'w', objective: '故障发生时有没有别的办法？' }, onPending: pending, onInvestigate: investigate,
  } });
  await fireEvent.click(screen.getByRole('button', { name: '生成业务评价草案' }));
  expect(await screen.findByText('哪个对象发生了故障？只需补充它的名称。')).toBeTruthy();
  await fireEvent.update(screen.getByLabelText('补充业务信息'), '设备 A 故障。');
  await fireEvent.click(screen.getByRole('button', { name: '生成业务评价草案' }));
  expect(await screen.findByText('还不知道替代方案也可以先创建研判场景。')).toBeTruthy();
  expect(screen.queryByRole('button', { name: '确认业务草案' })).toBeNull();
  expect(screen.queryByLabelText('补充业务信息')).toBeNull();
  await fireEvent.click(screen.getByRole('button', { name: '按研判目标继续' }));
  expect(investigate).toHaveBeenCalledWith('设备 A 故障。');
  expect(pending).toHaveBeenLastCalledWith(false);
});
