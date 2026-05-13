import { useAuth } from '../auth/AuthProvider';

export function DashboardPage() {
  const { user } = useAuth();

  return (
    <div className="page dashboard-page">
      <h1>Dashboard</h1>
      <p>欢迎回来，{user?.username}。</p>
      <div className="dashboard-cards">
        <div className="card">
          <h3>监控状态</h3>
          <p className="card__placeholder">加载中...</p>
        </div>
        <div className="card">
          <h3>今日命中</h3>
          <p className="card__placeholder">--</p>
        </div>
        <div className="card">
          <h3>活跃规则</h3>
          <p className="card__placeholder">--</p>
        </div>
      </div>
    </div>
  );
}
