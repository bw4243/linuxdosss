import argparse
import asyncio
import copy
import datetime
import logging
import os
import time
from pathlib import Path
from typing import Optional

import click
from filelock import FileLock

from .config import cfg
from .utils import setup_logging, now_iso
from .storage import Post, init_db, upsert_new_posts, fetch_new_posts, update_status, batch_update_status, fetch_posts_for_ai_reply
from .scraper import scrape_home_titles, login_interactive
from .analyzer import analyze_titles
from .notifier import send_wechat_markdown, send_wechat_alert, send_summary_notification
from .metrics import get_metrics_collector, health_check
from .structured_logging import (
    OperationContext, log_scraping_result, log_analysis_result,
    log_notification_result, log_database_operation, get_logger
)
from .similarity import load_historical_titles_from_db, filter_duplicate_titles
from .cookie_manager import CookieManager
from .time_checker import check_time_restriction, format_time_restriction_info
from .ai_reply_manager import AIReplyManager
from .multi_site_manager import MultiSiteManager


log = get_logger(__name__)


def _lottery_logger(message: str) -> None:
    click.echo(message)


def _apply_lottery_cli_overrides(profile: dict, args) -> dict:
    merged = copy.deepcopy(profile)
    run = merged.setdefault("run", {})
    reply = merged.setdefault("reply", {})
    browse = merged.setdefault("browse", {})
    wait = browse.setdefault("wait", {})
    network = merged.setdefault("network", {})
    state = merged.setdefault("state", {})

    if args.run_mode:
        run["mode"] = args.run_mode
    if args.topics is not None:
        run["topics"] = args.topics
    if args.time_minutes is not None:
        run["time_minutes"] = args.time_minutes
    if args.reply_mode:
        reply["mode"] = args.reply_mode
    if args.include_keyword:
        reply["include_keywords"] = list(args.include_keyword)
    if args.exclude_keyword:
        reply["exclude_keywords"] = list(args.exclude_keyword)
    if args.context_replies is not None:
        reply["context_replies"] = args.context_replies
    if args.min_existing_replies is not None:
        reply["min_existing_replies"] = args.min_existing_replies
    if args.max_per_run is not None:
        reply["max_per_run"] = args.max_per_run
    if args.recent_window is not None:
        browse["recent_window_days"] = args.recent_window
    if args.include_existing is not None:
        browse["include_existing"] = args.include_existing
    if args.wait_enabled is not None:
        wait["enabled"] = args.wait_enabled
    if args.wait_min is not None:
        wait["min_seconds"] = args.wait_min
    if args.wait_max is not None:
        wait["max_seconds"] = args.wait_max
    if args.proxy:
        network["proxy"] = args.proxy
    if args.category:
        merged["categories"] = list(args.category)
    if args.state_dir:
        state["dir"] = args.state_dir
    return merged


def handle_lottery_run(args) -> None:
    setup_logging()

    from .lottery_profile import LOTTERY_PROFILE_PATH, load_lottery_profile
    from .settings import build_lottery_settings_from_mapping, get_settings

    app_settings = get_settings()
    profile_path = Path(args.profile) if args.profile else LOTTERY_PROFILE_PATH
    profile_data = load_lottery_profile(profile_path)
    profile_data = _apply_lottery_cli_overrides(profile_data, args)
    lottery_settings = build_lottery_settings_from_mapping(
        profile_data,
        defaults=app_settings.lottery,
    )

    if not lottery_settings.categories:
        raise SystemExit("❌ lottery-run 至少需要一个监控板块（--category）")

    import importlib

    gui_runtime = importlib.import_module("linux_do_gui")
    runtime_cfg = gui_runtime.CFG.copy()
    runtime_cfg["like_rate"] = 0.0
    runtime_cfg["reply_rate"] = 1.0
    runtime_cfg["headless"] = bool(app_settings.scraper.headless)
    gui_runtime._apply_lottery_runtime_overrides(
        runtime_cfg,
        lottery_settings,
        log=_lottery_logger,
        headless=runtime_cfg["headless"],
        profile_dir=app_settings.gui.user_data_dir or None,
    )

    mode = lottery_settings.run_mode
    target_value = 0
    if mode == "topics":
        target_value = lottery_settings.topics
    elif mode == "time":
        target_value = lottery_settings.time_minutes

    categories = [
        {"n": category_path, "u": category_path, "e": True}
        for category_path in lottery_settings.categories
    ]
    bot = gui_runtime.Bot(
        runtime_cfg,
        categories,
        _lottery_logger,
        mode=mode,
        target_value=target_value,
        enable_like=False,
        enable_reply=True,
        enable_wait=lottery_settings.wait_enabled,
        browse_mode="quick",
        ai_mode_override=lottery_settings.reply_mode,
        lottery_mode=True,
    )
    bot.run_session()


