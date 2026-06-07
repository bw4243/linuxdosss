import '../styles/pagination.css';

interface PaginationProps {
  total: number;
  offset: number;
  limit: number;
  onChange: (newOffset: number) => void;
}

export function Pagination({ total, offset, limit, onChange }: PaginationProps) {
  const safeLimit = Math.max(1, limit);
  const totalPages = Math.max(1, Math.ceil(total / safeLimit));
  const currentPage = Math.min(totalPages, Math.floor(offset / safeLimit) + 1);

  const isFirst = currentPage <= 1;
  const isLast = currentPage >= totalPages;

  function goToPage(page: number) {
    const newOffset = (page - 1) * safeLimit;
    onChange(Math.max(0, Math.min(newOffset, (totalPages - 1) * safeLimit)));
  }

  if (total <= safeLimit) return null;

  return (
    <div className="pagination" role="navigation" aria-label="分页导航">
      <button
        className="pagination__btn"
        onClick={() => goToPage(1)}
        disabled={isFirst}
        aria-label="首页"
        title="首页"
      >
        «
      </button>
      <button
        className="pagination__btn"
        onClick={() => goToPage(currentPage - 1)}
        disabled={isFirst}
        aria-label="上一页"
        title="上一页"
      >
        ‹
      </button>

      <span className="pagination__info">
        第 {currentPage} / {totalPages} 页（共 {total} 条）
      </span>

      <button
        className="pagination__btn"
        onClick={() => goToPage(currentPage + 1)}
        disabled={isLast}
        aria-label="下一页"
        title="下一页"
      >
        ›
      </button>
      <button
        className="pagination__btn"
        onClick={() => goToPage(totalPages)}
        disabled={isLast}
        aria-label="末页"
        title="末页"
      >
        »
      </button>
    </div>
  );
}
