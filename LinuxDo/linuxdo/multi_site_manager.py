"""Multi-site management for forum monitoring."""

import os
import json
import time
from typing import Dict, List, Any, Optional
from dataclasses import asdict

import click

from .sites import BaseSite, LinuxDoSite, Zuanke8Site, XianbaoSite, Post
from . import storage
from .analyzer import analyze_titles
from .notifier import send_wechat_markdown
from .ai_reply_manager import AIReplyManager


class MultiSiteManager:
    """管理多个站点的监控."""
    
    def __init__(self):
        self.sites: Dict[str, BaseSite] = {}
        self.ai_reply_manager = None  # Lazy initialization
        self._load_site_configs()
        
    def _get_default_site_configs(self):
        """获取默认站点配置（内置默认值，不依赖环境变量）."""
        return {
            'linuxdo': {
                'enabled': False,
                'base_url': 'https://linux.do/',
                'ai_keywords': ['抽奖', '活动', '免费', '赠送'],
                'interest_prompt': '对技术讨论、开源项目、免费资源感兴趣',
                'ai_reply_enabled': False,
                'max_posts_per_run': 50
            },
            'zuanke8': {
                'enabled': False,
                'base_url': 'https://www.zuanke8.com/',
                'target_forums': ['forum-2-1.html'],
                'ai_keywords': [
                    '薅羊毛', '撸羊毛', '羊毛', '免费', '白嫖', '0元', '零元',
                    '免费领', '免费送', '免费获得', '免费体验', '试用',
                    '立减金', '立减', '满减', '减免', '优惠券', '券',
                    '红包', '现金券', '代金券', '抵扣券',
                    '返现', '返利', '返钱', '回血', '赚钱', '收益',
                    '提现', '到账', '奖励', '奖金',
                    '活动', '福利', '抽奖', '签到', '任务', '打卡',
                    '邀请', '推荐', '分享', '拉新',
                    '京东', '淘宝', '天猫', '拼多多', '美团', '饿了么',
                    '支付宝', '微信', '云闪付', '银联'
                ],
                'interest_prompt': '对薅羊毛线报、立减金活动、优惠券信息、返现活动、免费福利感兴趣',
                'ai_reply_enabled': False,
                'max_posts_per_run': 30,
                'cookie_file': './user_data/zuanke8_cookies.json',
                'login_check_url': 'home.php?mod=space',
                'request_delay_min': 2.0,
                'request_delay_max': 5.0,
                'selectors': {
                    'post_list': 'tbody[id^="normalthread_"]',
                    'title_link': 'a.s.xst',
                    'author': 'cite a',
                    'post_time': 'em span',
                    'post_id_pattern': r'thread-(\d+)'
                }
            },
            'xianbao': {
                'enabled': False,
                'base_url': 'http://www.hxm5.com/',
                'target_url': 'xianbao/5/',
                'ai_keywords': [
                    '江苏', '南京', '苏州', '无锡', '常州', '南通', '徐州',
                    '优惠', '立减', '满减', '红包', '免费', '福利',
                    '抽奖', '活动', '券', '代金券', '返现', '立减金'
                ],
                'interest_prompt': '如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元',
                'ai_reply_enabled': False,
                'max_posts_per_run': 30,
                'request_delay_min': 1.0,
                'request_delay_max': 3.0
            }
        }

    def _deep_merge_dicts(self, base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(base, dict):
            return override
        merged = dict(base)
        for k, v in (override or {}).items():
            if k in merged and isinstance(merged[k], dict) and isinstance(v, dict):
                merged[k] = self._deep_merge_dicts(merged[k], v)
            else:
                merged[k] = v
        return merged

    def _load_site_configs(self):
        """从配置文件加载站点配置（优先级：配置文件 > 默认值）."""
        # 获取默认配置
        default_configs = self._get_default_site_configs()

        # 从配置文件加载
        config_file = os.getenv('SITES_CONFIG_FILE', './data/sites_config.json')
        if os.path.exists(config_file):
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    file_configs = json.load(f)
                    # 深度合并配置
                    for site_name, config in file_configs.items():
                        if site_name in default_configs:
                            # 深度合并（保留默认配置中未被覆盖的字段）
                            default_configs[site_name] = self._deep_merge_dicts(default_configs[site_name], config)
                        else:
                            # 新站点配置
                            default_configs[site_name] = config
                click.echo(f"Loaded site configs from {config_file}")
            except Exception as e:
                click.echo(f"Error loading site configs from {config_file}: {e}")
                click.echo("Using default configurations")
        else:
            click.echo(f"Config file {config_file} not found, using default configurations")

        # 初始化站点实例
        for site_name, config in default_configs.items():
            if config.get('enabled', False):
                try:
                    if site_name == 'linuxdo':
                        self.sites[site_name] = LinuxDoSite(config)
                    elif site_name == 'zuanke8':
                        self.sites[site_name] = Zuanke8Site(config)
                    elif site_name == 'xianbao':
                        self.sites[site_name] = XianbaoSite(config)
                    else:
                        click.echo(f"Unknown site: {site_name}")
                except Exception as e:
                    click.echo(f"Error initializing site {site_name}: {e}")
    
    def run_all_sites(self) -> Dict[str, Any]:
        """运行所有启用站点的监控."""
        results = {}
        total_start_time = time.time()
        
        for site_name, site in self.sites.items():
            click.echo(f"Processing site: {site_name}")
            try:
                result = self._process_site(site)
                results[site_name] = result
                
                # 为赚客吧提供详细的处理报告
                if site_name == 'zuanke8':
                    self._print_zuanke8_summary(result)
                    
            except Exception as e:
                click.echo(f"Error processing site {site_name}: {e}")
                results[site_name] = {'error': str(e)}
        
        # 添加总体统计
        results['summary'] = {
            'total_processing_time': time.time() - total_start_time,
            'sites_processed': len(results),
            'total_new_posts': sum(r.get('new_posts', 0) for r in results.values() if isinstance(r, dict)),
            'total_notified_posts': sum(r.get('notified_posts', 0) for r in results.values() if isinstance(r, dict)),
            'sites_with_errors': len([r for r in results.values() if isinstance(r, dict) and r.get('errors')])
        }
                
        return results
    
    def _print_zuanke8_summary(self, result: Dict[str, Any]):
        """打印赚客吧处理摘要."""
        try:
            click.echo(f"\n=== 赚客吧监控摘要 ===")
            click.echo(f"登录状态: {'✓' if result.get('login_status') else '✗'}")
            click.echo(f"处理时间: {result.get('processing_time', 0):.2f}秒")
            click.echo(f"新帖子: {result.get('new_posts', 0)}")
            click.echo(f"分析帖子: {result.get('analyzed_posts', 0)}")
            click.echo(f"推送帖子: {result.get('notified_posts', 0)}")
            
            if 'categories' in result:
                click.echo(f"分类统计:")
                for category, count in result['categories'].items():
                    if count > 0:
                        click.echo(f"  {category}: {count}")
            
            if 'urgency_levels' in result:
                click.echo(f"紧急程度:")
                for level, count in result['urgency_levels'].items():
                    if count > 0:
                        click.echo(f"  {level}: {count}")
            
            if result.get('average_score', 0) > 0:
                click.echo(f"平均评分: {result['average_score']}")
            
            if result.get('forums_processed'):
                click.echo(f"处理板块: {', '.join(result['forums_processed'])}")
            
            if result.get('errors'):
                click.echo(f"错误: {len(result['errors'])}")
                for error in result['errors'][:3]:  # 只显示前3个错误
                    click.echo(f"  - {error}")
            
            click.echo("=" * 25)
            
        except Exception as e:
            click.echo(f"Error printing Zuanke8 summary: {e}")
    
    def _process_site(self, site: BaseSite) -> Dict[str, Any]:
        """处理单个站点."""
        result = {
            'site': site.site_name,
            'new_posts': 0,
            'analyzed_posts': 0,
            'notified_posts': 0,
            'ai_replies': 0,
            'errors': [],
            'login_status': False,
            'processing_time': 0
        }
        
        # 添加赚客吧特定的统计字段
        if site.site_name == 'zuanke8':
            result.update({
                'categories': {
                    '薅羊毛': 0,
                    '立减金': 0,
                    '优惠券': 0,
                    '返现': 0,
                    '红包': 0,
                    '抽奖': 0,
                    '其他': 0
                },
                'urgency_levels': {
                    '高': 0,
                    '中': 0,
                    '低': 0
                },
                'forums_processed': [],
                'average_score': 0.0
            })
        
        import time
        start_time = time.time()
        
        try:
            # 检查登录状态
            result['login_status'] = site.is_logged_in()
            
            # 1. 获取最新帖子
            max_posts = site.config.get('max_posts_per_run', 50)
            posts = site.get_latest_posts(max_posts)
            click.echo(f"Fetched {len(posts)} posts from {site.site_name}")
            
            # 记录赚客吧处理的板块信息
            if site.site_name == 'zuanke8':
                target_forums = site.config.get('target_forums', [])
                result['forums_processed'] = target_forums
            
            # 2. 过滤新帖子
            new_posts = []
            for post in posts:
                # 检查帖子是否已存在
                if not storage.check_post_exists(site.site_name, post.id):
                    # 保存新帖子到数据库
                    # 处理 topic_id: 可能是字符串或整数
                    topic_id = None
                    if isinstance(post.id, int):
                        topic_id = post.id
                    elif isinstance(post.id, str) and post.id.isdigit():
                        topic_id = int(post.id)

                    # 处理 author_user_id: 可能是字符串、整数或None
                    author_user_id = None
                    if isinstance(post.author_id, int):
                        author_user_id = post.author_id
                    elif isinstance(post.author_id, str) and post.author_id.isdigit():
                        author_user_id = int(post.author_id)

                    post_data = storage.Post(
                        topic_id=topic_id,
                        url=post.url,
                        title=post.title,
                        status='new',
                        site=site.site_name,  # 确保设置站点字段
                        author_user_id=author_user_id
                    )
                    storage.upsert_new_posts([post_data])
                    new_posts.append(post)
            
            result['new_posts'] = len(new_posts)
            
            if not new_posts:
                click.echo(f"No new posts found for {site.site_name}")
                result['processing_time'] = time.time() - start_time
                return result
            
            # 3. AI 分析
            analyzed_posts, analysis_results = self._analyze_posts_with_stats(new_posts, site)
            result['analyzed_posts'] = len(analyzed_posts)
            
            # 收集赚客吧特定的分析统计
            if site.site_name == 'zuanke8' and analysis_results:
                self._collect_zuanke8_stats(analysis_results, result)
            
            # 4. 发送通知
            notified_count = self._notify_posts(analyzed_posts, site)
            result['notified_posts'] = notified_count
            
            # 5. AI 自动回复 (如果启用)
            if site.config.get('ai_reply_enabled', False):
                ai_reply_count = self._handle_ai_replies(analyzed_posts, site)
                result['ai_replies'] = ai_reply_count
            
        except Exception as e:
            error_msg = f"Error processing {site.site_name}: {e}"
            click.echo(error_msg)
            result['errors'].append(error_msg)
        finally:
            result['processing_time'] = time.time() - start_time
            
        return result
    
    def _analyze_posts(self, posts: List[Post], site: BaseSite) -> List[Post]:
        """分析帖子相关性."""
        relevant_posts, _ = self._analyze_posts_with_stats(posts, site)
        return relevant_posts
    
    def _analyze_posts_with_stats(self, posts: List[Post], site: BaseSite) -> tuple[List[Post], List[Dict[str, Any]]]:
        """分析帖子相关性并返回详细统计信息."""
        if not posts:
            return [], []
            
        try:
            # 对于赚客吧，使用专门的批量分析方法
            if site.site_name == 'zuanke8' and hasattr(site, 'analyze_posts_batch'):
                analysis_results = site.analyze_posts_batch(posts)
            else:
                # 准备分析数据
                titles = [post.title for post in posts]
                interest_prompt = site.get_interest_prompt()
                
                # 批量分析
                analysis_results = analyze_titles(titles, interest_prompt)
            
            relevant_posts = []
            for post, analysis in zip(posts, analysis_results):
                is_relevant = analysis.get('is_relevant', analysis.get('relevant', False))
                if is_relevant:
                    # 不在这里更新状态，由 _notify_posts 统一处理
                    relevant_posts.append(post)
                else:
                    # 标记为已过滤
                    storage.update_status_by_url(post.url, 'filtered', site=site.site_name)
            
            return relevant_posts, analysis_results
            
        except Exception as e:
            # 当 AI 分析不可用（例如缺少 GOOGLE_API_KEY 或网络错误）时，回退到关键词匹配，避免整条链路无结果
            click.echo(f"Error analyzing posts, fallback to keyword filter: {e}")
            try:
                keywords = site.get_ai_keywords() if hasattr(site, 'get_ai_keywords') else []
                if not keywords:
                    return [], []

                relevant_posts: List[Post] = []
                analysis_results: List[Dict[str, Any]] = []
                lowered_keywords = [k.lower() for k in keywords]
                for post in posts:
                    title_l = (post.title or '').lower()
                    is_rel = any(k in title_l for k in lowered_keywords)
                    analysis_results.append({
                        'is_relevant': is_rel,
                        'score': 0.3 if is_rel else 0.0,
                        'reason': 'keyword_match' if is_rel else 'no_match'
                    })
                    if is_rel:
                        relevant_posts.append(post)
                    else:
                        # 与 AI 分析路径一致：未相关的标记为 filtered
                        storage.update_status_by_url(post.url, 'filtered', site=site.site_name)

                return relevant_posts, analysis_results
            except Exception:
                return [], []
    
    def _notify_posts(self, posts: List[Post], site: BaseSite) -> int:
        """发送帖子通知（汇总模式）."""
        if not posts:
            return 0
        
        from .notifier import send_summary_notification
        from .config import cfg
        
        # 标记所有帖子为已通知状态
        notified_count = 0
        for post in posts:
            try:
                storage.update_status_by_url(post.url, 'notified', site=site.site_name)
                notified_count += 1
            except Exception as e:
                click.echo(f"Error updating post status {post.url}: {e}")
        
        # 发送一条汇总通知（如果启用）
        if cfg.enable_summary_notification and notified_count > 0:
            try:
                send_summary_notification(
                    matched_count=notified_count,
                    filtered_count=0,
                    total_count=notified_count,
                    site_names=[site.site_name]
                )
            except Exception as e:
                click.echo(f"Error sending summary notification: {e}")
        
        return notified_count
    
    def _handle_ai_replies(self, posts: List[Post], site: BaseSite) -> int:
        """处理AI自动回复 (同步版本)."""
        try:
            # Lazy initialize AI reply manager
            if self.ai_reply_manager is None:
                self.ai_reply_manager = AIReplyManager()

            if not hasattr(self.ai_reply_manager, 'process_posts_for_site'):
                # 如果AI回复管理器不支持多站点，跳过
                return 0

            # 过滤包含关键词的帖子
            keywords = site.get_ai_keywords()
            lottery_posts = []

            for post in posts:
                if any(keyword in post.title for keyword in keywords):
                    lottery_posts.append(post)

            if not lottery_posts:
                return 0

            # 如果 AI reply manager 的方法是异步的，需要使用 asyncio.run()
            import asyncio
            import inspect

            process_method = getattr(self.ai_reply_manager, 'process_posts_for_site')
            if inspect.iscoroutinefunction(process_method):
                # 使用 asyncio.run() 在同步上下文中运行异步函数
                return asyncio.run(process_method(lottery_posts, site))
            else:
                # 直接调用同步方法
                return process_method(lottery_posts, site)

        except Exception as e:
            click.echo(f"Error handling AI replies: {e}")
            import traceback
            traceback.print_exc()
            return 0
    
    def get_site_status(self) -> Dict[str, Any]:
        """获取所有站点状态."""
        status = {}
        
        for site_name, site in self.sites.items():
            try:
                site_status = {
                    'enabled': True,
                    'logged_in': site.is_logged_in(),
                    'base_url': site.get_base_url(),
                    'ai_reply_enabled': site.config.get('ai_reply_enabled', False)
                }
                
                # 为赚客吧添加额外的状态信息
                if site_name == 'zuanke8':
                    site_status.update({
                        'target_forums': site.config.get('target_forums', []),
                        'max_posts_per_run': site.config.get('max_posts_per_run', 30),
                        'keywords_count': len(site.get_ai_keywords()),
                        'cookie_file': site.config.get('cookie_file', ''),
                        'request_delay': {
                            'min': site.config.get('request_delay_min', 2.0),
                            'max': site.config.get('request_delay_max', 5.0)
                        }
                    })
                    
                    # 检查Cookie文件是否存在
                    cookie_file = site.config.get('cookie_file', '')
                    if cookie_file:
                        import os
                        site_status['cookie_file_exists'] = os.path.exists(cookie_file)
                
                status[site_name] = site_status
                
            except Exception as e:
                status[site_name] = {
                    'enabled': True,
                    'error': str(e)
                }
        
        return status
    
    def _collect_zuanke8_stats(self, analysis_results: List[Dict[str, Any]], result: Dict[str, Any]):
        """收集赚客吧特定的统计信息."""
        if not analysis_results:
            return
            
        try:
            total_score = 0
            relevant_count = 0
            
            for analysis in analysis_results:
                # 统计分类
                category = analysis.get('category', '其他')
                if category in result['categories']:
                    result['categories'][category] += 1
                else:
                    result['categories']['其他'] += 1
                
                # 统计紧急程度
                urgency = analysis.get('urgency', '低')
                if urgency in result['urgency_levels']:
                    result['urgency_levels'][urgency] += 1
                else:
                    result['urgency_levels']['低'] += 1
                
                # 计算平均分数
                score = analysis.get('score', 0.0)
                if isinstance(score, (int, float)):
                    total_score += score
                    if analysis.get('is_relevant', False):
                        relevant_count += 1
            
            # 计算平均分数
            if analysis_results:
                result['average_score'] = round(total_score / len(analysis_results), 2)
            
            click.echo(f"Zuanke8 statistics: {relevant_count} relevant posts, "
                  f"avg score: {result['average_score']}, "
                  f"categories: {dict(result['categories'])}")
                  
        except Exception as e:
            click.echo(f"Error collecting Zuanke8 statistics: {e}")
    
    def get_zuanke8_report(self) -> Dict[str, Any]:
        """获取赚客吧专门的运行报告."""
        if 'zuanke8' not in self.sites:
            return {'error': 'Zuanke8 site not enabled'}
        
        try:
            site = self.sites['zuanke8']
            
            # 获取基本状态
            report = {
                'site_name': 'zuanke8',
                'enabled': True,
                'login_status': site.is_logged_in(),
                'base_url': site.get_base_url(),
                'config': {
                    'target_forums': site.config.get('target_forums', []),
                    'max_posts_per_run': site.config.get('max_posts_per_run', 30),
                    'ai_reply_enabled': site.config.get('ai_reply_enabled', False),
                    'keywords_count': len(site.get_ai_keywords())
                }
            }
            
            # 获取数据库统计
            try:
                # 使用现有的站点统计方法
                site_stats = storage.get_site_stats('zuanke8')
                report['database_stats'] = site_stats
                
            except Exception as e:
                report['database_stats'] = {'error': str(e)}
            
            return report
            
        except Exception as e:
            return {'error': f'Failed to generate Zuanke8 report: {e}'}
    
    def add_site(self, site_name: str, config: Dict[str, Any]) -> bool:
        """添加新站点并保存到配置文件.
        
        Args:
            site_name: 站点名称
            config: 站点配置字典
        
        Returns:
            bool: 是否添加成功
        """
        try:
            # 验证站点名称
            if not site_name or not isinstance(site_name, str):
                raise ValueError("Invalid site name")
            
            # 检查站点是否已存在
            if site_name in self.sites:
                raise ValueError(f"Site {site_name} already exists")
            
            # 获取配置文件路径
            config_file = os.getenv('SITES_CONFIG_FILE', './data/sites_config.json')
            
            # 读取现有配置
            if os.path.exists(config_file):
                with open(config_file, 'r', encoding='utf-8') as f:
                    file_configs = json.load(f)
            else:
                file_configs = {}
            
            # 检查配置文件中是否已存在
            if site_name in file_configs:
                raise ValueError(f"Site {site_name} already exists in configuration")
            
            # 添加新站点配置
            file_configs[site_name] = config
            
            # 保存配置文件
            os.makedirs(os.path.dirname(config_file) or '.', exist_ok=True)
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(file_configs, f, indent=2, ensure_ascii=False)
            
            # 如果站点已启用，尝试初始化站点实例
            if config.get('enabled', False):
                try:
                    if site_name == 'linuxdo':
                        self.sites[site_name] = LinuxDoSite(config)
                    elif site_name == 'zuanke8':
                        self.sites[site_name] = Zuanke8Site(config)
                    elif site_name == 'xianbao':
                        self.sites[site_name] = XianbaoSite(config)
                    else:
                        click.echo(f"Warning: Unknown site type for {site_name}, site class not initialized")
                except Exception as e:
                    click.echo(f"Warning: Failed to initialize site {site_name}: {e}")
            
            click.echo(f"Successfully added site: {site_name}")
            return True
            
        except Exception as e:
            click.echo(f"Error adding site {site_name}: {e}")
            return False
    
    def run_single_site(self, site_name: str) -> Dict[str, Any]:
        """运行单个站点的监控."""
        if site_name not in self.sites:
            return {'error': f'Site {site_name} not found or not enabled'}
        
        site = self.sites[site_name]
        click.echo(f"Processing single site: {site_name}")
        
        try:
            result = self._process_site(site)
            
            # 为赚客吧提供详细的处理报告
            if site_name == 'zuanke8':
                self._print_zuanke8_summary(result)
            
            return {site_name: result}
            
        except Exception as e:
            error_msg = f"Error processing site {site_name}: {e}"
            click.echo(error_msg)
            return {site_name: {'error': error_msg}}
    
    def remove_site(self, site_name: str, delete_from_config: bool = True) -> bool:
        """移除站点并可选地从配置文件中删除.
        
        Args:
            site_name: 站点名称
            delete_from_config: 是否从配置文件中删除（默认True）
        
        Returns:
            bool: 是否移除成功
        """
        try:
            # 从内存中移除
            if site_name in self.sites:
                del self.sites[site_name]
                click.echo(f"Removed site {site_name} from memory")
            
            # 从配置文件中删除
            if delete_from_config:
                config_file = os.getenv('SITES_CONFIG_FILE', './data/sites_config.json')
                
                if os.path.exists(config_file):
                    with open(config_file, 'r', encoding='utf-8') as f:
                        file_configs = json.load(f)
                    
                    if site_name in file_configs:
                        del file_configs[site_name]
                        
                        # 保存更新后的配置
                        with open(config_file, 'w', encoding='utf-8') as f:
                            json.dump(file_configs, f, indent=2, ensure_ascii=False)
                        
                        click.echo(f"Removed site {site_name} from configuration file")
            
            return True
            
        except Exception as e:
            click.echo(f"Error removing site {site_name}: {e}")
            return False

    # ===== 配置管理API（用于Web界面） =====

    def get_all_site_configs(self) -> Dict[str, Any]:
        """获取所有站点的配置（包括未启用的）."""
        config_file = os.getenv('SITES_CONFIG_FILE', './data/sites_config.json')

        # 获取默认配置作为基础
        all_configs = self._get_default_site_configs()

        # 如果配置文件存在，合并配置
        if os.path.exists(config_file):
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    file_configs = json.load(f)
                    for site_name, config in file_configs.items():
                        if site_name in all_configs:
                            all_configs[site_name] = self._deep_merge_dicts(all_configs[site_name], config)
                        else:
                            all_configs[site_name] = config
            except Exception as e:
                click.echo(f"Error reading config file: {e}")

        return all_configs

    def get_site_config(self, site_name: str) -> Optional[Dict[str, Any]]:
        """获取指定站点的配置."""
        all_configs = self.get_all_site_configs()
        return all_configs.get(site_name)

    def update_site_config(self, site_name: str, config_updates: Dict[str, Any]) -> bool:
        """更新指定站点的配置."""
        config_file = os.getenv('SITES_CONFIG_FILE', './data/sites_config.json')

        try:
            # 读取现有配置
            if os.path.exists(config_file):
                with open(config_file, 'r', encoding='utf-8') as f:
                    file_configs = json.load(f)
            else:
                file_configs = {}

            # 更新配置
            if site_name not in file_configs:
                file_configs[site_name] = {}

            file_configs[site_name].update(config_updates)

            # 写回文件
            os.makedirs(os.path.dirname(config_file) or '.', exist_ok=True)
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(file_configs, f, indent=2, ensure_ascii=False)

            click.echo(f"Updated config for site: {site_name}")
            return True

        except Exception as e:
            click.echo(f"Error updating site config: {e}")
            return False

    def save_all_site_configs(self, configs: Dict[str, Any]) -> bool:
        """保存所有站点配置."""
        config_file = os.getenv('SITES_CONFIG_FILE', './data/sites_config.json')

        try:
            os.makedirs(os.path.dirname(config_file) or '.', exist_ok=True)
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(configs, f, indent=2, ensure_ascii=False)

            click.echo(f"Saved all site configs to {config_file}")
            return True

        except Exception as e:
            click.echo(f"Error saving site configs: {e}")
            return False

    def reload_configs(self) -> bool:
        """重新加载配置（重新初始化站点）."""
        try:
            # 清除现有站点
            self.sites.clear()

            # 重新加载配置
            self._load_site_configs()

            click.echo("Reloaded site configurations")
            return True

        except Exception as e:
            click.echo(f"Error reloading configs: {e}")
            return False
