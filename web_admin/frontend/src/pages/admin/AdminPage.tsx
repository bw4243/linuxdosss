import { Link } from 'react-router-dom';

interface AdminCard {
  title: string;
  description: string;
  path: string;
}

const cards: AdminCard[] = [
  { title: '系统设置', description: '管理系统配置项（DB/env/default）', path: '/admin/settings' },
  { title: '通知渠道', description: '配置推送渠道、启停与测试', path: '/admin/notifier' },
  { title: 'LLM 配置', description: 'AI 模型配置与用量指标', path: '/admin/llm' },
  { title: '审计日志', description: '查看操作审计记录', path: '/admin/audit' },
  { title: '自动调优', description: '规则参数自动优化建议', path: '/admin/autotune' },
  { title: '智能推荐', description: '系统优化推荐', path: '/admin/recommendations' },
  { title: '实验管理', description: 'A/B 实验创建与管理', path: '/admin/experiments' },
];

export function AdminPage() {
  return (
    <div className="page">
      <div className="page-header">
        <h1>系统管理</h1>
      </div>
      <div className="admin-card-grid">
        {cards.map((card) => (
          <Link key={card.path} to={card.path} className="admin-card">
            <h3 className="admin-card__title">{card.title}</h3>
            <p className="admin-card__desc">{card.description}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