async def run_once() -> int:
    """Run one monitoring cycle with comprehensive metrics collection."""
    setup_logging()
    init_db()

    # Check time restriction first
    is_allowed, time_message = check_time_restriction()
    if not is_allowed:
        log.info(f"Skipping run due to time restriction: {time_message}")
        click.echo(f"⏰ {time_message}")
        return 0  # Return success code, just skipped

    collector = get_metrics_collector()
    run_start_time = time.time()

    # Update system resources at start
    collector.update_system_resources()

    # Ensure lock directory exists
    os.makedirs(os.path.dirname(cfg.lock_file_path) or ".", exist_ok=True)
    lock = FileLock(cfg.lock_file_path)

    try:
        with lock:
            # Scraping phase with metrics
            with collector.time_operation('scraping'):
                titles_urls = await scrape_home_titles()
                collector.record_scrape_results(len(titles_urls) if titles_urls else 0)

                if not titles_urls:
                    # Mark API/scraping source as unhealthy, not database
                    collector.update_health_status('api', False)
                    send_wechat_alert("登录失效或抓取为空，请检查登录状态或选择器。")
                    collector.record_failed_run()
                    return 1

            # Database operations with metrics
            posts = []
            for item in titles_urls:
                if len(item) == 5:  # API返回：(title, url, topic_id, created_at, author_user_id)
                    title, url, topic_id, created_at, author_user_id = item
                    posts.append(Post(url=url, title=title, topic_id=topic_id, post_created_at=created_at, author_user_id=author_user_id))
                elif len(item) == 4:  # 兼容旧格式：(title, url, topic_id, created_at)
                    title, url, topic_id, created_at = item
                    posts.append(Post(url=url, title=title, topic_id=topic_id, post_created_at=created_at))
                else:  # HTML返回：(title, url)
                    title, url = item
                    posts.append(Post(url=url, title=title))
            
            inserted = upsert_new_posts(posts)
            collector.record_db_operation()
            log.info("new posts recorded", inserted=inserted)

            pending = fetch_new_posts(limit=cfg.max_new_items_per_run)
            collector.record_db_operation()

            if not pending:
                log.info("no new posts to analyze")
                collector.record_successful_run()
                collector.log_metrics_summary()
                return 0

            # Load historical titles for similarity detection
            load_historical_titles_from_db()

            # Filter similar titles before analysis
            ids, urls, titles = zip(*pending)
            original_count = len(titles)
            
            # Use configurable similarity threshold
            similarity_threshold = float(os.getenv('SIMILARITY_THRESHOLD', '0.8'))
            from .similarity import get_similarity_detector
            detector = get_similarity_detector(similarity_threshold)
            unique_titles = filter_duplicate_titles(list(titles))

            # Create mapping of unique titles back to their post data
            title_to_post = {}
            for (pid, url, title) in pending:
                if title in unique_titles:
                    title_to_post[title] = (pid, url, title)

            filtered_count = len(unique_titles)
            if filtered_count < original_count:
                log.info(f"Similarity filter: {original_count} -> {filtered_count} titles")

            if not unique_titles:
                log.info("All titles filtered as similar, marking as filtered")
                # Mark all as filtered
                status_updates = [(pid, "filtered") for pid, _, _ in pending]
                if status_updates:
                    batch_update_status(status_updates)
                    collector.record_db_operation()
                collector.record_processing_results(0, len(pending), 0)
                collector.record_successful_run()
                collector.log_metrics_summary()
                return 0

            # Analysis phase with metrics
            with collector.time_operation('analysis'):
                try:
                    results = analyze_titles(unique_titles)
                    collector.update_health_status('api', True)
                except Exception as e:
                    collector.update_health_status('api', False)
                    log.exception(f"Analysis failed: {e}")
                    collector.record_failed_run()
                    return 1

            # Optional: print analysis results to console for visibility
            if cfg.show_analysis_results:
                try:
                    click.echo("\n--- Analysis Results ---")
                    for title, res in zip(unique_titles, results):
                        post = title_to_post.get(title)
                        url = post[1] if post else None
                        is_rel = bool(res.get("is_relevant", False))
                        score = float(res.get("score", 0.0))
                        reason = str(res.get("reason", ""))
                        mark = "✓" if is_rel and score >= cfg.relevance_threshold else "·"
                        click.echo(f"{mark} [{score:.2f}] {title}")
                        if reason:
                            click.echo(f"    reason: {reason}")
                        if url:
                            click.echo(f"    url: {url}")
                    click.echo("")
                except Exception:
                    # Do not fail the run if console printing has issues
                    pass

            # Notification phase with metrics
            matched = 0
            filtered = 0
            errors = 0
            status_updates = []  # Batch status updates

            # Process results for unique titles only
            for title, res in zip(unique_titles, results):
                if title not in title_to_post:
                    log.warning(f"Title '{title}' not found in post mapping")
                    continue

                pid, url, _ = title_to_post[title]
                is_rel = bool(res.get("is_relevant", False))
                score = float(res.get("score", 0.0))
                reason = str(res.get("reason", ""))

                if is_rel and score >= cfg.relevance_threshold:
                    # Mark as notified, but don't send individual notification
                    # We'll send one summary notification at the end
                    status_updates.append((pid, "notified"))
                    matched += 1
                else:
                    # Use 'filtered' status for posts that don't meet criteria
                    status_updates.append((pid, "filtered"))
                    filtered += 1

            # Add filtered status for titles that were filtered out by similarity
            filtered_titles_set = set(unique_titles)
            for pid, url, title in pending:
                if title not in filtered_titles_set:
                    status_updates.append((pid, "filtered"))
                    filtered += 1

            # Batch update statuses for better performance
            if status_updates:
                updated_count = batch_update_status(status_updates)
                collector.record_db_operation()
                log.info(f"Updated {updated_count} post statuses in batch")

            # Send summary notification (one message per run)
            if cfg.enable_summary_notification and matched > 0:
                with collector.time_operation('notification'):
                    try:
                        ok = send_summary_notification(
                            matched_count=matched,
                            filtered_count=filtered,
                            total_count=len(pending),
                            site_names=["LinuxDo"]
                        )
                        if ok:
                            collector.update_health_status('webhook', True)
                            log.info(f"Summary notification sent: {matched} matched posts")
                        else:
                            collector.update_health_status('webhook', False)
                            log.warning("Summary notification failed")
                    except Exception as e:
                        collector.update_health_status('webhook', False)
                        log.exception(f"Summary notification failed: {e}")

            # Record processing results
            collector.record_processing_results(matched, filtered, errors)
            collector.record_successful_run()

            # AI Reply Processing Phase (after notifications)
            ai_replies_published = 0
            if cfg.ai_reply_enabled:
                # Validate AI reply configuration before processing
                from .config import validate_ai_reply_config
                ai_config_errors = validate_ai_reply_config(cfg)
                if ai_config_errors:
                    log.error(f"AI reply configuration errors: {'; '.join(ai_config_errors)}")
                    log.warning("Skipping AI reply processing due to configuration errors")
                else:
                    try:
                        with collector.time_operation('ai_reply'):
                            log.info("Starting AI reply processing for lottery posts")
                            
                            # Fetch posts that are candidates for AI reply
                            # These are posts with status='notified' and ai_reply_status=NULL
                            ai_reply_candidates = fetch_posts_for_ai_reply(limit=cfg.ai_reply_max_per_run)
                            
                            if ai_reply_candidates:
                                log.info(f"Found {len(ai_reply_candidates)} posts eligible for AI reply")
                                
                                # Initialize AI reply manager
                                ai_reply_manager = AIReplyManager()
                                
                                try:
                                    # Process the candidates for AI replies
                                    ai_replies_published = await ai_reply_manager.process_lottery_posts(ai_reply_candidates)
                                    
                                    # Record AI reply metrics
                                    collector.record_ai_reply_results(ai_replies_published)
                                    
                                    if ai_replies_published > 0:
                                        log.info(f"Successfully published {ai_replies_published} AI replies")
                                    else:
                                        log.info("No AI replies were published this run")
                                        
                                finally:
                                    # Clean up resources
                                    ai_reply_manager.close()
                            else:
                                log.debug("No posts eligible for AI reply processing")
                                
                    except Exception as e:
                        log.error(f"AI reply processing failed: {e}")
                        # Don't fail the entire run if AI reply processing fails
                        collector.update_health_status('ai_reply', False)
            else:
                log.debug("AI reply feature is disabled, skipping AI reply processing")

            # Log comprehensive metrics
            total_time = time.time() - run_start_time
            log.info("run completed", extra={
                "matched": matched,
                "filtered": filtered,
                "errors": errors,
                "total": len(pending),
                "ai_replies_published": ai_replies_published,
                "total_time": f"{total_time:.2f}s"
            })

            collector.log_metrics_summary()
            return 0

    except Exception as e:
        collector.record_failed_run()
        log.exception(f"Run failed with unexpected error: {e}")
        return 1


