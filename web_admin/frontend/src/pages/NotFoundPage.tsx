import { Link } from 'react-router-dom';

export function NotFoundPage() {
  return (
    <div className="page not-found-page">
      <h1>404</h1>
      <p>页面不存在。</p>
      <Link to="/dashboard" className="link">返回 Dashboard</Link>
    </div>
  );
}
