"""Interactive setup wizard for first-time users."""

import os
import sys
from pathlib import Path
from typing import Optional

import click

from .config_validator import validate_config


def print_banner():
    """Print welcome banner."""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                    LinuxDo Monitor Setup                     ║
║                                                              ║
║  Welcome! This wizard will help you configure the monitor   ║
║  for first-time use.                                         ║
╚══════════════════════════════════════════════════════════════╝
"""
    click.echo(banner)


def get_input(prompt: str, default: Optional[str] = None, required: bool = True, non_interactive: bool = False) -> str:
    """Get user input with validation.

    Args:
        prompt: The prompt to display
        default: Default value if user provides no input
        required: Whether the field is required
        non_interactive: If True, use default without prompting
    """
    # In non-interactive mode, use default or fail if required and no default
    if non_interactive:
        if default:
            click.echo(f"{prompt}: {default} (auto-selected)")
            return default
        elif not required:
            return ""
        else:
            raise ValueError(f"Required field '{prompt}' has no default in non-interactive mode")

    while True:
        if default:
            full_prompt = f"{prompt} [{default}]: "
        else:
            full_prompt = f"{prompt}: "

        try:
            value = input(full_prompt).strip()
        except EOFError:
            # Handle EOF in non-interactive environments
            if default:
                click.echo(f"\n(Using default: {default})")
                return default
            elif not required:
                return ""
            else:
                raise ValueError(f"Cannot read input in non-interactive environment. Required field: {prompt}")

        if not value and default:
            return default

        if not value and required:
            click.echo("❌ This field is required. Please enter a value.")
            continue

        return value


def get_yes_no(prompt: str, default: bool = True, non_interactive: bool = False) -> bool:
    """Get yes/no input from user.

    Args:
        prompt: The prompt to display
        default: Default value
        non_interactive: If True, use default without prompting
    """
    if non_interactive:
        result = "yes" if default else "no"
        click.echo(f"{prompt}: {result} (auto-selected)")
        return default

    default_str = "Y/n" if default else "y/N"
    while True:
        try:
            response = input(f"{prompt} [{default_str}]: ").strip().lower()
        except EOFError:
            click.echo(f"\n(Using default: {'yes' if default else 'no'})")
            return default

        if not response:
            return default

        if response in ('y', 'yes', '1', 'true'):
            return True
        elif response in ('n', 'no', '0', 'false'):
            return False
        else:
            click.echo("❌ Please enter 'y' for yes or 'n' for no.")


def validate_api_key(api_key: str) -> bool:
    """Validate generic AI API key format."""
    if len(api_key) < 20:
        click.echo("❌ API key seems too short. Please check and try again.")
        return False

    if api_key.lower().startswith(('your_', 'test_', 'fake_', 'placeholder')):
        click.echo("❌ This appears to be a placeholder key. Please enter your actual API key.")
        return False

    return True


def validate_webhook_url(url: str) -> bool:
    """Validate webhook URL format."""
    if not url.startswith('https://'):
        click.echo("❌ Webhook URL must start with 'https://'")
        return False

    if 'qyapi.weixin.qq.com' not in url:
        click.echo("⚠️  This doesn't look like a WeChat webhook URL. Are you sure it's correct?")
        return get_yes_no("Continue anyway?", default=False)

    return True


def setup_environment_file():
    """Create .env file with user configuration."""
    click.echo("\n📝 Setting up configuration...")

    # Check if .env already exists
    env_path = Path(".env")
    if env_path.exists():
        click.echo(f"⚠️  Configuration file {env_path} already exists.")
        if not get_yes_no("Do you want to overwrite it?", default=False):
            click.echo("Setup cancelled.")
            return False

    # Collect configuration
    config = {}

    click.echo("\n🔑 AI Configuration:")
    click.echo("Choose a backend. openai_compatible works with ModelScope / OpenRouter / vLLM / LM Studio.")
    click.echo("gemini_native keeps legacy Google Gemini support.")

    while True:
        ai_backend = get_input("AI backend", default="openai_compatible", required=True).strip().lower()
        if ai_backend in {"openai_compatible", "gemini_native"}:
            config['AI_BACKEND'] = ai_backend
            break
        click.echo("❌ AI backend must be 'openai_compatible' or 'gemini_native'.")

    default_base_url = "https://api-inference.modelscope.cn/v1" if config['AI_BACKEND'] == "openai_compatible" else ""
    default_model_name = (
        "Qwen/Qwen3-235B-A22B-Instruct-2507"
        if config['AI_BACKEND'] == "openai_compatible"
        else "gemini-1.5-flash"
    )

    while True:
        api_key = get_input("AI API Key", required=True)
        if validate_api_key(api_key):
            config['AI_API_KEY'] = api_key
            break

    config['AI_BASE_URL'] = get_input("AI Base URL", default=default_base_url, required=False)
    config['AI_MODEL_NAME'] = get_input("AI model name", default=default_model_name, required=True)

    click.echo("\n📢 Notification Configuration:")
    click.echo("You'll need a WeChat Work webhook URL for notifications.")
    click.echo("Create one in your WeChat Work group settings.")

    while True:
        webhook = get_input("WeChat Webhook URL", required=True)
        if validate_webhook_url(webhook):
            config['WECHAT_WEBHOOK'] = webhook
            break

    click.echo("\n🎯 Content Filtering:")
    interest_prompt = get_input(
        "What topics are you interested in?",
        default="关于AI、云服务器、高性价比技术工具的话题"
    )
    config['INTEREST_PROMPT'] = interest_prompt

    threshold = get_input(
        "Relevance threshold (0.0-1.0, higher = more strict)",
        default="0.7"
    )
    config['RELEVANCE_THRESHOLD'] = threshold

    click.echo("\n⚙️  System Configuration:")
    headless = get_yes_no("Run browser in headless mode? (recommended for servers)", default=True)
    config['HEADLESS'] = 'true' if headless else 'false'

    interval = get_input(
        "Check interval in minutes",
        default="10"
    )
    config['SCRAPE_INTERVAL_MINUTES'] = interval

    max_items = get_input(
        "Maximum new items to process per run",
        default="20"
    )
    config['MAX_NEW_ITEMS_PER_RUN'] = max_items

    # Write configuration file
    try:
        with open(env_path, 'w', encoding='utf-8') as f:
            f.write("# LinuxDo Monitor Configuration\n")
            f.write("# Generated by setup wizard\n\n")

            f.write("# Core Configuration\n")
            f.write(f"SCRAPE_INTERVAL_MINUTES={config['SCRAPE_INTERVAL_MINUTES']}\n")
            f.write("LINUXDO_BASE_URL=https://linux.do/\n")
            f.write("USER_DATA_DIR_PATH=./dev_data/user_data\n")
            f.write("DB_PATH=./data/posts.db\n")
            f.write("LOCK_FILE_PATH=./data/linuxdo_scraper.lock\n")
            f.write(f"MAX_NEW_ITEMS_PER_RUN={config['MAX_NEW_ITEMS_PER_RUN']}\n")
            f.write(f"HEADLESS={config['HEADLESS']}\n\n")

            f.write("# AI Configuration\n")
            f.write(f"AI_BACKEND={config['AI_BACKEND']}\n")
            f.write(f"AI_API_KEY={config['AI_API_KEY']}\n")
            f.write(f"AI_BASE_URL={config['AI_BASE_URL']}\n")
            f.write(f"AI_MODEL_NAME={config['AI_MODEL_NAME']}\n")
            f.write(f"RELEVANCE_THRESHOLD={config['RELEVANCE_THRESHOLD']}\n")
            f.write(f"INTEREST_PROMPT={config['INTEREST_PROMPT']}\n\n")

            f.write("# Notification Configuration\n")
            f.write(f"WECHAT_WEBHOOK={config['WECHAT_WEBHOOK']}\n\n")

            f.write("# System Configuration\n")
            f.write("LOG_LEVEL=INFO\n")
            f.write("NAV_TIMEOUT_MS=30000\n")
            f.write("MAX_RETRIES=3\n")
            f.write("BASE_BACKOFF_SECONDS=1.5\n")

        click.echo(f"✅ Configuration saved to {env_path}")
        return True

    except Exception as e:
        click.echo(f"❌ Failed to save configuration: {e}")
        return False


def validate_setup():
    """Validate the setup configuration."""
    click.echo("\n🔍 Validating configuration...")

    try:
        result = validate_config()

        if result['valid']:
            click.echo("✅ Configuration is valid!")
            return True
        else:
            click.echo("❌ Configuration validation failed:")
            for error in result['errors']:
                click.echo(f"   • {error}")

            if result['warnings']:
                click.echo("\n⚠️  Warnings:")
                for warning in result['warnings']:
                    click.echo(f"   • {warning}")

            return False

    except Exception as e:
        click.echo(f"❌ Validation failed: {e}")
        return False


def setup_directories():
    """Create necessary directories."""
    click.echo("\n📁 Creating directories...")

    directories = ['./data', './user_data', './logs']

    for directory in directories:
        try:
            Path(directory).mkdir(parents=True, exist_ok=True)
            click.echo(f"✅ Created {directory}")
        except Exception as e:
            click.echo(f"❌ Failed to create {directory}: {e}")
            return False

    return True


def print_next_steps():
    """Print next steps for the user."""
    next_steps = """