def run_multi_site() -> None:
    """Run multi-site monitoring."""
    setup_logging()
    init_db()
    
    # Ensure lock directory exists
    os.makedirs(os.path.dirname(cfg.lock_file_path) or ".", exist_ok=True)
    lock = FileLock(cfg.lock_file_path)
    
    try:
        with lock.acquire(timeout=5):
            click.echo("🚀 Starting multi-site monitoring...")
            
            manager = MultiSiteManager()
            results = manager.run_all_sites()
            
            # 显示结果摘要
            click.echo("\n=== Multi-Site Monitoring Results ===")
            # 优先使用 manager 返回的汇总信息，避免 KeyError 并确保一致
            summary = results.get('summary', {}) if isinstance(results, dict) else {}
            if summary:
                total_new = summary.get('total_new_posts', 0)
                total_notified = summary.get('total_notified_posts', 0)
                total_ai_replies = sum(
                    r.get('ai_replies', 0) for k, r in results.items() if k != 'summary' and isinstance(r, dict)
                )
            else:
                total_new = sum(r.get('new_posts', 0) for r in results.values() if isinstance(r, dict))
                total_notified = sum(r.get('notified_posts', 0) for r in results.values() if isinstance(r, dict))
                total_ai_replies = sum(r.get('ai_replies', 0) for r in results.values() if isinstance(r, dict))
            
            click.echo(f"Total new posts: {total_new}")
            click.echo(f"Total notifications sent: {total_notified}")
            click.echo(f"Total AI replies: {total_ai_replies}")
            
            # 显示各站点详情
            for site_name, result in results.items():
                # 跳过汇总条目
                if site_name == 'summary':
                    continue
                if not isinstance(result, dict):
                    continue
                if 'error' in result:
                    click.echo(f"❌ {site_name}: {result['error']}")
                else:
                    click.echo(f"✅ {site_name}: {result.get('new_posts', 0)} new, "
                          f"{result.get('notified_posts', 0)} notified, "
                          f"{result.get('ai_replies', 0)} AI replies")
            
    except Exception as e:
        log.error(f"Multi-site monitoring failed: {e}")
        click.echo(f"❌ Multi-site monitoring failed: {e}")


def run_single_site(site_name: str) -> None:
    """Run monitoring for a single site.
    
    Args:
        site_name: Name of the site to monitor (linuxdo, zuanke8)
    """
    setup_logging()
    init_db()
    
    # Ensure lock directory exists
    os.makedirs(os.path.dirname(cfg.lock_file_path) or ".", exist_ok=True)
    lock = FileLock(cfg.lock_file_path)
    
    try:
        with lock.acquire(timeout=5):
            click.echo(f"🚀 Starting {site_name} monitoring...")
            
            manager = MultiSiteManager()
            
            # Check if site is configured and enabled
            if site_name not in manager.sites:
                click.echo(f"❌ Site '{site_name}' is not configured or enabled")
                click.echo("Available sites:")
                for available_site in manager.sites.keys():
                    click.echo(f"  - {available_site}")
                return
            
            # Run monitoring for the specific site
            result = manager.run_single_site(site_name)
            
            # Display results
            click.echo(f"\n=== {site_name.upper()} Monitoring Results ===")
            
            # Extract the actual result from the returned dictionary
            site_result = result.get(site_name, {})
            
            if 'error' in site_result:
                click.echo(f"❌ Error: {site_result['error']}")
            else:
                click.echo(f"✅ New posts: {site_result.get('new_posts', 0)}")
                click.echo(f"✅ Notifications sent: {site_result.get('notified_posts', 0)}")
                click.echo(f"✅ AI replies: {site_result.get('ai_replies', 0)}")
                click.echo(f"📊 Analyzed posts: {site_result.get('analyzed_posts', 0)}")
                click.echo(f"📊 Processing time: {site_result.get('processing_time', 0):.2f}s")
                click.echo(f"🔐 Login status: {'✅ Valid' if site_result.get('login_status') else '❌ Invalid'}")
                
                # Show errors if any
                if site_result.get('errors'):
                    click.echo(f"⚠️  Errors: {len(site_result['errors'])}")
                    for error in site_result['errors'][:3]:  # Show first 3 errors
                        click.echo(f"  - {error}")
            
    except Exception as e:
        log.error(f"Single site monitoring failed: {e}")
        click.echo(f"❌ {site_name} monitoring failed: {e}")


def handle_sites_command(args) -> None:
    """Handle sites management commands."""
    if args.sites_cmd == "status":
        show_sites_status()
    elif args.sites_cmd == "run":
        site = getattr(args, 'site', None)
        if site:
            run_single_site(site)
        else:
            run_multi_site()
    elif args.sites_cmd == "list":
        list_configured_sites()
    else:
        click.echo("Available sites commands: status, run, list")


def show_sites_status() -> None:
    """Show status of all configured sites."""
    setup_logging()
    
    try:
        manager = MultiSiteManager()
        status = manager.get_site_status()
        
        click.echo("\n=== Sites Status ===")
        for site_name, site_status in status.items():
            if 'error' in site_status:
                click.echo(f"❌ {site_name}: Error - {site_status['error']}")
            else:
                login_status = "✅ Logged in" if site_status.get('logged_in', False) else "❌ Not logged in"
                ai_reply_status = "🤖 AI Reply enabled" if site_status.get('ai_reply_enabled', False) else "🚫 AI Reply disabled"
                click.echo(f"🌐 {site_name}:")
                click.echo(f"   URL: {site_status.get('base_url', 'N/A')}")
                click.echo(f"   Login: {login_status}")
                click.echo(f"   AI Reply: {ai_reply_status}")
                
    except Exception as e:
        click.echo(f"❌ Failed to get sites status: {e}")


