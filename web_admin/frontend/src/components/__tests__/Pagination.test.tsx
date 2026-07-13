import { describe, it, expect, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { Pagination } from '../Pagination';

describe('Pagination', () => {
  it('hides when total fits one page and no page-size control', () => {
    const { container } = render(
      <Pagination total={20} offset={0} limit={50} onChange={vi.fn()} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it('shows page-size select when onLimitChange is provided', () => {
    const onLimitChange = vi.fn();
    render(
      <Pagination
        total={20}
        offset={0}
        limit={50}
        onChange={vi.fn()}
        onLimitChange={onLimitChange}
      />,
    );

    expect(screen.getByLabelText('每页条数')).toBeInTheDocument();
    expect(screen.getByText('第 1 / 1 页（共 20 条）')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('每页条数'), { target: { value: '20' } });
    expect(onLimitChange).toHaveBeenCalledWith(20);
  });

  it('navigates pages via next button', () => {
    const onChange = vi.fn();
    render(
      <Pagination total={120} offset={0} limit={50} onChange={onChange} />,
    );

    fireEvent.click(screen.getByLabelText('下一页'));
    expect(onChange).toHaveBeenCalledWith(50);
  });
});