🎉 Setup completed successfully!

Next steps:
1. Run the login command to authenticate with linux.do:
   python -m linuxdo.cli login

2. Test the configuration:
   python -m linuxdo.cli health

3. Run a test monitoring cycle:
   python -m linuxdo.cli run

4. Set up automated monitoring (optional):
   - Add to crontab: */10 * * * * cd /path/to/project && python -m linuxdo.cli run
   - Or use Docker: docker-compose up -d

For more information, see the README.md file.
"""
    click.echo(next_steps)


def run_setup_wizard():
    """Run the complete setup wizard."""
    try:
        print_banner()

        # Check if already configured
        if Path(".env").exists():
            click.echo("🔍 Existing configuration detected.")
            if not get_yes_no("Do you want to run the setup wizard anyway?", default=False):
                click.echo("Setup cancelled.")
                return

        # Setup steps
        if not setup_directories():
            click.echo("❌ Failed to create directories. Setup aborted.")
            return

        if not setup_environment_file():
            click.echo("❌ Failed to create configuration. Setup aborted.")
            return

        if not validate_setup():
            click.echo("❌ Configuration validation failed. Please check your settings.")
            return

        print_next_steps()

    except KeyboardInterrupt:
        click.echo("\n\n❌ Setup cancelled by user.")
        sys.exit(1)
    except Exception as e:
        click.echo(f"\n❌ Setup failed with error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    run_setup_wizard()
