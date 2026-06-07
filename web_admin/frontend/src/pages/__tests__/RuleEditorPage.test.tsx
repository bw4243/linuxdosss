import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { RuleEditorPage } from '../RuleEditorPage';
import { api } from '../../api/client';

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: 'op', role: 'operator' }, loading: false }),
}));

const showToast = vi.fn();
vi.mock('../../components/Toast', () => ({
  useToast: () => ({ showToast }),
}));

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
      post: vi.fn(),
      patch: vi.fn(),
    },
  };
});

function renderNewRule() {
  return render(
    <MemoryRouter initialEntries={['/rules/new']} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/rules/new" element={<RuleEditorPage />} />
        <Route path="/rules" element={<div>rules list</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('RuleEditorPage validation', () => {
  beforeEach(() => {
    vi.mocked(api.post).mockReset();
    vi.mocked(api.patch).mockReset();
    showToast.mockReset();
  });

  it('does not submit when the rule name is empty', async () => {
    renderNewRule();

    await userEvent.click(screen.getByRole('button', { name: '保存' }));

    expect(await screen.findByText('规则名称不能为空')).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
  });

  it('requires an LLM prompt for llm_first mode', async () => {
    renderNewRule();

    await userEvent.type(screen.getByPlaceholderText('唯一规则名称'), 'llm-rule');
    await userEvent.selectOptions(screen.getByDisplayValue('keyword'), 'llm_first');
    await userEvent.click(screen.getByRole('button', { name: '保存' }));

    expect(await screen.findByText('llm_first 模式必须填写 LLM Prompt')).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
  });

  it('surfaces invalid regex before submit', async () => {
    renderNewRule();

    await userEvent.type(screen.getByPlaceholderText('唯一规则名称'), 'regex-rule');
    const regexInput = screen.getByPlaceholderText('输入正则，回车或逗号分隔');
    fireEvent.change(regexInput, { target: { value: '[' } });
    fireEvent.blur(regexInput);
    await userEvent.click(screen.getByRole('button', { name: '保存' }));

    expect(await screen.findByText(/正则表达式无效/)).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
  });

  it('defaults new keyword rules to threshold 1', async () => {
    renderNewRule();

    const threshold = await screen.findByLabelText(/阈值/i);

    expect(threshold).toHaveValue(1);
  });
});