def list_configured_sites() -> None:
    """List all configured sites."""
    setup_logging()
    
    try:
        manager = MultiSiteManager()
        
        click.echo("\n=== Configured Sites ===")
        if not manager.sites:
            click.echo("No sites configured or enabled.")
            return
            
        for site_name, site in manager.sites.items():
            config = site.config
            click.echo(f"📍 {site_name}:")
            click.echo(f"   Base URL: {site.get_base_url()}")
            click.echo(f"   AI Keywords: {', '.join(site.get_ai_keywords()[:5])}...")
            click.echo(f"   Max Posts: {config.get('max_posts_per_run', 'N/A')}")
            click.echo(f"   AI Reply: {'Enabled' if config.get('ai_reply_enabled', False) else 'Disabled'}")
            click.echo()
            
    except Exception as e:
        click.echo(f"❌ Failed to list sites: {e}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="linuxdo")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("run", help="Run one monitoring cycle")
    lottery_parser = sub.add_parser("lottery-run", help="Run lottery monitoring workflow")
    lottery_parser.add_argument(
        "--profile",
        default=str(Path("user_data") / "lottery_profile.json"),
        help="Path to lottery profile JSON (default: user_data/lottery_profile.json)",
    )
    lottery_parser.add_argument("--run-mode", choices=["endless", "topics", "time"])
    lottery_parser.add_argument("--topics", type=int)
    lottery_parser.add_argument("--time-minutes", type=int)
    lottery_parser.add_argument("--reply-mode", choices=["dry_run", "live"])
    lottery_parser.add_argument(
        "--include-keyword",
        action="append",
        help="Include title keyword. Repeat to provide multiple values.",
    )
    lottery_parser.add_argument(
        "--exclude-keyword",
        action="append",
        help="Exclude title keyword. Repeat to provide multiple values.",
    )
    lottery_parser.add_argument("--context-replies", type=int)
    lottery_parser.add_argument("--min-existing-replies", type=int)
    lottery_parser.add_argument("--max-per-run", type=int)
    lottery_parser.add_argument("--recent-window", type=float)
    lottery_include_group = lottery_parser.add_mutually_exclusive_group()
    lottery_include_group.add_argument(
        "--include-existing",
        dest="include_existing",
        action="store_true",
        help="Include existing posts in the recent window",
    )
    lottery_include_group.add_argument(
        "--only-new",
        dest="include_existing",
        action="store_false",
        help="Only process new posts after startup",
    )
    lottery_wait_group = lottery_parser.add_mutually_exclusive_group()
    lottery_wait_group.add_argument(
        "--enable-wait",
        dest="wait_enabled",
        action="store_true",
        help="Enable random wait between actions",
    )
    lottery_wait_group.add_argument(
        "--disable-wait",
        dest="wait_enabled",
        action="store_false",
        help="Disable random wait between actions",
    )
    lottery_parser.add_argument("--wait-min", type=float)
    lottery_parser.add_argument("--wait-max", type=float)
    lottery_parser.add_argument("--proxy")
    lottery_parser.add_argument(
        "--category",
        action="append",
        help="Category path such as /c/welfare/36. Repeat to override the profile list.",
    )
    lottery_parser.add_argument(
        "--state-dir",
        help="Directory for lottery monitor state files (ai_topic_history.json / lottery_monitor_state.json)",
    )
    lottery_parser.set_defaults(include_existing=None, wait_enabled=None)
    login_parser = sub.add_parser("login", help="Open a browser to login and persist session")
    login_parser.add_argument("--clear", action="store_true", help="Clear saved cookies before starting login flow")
    login_parser.add_argument("--open", action="store_true", help="Open login page in default browser")
    sub.add_parser("health", help="Show system health status and metrics")
    sub.add_parser("setup", help="Run interactive setup wizard")
    sub.add_parser("preflight", help="Run preflight checks before starting")

    # Metrics server command
    metrics_parser = sub.add_parser("metrics", help="Start Prometheus metrics server")
    metrics_parser.add_argument("--port", type=int, default=9090, help="Port for metrics server (default: 9090)")
    metrics_parser.add_argument("--host", default="0.0.0.0", help="Host for metrics server (default: 0.0.0.0)")

    # Web UI server command
    web_parser = sub.add_parser("web", help="Start web UI server with push notifications list")
    web_parser.add_argument("--port", type=int, default=None, help=f"Port for web server (default: {cfg.web_ui_port} from config)")
    web_parser.add_argument("--host", default="0.0.0.0", help="Host for web server (default: 0.0.0.0)")

    # Database management commands
    db_parser = sub.add_parser("db", help="Database management")
    db_sub = db_parser.add_subparsers(dest="db_cmd")
    db_sub.add_parser("analyze", help="Analyze database performance")
    db_sub.add_parser("optimize", help="Optimize database (VACUUM + ANALYZE)")
    db_cleanup_parser = db_sub.add_parser("cleanup", help="Clean up old posts")
    db_cleanup_parser.add_argument("--days", type=int, default=30, help="Delete posts older than N days (default: 30)")
    
    # Migration commands
    migrate_parser = sub.add_parser("migrate", help="Database migration management")
    migrate_sub = migrate_parser.add_subparsers(dest="migrate_cmd")
    migrate_sub.add_parser("run", help="Run pending migrations")
    migrate_sub.add_parser("status", help="Show migration status")
    migrate_sub.add_parser("version", help="Show current schema version")
    rollback_parser = migrate_sub.add_parser("rollback", help="Roll back a migration (default: last applied)")
    rollback_parser.add_argument("name", nargs="?", default=None, help="Migration filename (optional)")

    # Configuration validation command
    validate_parser = sub.add_parser("validate", help="Validate configuration")
    validate_parser.add_argument("--site", choices=["linuxdo", "zuanke8"], help="Validate configuration for specific site")
    
    # Cookie management commands
    cookie_parser = sub.add_parser("cookie", help="Manage login cookies")
    cookie_sub = cookie_parser.add_subparsers(dest="cookie_cmd")
    
    # Cookie status command
    status_parser = cookie_sub.add_parser("status", help="Show cookie status")
    status_parser.add_argument("--site", choices=["linuxdo", "zuanke8"], help="Show status for specific site")
    
    # Cookie clear command
    clear_parser = cookie_sub.add_parser("clear", help="Clear saved cookies")
    clear_parser.add_argument("--site", choices=["linuxdo", "zuanke8"], help="Clear cookies for specific site")
    
    # Cookie import command
    import_parser = cookie_sub.add_parser("import", help="Import cookies from browser")
    import_parser.add_argument("--site", choices=["linuxdo", "zuanke8"], help="Import cookies for specific site")
    
    # Cookie export command
    export_parser = cookie_sub.add_parser("export", help="Export cookies for browser")
    export_parser.add_argument("--site", choices=["linuxdo", "zuanke8"], help="Export cookies for specific site")

    # Cookie sync from local Chrome/Edge (reads cookies db via browser_cookie3)
    sync_parser = cookie_sub.add_parser("sync-local-chrome", help="Import cookies from local Chrome/Edge profile for linux.do")
    sync_parser.add_argument("--force-close", action="store_true", help="Automatically close Chrome before extraction")
    sync_parser.add_argument("--yes", "-y", action="store_true", help="Non-interactive mode: auto-confirm all prompts")

    # Cookie refresh via DevTools (CDP)
    refresh_parser = cookie_sub.add_parser("refresh", help="Refresh linux.do cookies via Chrome DevTools (CDP)")
    refresh_parser.add_argument("--force-close", action="store_true", help="Close Chrome then launch with remote debugging port for CDP")
    refresh_alias = cookie_sub.add_parser("refresh-clearance", help="Alias of 'refresh'")
    refresh_alias.add_argument("--force-close", action="store_true", help="Close Chrome then launch with remote debugging port for CDP")
    
    # Time management commands
    time_parser = sub.add_parser("time", help="Manage time restrictions")
    time_sub = time_parser.add_subparsers(dest="time_cmd")
    time_sub.add_parser("status", help="Show time restriction status")
    time_sub.add_parser("check", help="Check if current time is allowed")
    time_sub.add_parser("next", help="Show next allowed run time")
    
    # Multi-site management
    sites_parser = sub.add_parser("sites", help="Manage multiple sites")
    sites_sub = sites_parser.add_subparsers(dest="sites_cmd")
    sites_sub.add_parser("status", help="Show all sites status")
    
    # Sites run command with site-specific support
    run_parser = sites_sub.add_parser("run", help="Run monitoring for all enabled sites")
    run_parser.add_argument("--site", choices=["linuxdo", "zuanke8"], help="Run monitoring for specific site only")
    
    sites_sub.add_parser("list", help="List configured sites")
    args = parser.parse_args()

    if args.cmd == "login":
        clear = getattr(args, 'clear', False)
        open_browser = getattr(args, 'open', False)
        asyncio.run(login_interactive(clear=clear, open_browser=open_browser))
    elif args.cmd == "lottery-run":
        handle_lottery_run(args)
    elif args.cmd == "health":
        show_health_status()
    elif args.cmd == "setup":
        from .setup_wizard import run_setup_wizard
        run_setup_wizard()
    elif args.cmd == "preflight":
        from .preflight import run_preflight_checks
        passed, _ = run_preflight_checks(verbose=True)
        exit(0 if passed else 1)
    elif args.cmd == "metrics":
        from .prometheus_exporter import start_metrics_server
        port = getattr(args, 'port', 9090)
        host = getattr(args, 'host', '0.0.0.0')
        click.echo(f"Starting Prometheus metrics server on {host}:{port}")
        click.echo(f"Metrics endpoint: http://{host}:{port}/metrics")
        click.echo(f"Health endpoint: http://{host}:{port}/health")
        click.echo("Press Ctrl+C to stop...")
        start_metrics_server(port=port, host=host)
        try:
            # Keep the main thread alive
            import time
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            click.echo("\nShutting down metrics server...")
            from .prometheus_exporter import stop_metrics_server
            stop_metrics_server()
            click.echo("Metrics server stopped")
    elif args.cmd == "web":
        from .web_api import start_web_api_server
        port = args.port  # None if not specified, will use cfg.web_ui_port in start_web_api_server
        host = getattr(args, 'host', '0.0.0.0')
        actual_port = port if port is not None else cfg.web_ui_port
        click.echo(f"Starting Web UI server on {host}:{actual_port}")
        click.echo(f"Web interface: http://{host}:{actual_port}")
        click.echo(f"API endpoints: http://{host}:{actual_port}/api/*")
        click.echo("\nAvailable endpoints:")
        click.echo(f"  - GET  /api/notifications  - Get push notifications list")
        click.echo(f"  - GET  /api/stats           - Get statistics")
        click.echo(f"  - GET  /api/sites           - Get monitored sites")
        click.echo(f"  - GET  /api/health          - Health check")
        click.echo("\nPress Ctrl+C to stop...")
        start_web_api_server(port=port, host=host)
        try:
            # Keep the main thread alive
            import time
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            click.echo("\nShutting down web server...")
            from .web_api import stop_web_api_server
            stop_web_api_server()
            click.echo("Web server stopped")
    elif args.cmd == "validate":
        site = getattr(args, 'site', None)
        validate_configuration(site)
    elif args.cmd == "cookie":
        handle_cookie_command(args)
    elif args.cmd == "time":
        handle_time_command(args)
    elif args.cmd == "sites":
        handle_sites_command(args)
    elif args.cmd == "db":
        handle_db_command(args)
    elif args.cmd == "migrate":
        handle_migrate_command(args)
    else:
        # 检查是否启用了多站点模式
        if os.getenv('MULTI_SITE_ENABLED', 'false').lower() in {'1', 'true', 'yes'}:
            run_multi_site()
        else:
            asyncio.run(run_once())


def validate_configuration(site: Optional[str] = None) -> None:
    """Validate current configuration.
    
    Args:
        site: Optional site name to validate specific site configuration
    """
    setup_logging()
    
    try:
        if site:
            # Site-specific validation
            click.echo(f"\n=== {site.upper()} Configuration Validation ===")
            
            if site == "zuanke8":
                validate_zuanke8_configuration()
            elif site == "linuxdo":
                validate_linuxdo_configuration()
            else:
                click.echo(f"[ERROR] Unknown site: {site}")
                exit(1)
        else:
            # General configuration validation
            from .config_validator import validate_config
            result = validate_config()
            
            click.echo("\n=== Configuration Validation ===")
            
            if result['valid']:
                click.echo("[SUCCESS] Configuration is valid!")
            else:
                click.echo("[ERROR] Configuration validation failed!")
                click.echo("\nErrors:")
                for error in result['errors']:
                    click.echo(f"  • {error}")
            
            if result['warnings']:
                click.echo("\nWarnings:")
                for warning in result['warnings']:
                    click.echo(f"  [WARNING] {warning}")
            
            # Exit with error code if invalid
            if not result['valid']:
                exit(1)
                
    except Exception as e:
        click.echo(f"[ERROR] Validation failed: {e}")
        exit(1)


def validate_zuanke8_configuration() -> None:
    """Validate Zuanke8-specific configuration."""
    errors = []
    warnings = []
    
    # Check if Zuanke8 is enabled
    enabled = os.getenv('ZUANKE8_ENABLED', 'false').lower() in {'1', 'true', 'yes'}
    if not enabled:
        warnings.append("Zuanke8 monitoring is disabled (ZUANKE8_ENABLED=false)")
    
    # Check required environment variables
    required_vars = {
        'ZUANKE8_BASE_URL': os.getenv('ZUANKE8_BASE_URL', 'https://www.zuanke8.com/'),
        'ZUANKE8_TARGET_FORUM': os.getenv('ZUANKE8_TARGET_FORUM', 'forum-2-1.html')
    }
    
    for var_name, var_value in required_vars.items():
        if not var_value:
            errors.append(f"Missing required environment variable: {var_name}")
    
    # Check cookie file
    cookie_file = os.getenv('ZUANKE8_COOKIE_FILE', './user_data/.zuanke8_key')
    if not os.path.exists(cookie_file):
        warnings.append(f"Cookie file not found: {cookie_file}. Use 'cookie import --site zuanke8' to import cookies.")
    
    # Test network connectivity
    try:
        import requests
        base_url = os.getenv('ZUANKE8_BASE_URL', 'https://www.zuanke8.com/')
        response = requests.get(base_url, timeout=10)
        if response.status_code != 200:
            warnings.append(f"Zuanke8 website returned status code: {response.status_code}")
        else:
            click.echo("[SUCCESS] Network connectivity to Zuanke8 is working")
    except Exception as e:
        warnings.append(f"Failed to connect to Zuanke8: {e}")
    
    # Test cookie manager
    try:
        from .sites.zuanke8_cookie_manager import Zuanke8CookieManager
        config = {
            'base_url': os.getenv('ZUANKE8_BASE_URL', 'https://www.zuanke8.com/'),
            'cookie_file': cookie_file,
            'login_check_url': 'home.php?mod=space'
        }
        cookie_manager = Zuanke8CookieManager(config)
        cookies = cookie_manager.load_cookies()
        
        if cookies:
            click.echo(f"[SUCCESS] Found {len(cookies)} cookies for Zuanke8")
            
            # Test login status if cookies exist
            import requests
            session = requests.Session()
            for name, value in cookies.items():
                session.cookies.set(name, value, domain='.zuanke8.com')
            
            if cookie_manager.validate_login(session):
                click.echo("[SUCCESS] Login validation successful")
            else:
                warnings.append("Login validation failed. Cookies may be expired.")
        else:
            warnings.append("No cookies found for Zuanke8")
            
    except Exception as e:
        errors.append(f"Cookie manager test failed: {e}")
    
    # Display results
    if errors:
        click.echo("\nErrors:")
        for error in errors:
            click.echo(f"  [ERROR] {error}")
    
    if warnings:
        click.echo("\nWarnings:")
        for warning in warnings:
            click.echo(f"  [WARNING] {warning}")
    
    if not errors and not warnings:
        click.echo("[SUCCESS] Zuanke8 configuration is valid!")
    elif not errors:
        click.echo("[SUCCESS] Zuanke8 configuration is valid with warnings")
    else:
        click.echo("[ERROR] Zuanke8 configuration validation failed!")
        exit(1)


def validate_linuxdo_configuration() -> None:
    """Validate LinuxDo-specific configuration."""
    click.echo("[SUCCESS] LinuxDo configuration validation (using existing cookie manager)")
    
    try:
        from .cookie_manager import CookieManager
        cookie_manager = CookieManager()
        summary = cookie_manager.get_cookie_summary()
        
        click.echo(f"[SUCCESS] Found {summary['total_cookies']} cookies")
        click.echo(f"[SUCCESS] Has auth cookies: {'Yes' if summary['has_auth_cookies'] else 'No'}")
        
        if not summary['has_auth_cookies']:
            click.echo("[WARNING] No authentication cookies found. Use 'cookie import --site linuxdo' to import cookies.")
            
    except Exception as e:
        click.echo(f"[ERROR] LinuxDo configuration validation failed: {e}")
        exit(1)


def show_health_status() -> None:
    """Show comprehensive health status and metrics."""
    setup_logging()
    import datetime

    try:
        health_data = health_check()

        click.echo("\n=== LinuxDo Monitor Health Check ===")
        click.echo(f"Overall Status: {health_data['status'].upper()}")
        click.echo(f"Healthy: {'Yes' if health_data['healthy'] else 'No'}")

        click.echo("\n--- Component Status ---")
        for component, status in health_data['components'].items():
            status_text = "✓ Healthy" if status else "✗ Unhealthy"
            click.echo(f"{component.capitalize()}: {status_text}")

        click.echo("\n--- Performance ---")
        perf = health_data['performance']
        click.echo(f"Status: {perf['status'].capitalize()}")
        click.echo(f"Total Processing Time: {perf['total_time']:.2f}s")
        click.echo(f"Memory Usage: {perf['memory_mb']:.1f}MB")

        click.echo("\n--- Statistics ---")
        stats = health_data['statistics']
        click.echo(f"Matched Posts: {stats['matched_posts']}")
        click.echo(f"Filtered Posts: {stats['filtered_posts']}")
        click.echo(f"Errors: {stats['errors']}")
        click.echo(f"Consecutive Failures: {stats['consecutive_failures']}")
        
        # Show AI reply statistics if available
        if cfg.ai_reply_enabled:
            click.echo(f"AI Replies Published: {stats.get('ai_replies_published', 0)}")
            
            # Show additional AI reply stats from database
            try:
                from .storage import get_ai_reply_stats
                ai_stats = get_ai_reply_stats()
                click.echo(f"AI Reply Status - Replied: {ai_stats.get('replied', 0)}, "
                      f"Skipped: {ai_stats.get('skipped', 0)}, "
                      f"Failed: {ai_stats.get('failed', 0)}, "
                      f"Eligible: {ai_stats.get('eligible_for_ai_reply', 0)}")
            except Exception as e:
                log.debug(f"Failed to get AI reply stats: {e}")

        if health_data['last_successful_run']:
            last_run = datetime.datetime.fromtimestamp(health_data['last_successful_run'])
            click.echo(f"Last Successful Run: {last_run.strftime('%Y-%m-%d %H:%M:%S')}")

        if health_data['warnings']:
            click.echo("\n--- Warnings ---")
            for warning in health_data['warnings']:
                click.echo(f"⚠ {warning}")

        click.echo(f"\nTimestamp: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        # Show time restriction info
        click.echo(f"\n{format_time_restriction_info()}")

        # Exit with error code if unhealthy
        if not health_data['healthy']:
            exit(1)

    except Exception as e:
        click.echo(f"Health check failed: {e}")
        exit(1)


def handle_cookie_command(args) -> None:
    """Handle cookie management commands."""
    setup_logging()
    
    site = getattr(args, 'site', None)
    
    if site == "zuanke8":
        handle_zuanke8_cookie_command(args)
    elif site == "linuxdo" or site is None:
        handle_linuxdo_cookie_command(args)
    else:
        click.echo(f"[ERROR] Unknown site: {site}")


def handle_zuanke8_cookie_command(args) -> None:
    """Handle Zuanke8-specific cookie management commands."""
    try:
        from .sites.zuanke8_cookie_manager import Zuanke8CookieManager
        
        # Initialize Zuanke8 cookie manager with configuration
        config = {
            'base_url': os.getenv('ZUANKE8_BASE_URL', 'https://www.zuanke8.com/'),
            'cookie_file': os.getenv('ZUANKE8_COOKIE_FILE', './user_data/zuanke8_cookies.json'),
            'login_check_url': 'home.php?mod=space'
        }
        cookie_manager = Zuanke8CookieManager(config)
        
        if args.cookie_cmd == "status":
            summary = cookie_manager.get_cookie_summary()
            click.echo("\n=== Zuanke8 Cookie Status ===")
            click.echo(f"Total cookies: {summary['total_cookies']}")
            click.echo(f"Has auth cookies: {'Yes' if summary['has_auth_cookies'] else 'No'}")
            click.echo(f"Cookie file exists: {'Yes' if summary['file_exists'] else 'No'}")
            click.echo(f"Cookie file path: {summary['file_path']}")
            click.echo(f"Encrypted: {'Yes' if summary['encrypted'] else 'No'}")
            
            if summary['last_modified']:
                click.echo(f"Last modified: {summary['last_modified']}")
            
            if summary['cookie_names']:
                click.echo(f"Cookie names: {', '.join(summary['cookie_names'])}")
            
            # Test login status if cookies exist
            if summary['total_cookies'] > 0:
                try:
                    import requests
                    session = requests.Session()
                    cookies = cookie_manager.load_cookies()
                    for name, value in cookies.items():
                        session.cookies.set(name, value, domain='.zuanke8.com')
                    
                    if cookie_manager.validate_login(session):
                        click.echo("✅ Login status: Valid")
                    else:
                        click.echo("❌ Login status: Invalid (cookies may be expired)")
                except Exception as e:
                    click.echo(f"⚠️  Login status check failed: {e}")
            
        elif args.cookie_cmd == "clear":
            cookie_manager.clear_cookies()
            click.echo("✅ Zuanke8 cookies cleared successfully")
            
        elif args.cookie_cmd == "import":
            click.echo("Please paste your Zuanke8 browser cookies (JSON format or Netscape format):")
            click.echo("You can get these from browser developer tools or cookie export extensions.")
            click.echo("Make sure to copy cookies from zuanke8.com domain.")
            click.echo("Press Ctrl+D (Linux/Mac) or Ctrl+Z (Windows) when done:")
            
            try:
                import sys
                cookie_data = sys.stdin.read().strip()
                if cookie_data:
                    if cookie_manager.import_from_browser(cookie_data):
                        click.echo("✅ Zuanke8 cookies imported successfully")
                        
                        # Test login after import
                        import requests
                        session = requests.Session()
                        cookies = cookie_manager.load_cookies()
                        for name, value in cookies.items():
                            session.cookies.set(name, value, domain='.zuanke8.com')
                        
                        if cookie_manager.validate_login(session):
                            click.echo("✅ Login validation successful")
                        else:
                            click.echo("⚠️  Login validation failed. Please check if cookies are valid.")
                    else:
                        click.echo("❌ Failed to import Zuanke8 cookies")
                else:
                    click.echo("❌ No cookie data provided")
            except KeyboardInterrupt:
                click.echo("\n❌ Import cancelled")
                
        elif args.cookie_cmd == "export":
            exported = cookie_manager.export_cookies_for_browser()
            if exported:
                click.echo("=== Exported Zuanke8 Cookies (JSON format) ===")
                click.echo(exported)
            else:
                click.echo("❌ No Zuanke8 cookies to export")
        
        else:
            click.echo("❌ Unknown cookie command. Use: status, clear, import, or export")
            
    except ImportError as e:
        click.echo(f"❌ Zuanke8 cookie manager not available: {e}")
    except Exception as e:
        click.echo(f"❌ Zuanke8 cookie management failed: {e}")


def handle_linuxdo_cookie_command(args) -> None:
    """Handle LinuxDo-specific cookie management commands."""
    cookie_manager = CookieManager()
    
    if args.cookie_cmd == "status":
        summary = cookie_manager.get_cookie_summary()
        click.echo("\n=== LinuxDo Cookie Status ===")
        click.echo(f"Total cookies: {summary['total_cookies']}")
        click.echo(f"Has auth cookies: {'Yes' if summary['has_auth_cookies'] else 'No'}")
        click.echo(f"Cookie file exists: {'Yes' if summary['file_exists'] else 'No'}")
        click.echo(f"Cookie file path: {summary['file_path']}")
        
        if summary['cookie_names']:
            click.echo(f"Cookie names: {', '.join(summary['cookie_names'])}")
        
    elif args.cookie_cmd == "clear":
        cookie_manager.clear_cookies()
        click.echo("✅ LinuxDo cookies cleared successfully")
        
    elif args.cookie_cmd == "import":
        click.echo("Please paste your LinuxDo browser cookies (JSON format or Netscape format):")
        click.echo("You can get these from browser developer tools or cookie export extensions.")
        click.echo("Press Ctrl+D (Linux/Mac) or Ctrl+Z (Windows) when done:")
        
        try:
            import sys
            cookie_data = sys.stdin.read().strip()
            if cookie_data:
                cookie_manager.import_cookies_from_browser(cookie_data)
                click.echo("✅ LinuxDo cookies imported successfully")
            else:
                click.echo("❌ No cookie data provided")
        except KeyboardInterrupt:
            click.echo("\n❌ Import cancelled")
            
    elif args.cookie_cmd == "export":
        exported = cookie_manager.export_cookies_for_browser()
        if exported:
            click.echo("=== Exported LinuxDo Cookies (JSON format) ===")
            click.echo(exported)
        else:
            click.echo("❌ No LinuxDo cookies to export")
    
    elif args.cookie_cmd == "sync-local-chrome":
        # Import from local Chrome/Edge profile using browser_cookie3
        force_close = getattr(args, 'force_close', False)
        non_interactive = getattr(args, 'yes', False)
        
        if force_close:
            from .chrome_cookie_sync import _is_chrome_running
            if _is_chrome_running():
                click.echo("\n⚠️  Chrome is running. Force close requested.")
                
                # Check for non-interactive mode or prompt user
                if non_interactive:
                    click.echo("Non-interactive mode: auto-confirming")
                    confirm = 'y'
                else:
                    try:
                        confirm = input("This will close all Chrome windows. Continue? (y/N): ").strip().lower()
                    except EOFError:
                        click.echo("\n❌ Cannot read input (non-interactive environment). Use --yes/-y to auto-confirm.")
                        return
                
                if confirm not in ['y', 'yes']:
                    click.echo("❌ Cancelled")
                    return
        
        try:
            from .chrome_cookie_sync import sync_linuxdo_cookies
            imported = sync_linuxdo_cookies(force_close_chrome=force_close)
            if imported:
                click.echo("\n✅ Synced cookies from local Chrome/Edge:")
                click.echo(", ".join(imported.keys()))
            else:
                click.echo("\n⚠️ No cookies imported from local browser. Make sure you are logged in linux.do in Chrome/Edge.")
        except ImportError:
            click.echo("\nInstalling dependency: browser_cookie3 ...")
            import subprocess, sys
            code = subprocess.call([sys.executable, "-m", "pip", "install", "browser_cookie3>=0.19.1"], shell=False)
            if code != 0:
                click.echo("❌ Failed to install browser_cookie3. Please install it manually: pip install browser_cookie3")
            else:
                from .chrome_cookie_sync import sync_linuxdo_cookies
                imported = sync_linuxdo_cookies(force_close_chrome=force_close)
                if imported:
                    click.echo("\n✅ Synced cookies from local Chrome/Edge:")
                    click.echo(", ".join(imported.keys()))
                else:
                    click.echo("\n⚠️ No cookies imported from local browser. Make sure you are logged in linux.do in Chrome/Edge.")
    elif args.cookie_cmd in ("refresh", "refresh-clearance"):
        # Refresh cookies via CDP (DevTools). Best effort.
        try:
            from .chrome_cookie_sync import _load_from_cdp, _is_chrome_running, _close_chrome
            force_close = getattr(args, 'force_close', False)
            if force_close and _is_chrome_running():
                click.echo("\n⚠️  Closing Chrome to enable CDP...")
                _close_chrome()
            cookies = _load_from_cdp('linux.do')
            if cookies:
                # keep only important first, but merge all
                important = ['_t', '_forum_session', 'cf_clearance']
                selected = {k: v for k, v in cookies.items() if k in important}
                if not selected:
                    selected = cookies
                current = cookie_manager.load_cookies()
                current.update(selected)
                cookie_manager.save_cookies(current)
                click.echo("\n✅ Refreshed cookies via Chrome DevTools (CDP):")
                click.echo(", ".join(selected.keys()))
            else:
                click.echo("\n❌ Failed to refresh via CDP. Ensure Chrome is started with --remote-debugging-port=9222 or close Chrome and retry.")
        except Exception as e:
            click.echo(f"\n❌ CDP refresh failed: {e}")
    else:
        click.echo("❌ Unknown cookie command. Use: status, clear, import, export, or sync-local-chrome")


def handle_time_command_old(args) -> None:
    """Handle time management commands (old implementation - to be removed)."""
    setup_logging()

    if args.time_cmd == "status":
        click.echo(format_time_restriction_info())

    elif args.time_cmd == "check":
        is_allowed, message = check_time_restriction()
        status = "✅ 允许" if is_allowed else "❌ 不允许"
        click.echo(f"\n⏰ 当前时间运行状态: {status}")
        click.echo(f"详情: {message}")

        if not is_allowed:
            from .time_checker import get_next_allowed_time
            next_time = get_next_allowed_time()
            click.echo(f"下次允许运行: {next_time}")

    elif args.time_cmd == "next":
        from .time_checker import get_next_allowed_time
        next_time = get_next_allowed_time()
        click.echo(f"\n⏰ 下次允许运行时间: {next_time}")

    else:
        click.echo("❌ Unknown time command. Use: status, check, or next")


def handle_db_command(args) -> None:
    """Handle database management commands."""
    setup_logging()
    init_db()

    if args.db_cmd == "analyze":
        from .storage import analyze_database_performance
        click.echo("\n=== Database Performance Analysis ===")
        analysis = analyze_database_performance()

        if "error" in analysis:
            click.echo(f"❌ Analysis failed: {analysis['error']}")
            return

        click.echo(f"Database size: {analysis['database_size_mb']:.2f} MB")
        click.echo(f"Total posts: {analysis['table_stats']['total_posts']}")

        click.echo("\nPosts by status:")
        for status, count in analysis['table_stats'].get('by_status', {}).items():
            click.echo(f"  {status}: {count}")

        click.echo(f"\nIndexes: {len(analysis['index_usage'])}")
        for idx in analysis['index_usage']:
            unique = "UNIQUE" if idx['unique'] else "NON-UNIQUE"
            click.echo(f"  - {idx['name']} ({unique})")

        if analysis.get('recommendations'):
            click.echo("\n⚠️  Recommendations:")
            for rec in analysis['recommendations']:
                click.echo(f"  • {rec}")
        else:
            click.echo("\n✅ No recommendations - database looks healthy")

    elif args.db_cmd == "optimize":
        from .storage import optimize_database
        click.echo("\n=== Optimizing Database ===")
        click.echo("This may take a few minutes for large databases...")

        results = optimize_database()

        if results['analyze_executed']:
            click.echo("✅ ANALYZE completed")
        if results['vacuum_executed']:
            click.echo("✅ VACUUM completed")

        if results['errors']:
            click.echo("\n❌ Errors during optimization:")
            for error in results['errors']:
                click.echo(f"  • {error}")
        else:
            click.echo("\n✅ Database optimization completed successfully")

    elif args.db_cmd == "cleanup":
        from .storage import cleanup_old_posts
        days = getattr(args, 'days', 30)

        click.echo(f"\n=== Cleaning up posts older than {days} days ===")
        deleted = cleanup_old_posts(days)

        if deleted > 0:
            click.echo(f"✅ Deleted {deleted} old posts")
        else:
            click.echo("ℹ️  No old posts to delete")

    else:
        click.echo("❌ Unknown database command. Use: analyze, optimize, or cleanup")


def handle_time_command_old(args) -> None:
    """Handle time management commands."""
    setup_logging()
    
    if args.time_cmd == "status":
        click.echo(format_time_restriction_info())
        
    elif args.time_cmd == "check":
        is_allowed, message = check_time_restriction()
        status = "✅ 允许" if is_allowed else "❌ 不允许"
        click.echo(f"\n⏰ 当前时间运行状态: {status}")
        click.echo(f"详情: {message}")
        
        if not is_allowed:
            from .time_checker import get_next_allowed_time
            next_time = get_next_allowed_time()
            click.echo(f"下次允许运行: {next_time}")
            
    elif args.time_cmd == "next":
        from .time_checker import get_next_allowed_time
        next_time = get_next_allowed_time()
        click.echo(f"\n⏰ 下次允许运行时间: {next_time}")
        
    else:
        click.echo("❌ Unknown time command. Use: status, check, or next")


def handle_migrate_command(args) -> None:
    """Handle migration commands."""
    migrate_cmd = getattr(args, 'migrate_cmd', None)
    
    if migrate_cmd == "status":
        show_migration_status()
    elif migrate_cmd == "run":
        run_migrations()
    elif migrate_cmd == "version":
        show_migration_version()
    elif migrate_cmd == "rollback":
        rollback_migration_cmd(getattr(args, "name", None))
    else:
        # Default to run if no subcommand specified
        run_migrations()


def show_migration_status() -> None:
    """Show migration status."""
    from .db_migrate import migration_status
    
    click.echo("=== Database Migration Status ===\n")
    
    try:
        status = migration_status()
        
        click.echo(f"Database: {cfg.db_path}")
        click.echo(f"Applied migrations: {status['total_applied']}")
        click.echo(f"Pending migrations: {status['total_pending']}\n")
        
        if status['applied']:
            click.echo("✅ Applied Migrations:")
            for migration in status['applied']:
                click.echo(f"   ✓ {migration}")
        
        if status['pending']:
            click.echo("\n⏳ Pending Migrations:")
            for migration in status['pending']:
                click.echo(f"   • {migration}")
            click.echo("\nRun 'python -m linuxdo.cli migrate run' to apply pending migrations")
        else:
            click.echo("\n✅ Database is up to date!")
            
    except Exception as e:
        click.echo(f"❌ Failed to get migration status: {e}")
        exit(1)


def run_migrations() -> None:
    """Run database migrations."""
    from .db_migrate import run_migrations as do_migrate
    
    click.echo("🔄 Running database migrations...\n")
    
    try:
        result = do_migrate()
        
        if result['status'] == 'success':
            if result['applied'] > 0:
                click.echo(f"\n✅ Successfully applied {result['applied']} migration(s)")
            else:
                click.echo("✅ Database is up to date")
        else:
            click.echo(f"❌ Migration failed: {result.get('message', 'Unknown error')}")
            exit(1)
            
    except Exception as e:
        click.echo(f"❌ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        exit(1)


def show_migration_version() -> None:
    """Print current schema version (last-applied migration)."""
    from .db_migrate import current_schema_version

    try:
        info = current_schema_version()
        version = info["version"] if info["version"] is not None else "(unversioned)"
        click.echo(f"Schema version: {version}")
        click.echo(f"Last migration: {info['migration_name'] or '(none)'}")
        click.echo(f"Applied count:  {info['applied_count']}")
    except Exception as e:
        click.echo(f"❌ Failed to read schema version: {e}")
        exit(1)


def rollback_migration_cmd(name: str = None) -> None:
    """Roll back a migration by name (default: last applied)."""
    from .db_migrate import rollback_migration

    target_label = name or "last applied migration"
    click.echo(f"🔄 Rolling back {target_label}...\n")
    try:
        result = rollback_migration(name)
        if result["status"] == "success":
            if result["rolled_back"]:
                click.echo(f"✅ Rolled back: {result['rolled_back']}")
            else:
                click.echo(f"ℹ️  {result['message']}")
        else:
            click.echo(f"❌ Rollback failed: {result.get('message', 'Unknown error')}")
            exit(1)
    except Exception as e:
        click.echo(f"❌ Rollback failed: {e}")
        import traceback
        traceback.print_exc()
        exit(1)


if __name__ == "__main__":
    main()
