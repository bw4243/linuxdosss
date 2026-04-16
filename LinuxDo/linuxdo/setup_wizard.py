"""Interactive setup wizard for first-time users."""

import os
import sys
from pathlib import Path
from typing import Optional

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
    print(banner)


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
            print(f"{prompt}: {default} (auto-selected)")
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
                print(f"\n(Using default: {default})")
                return default
            elif not required:
                return ""
            else:
                raise ValueError(f"Cannot read input in non-interactive environment. Required field: {prompt}")
        
        if not value and default:
            return default
        
        if not value and required:
            print("❌ This field is required. Please enter a value.")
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
        print(f"{prompt}: {result} (auto-selected)")
        return default
    
    default_str = "Y/n" if default else "y/N"
    while True:
        try:
            response = input(f"{prompt} [{default_str}]: ").strip().lower()
        except EOFError:
            print(f"\n(Using default: {'yes' if default else 'no'})")
            return default
        
        if not response:
            return default
        
        if response in ('y', 'yes', '1', 'true'):
            return True
        elif response in ('n', 'no', '0', 'false'):
            return False
        else:
            print("❌ Please enter 'y' for yes or 'n' for no.")


def validate_api_key(api_key: str) -> bool:
    """Validate API key format."""
    if len(api_key) < 20:
        print("❌ API key seems too short. Please check and try again.")
        return False
    
    if api_key.lower().startswith(('your_', 'test_', 'fake_', 'placeholder')):
        print("❌ This appears to be a placeholder key. Please enter your actual API key.")
        return False
    
    return True


def validate_webhook_url(url: str) -> bool:
    """Validate webhook URL format."""
    if not url.startswith('https://'):
        print("❌ Webhook URL must start with 'https://'")
        return False
    
    if 'qyapi.weixin.qq.com' not in url:
        print("⚠️  This doesn't look like a WeChat webhook URL. Are you sure it's correct?")
        return get_yes_no("Continue anyway?", default=False)
    
    return True


def setup_environment_file():
    """Create .env file with user configuration."""
    print("\n📝 Setting up configuration...")
    
    # Check if .env already exists
    env_path = Path(".env")
    if env_path.exists():
        print(f"⚠️  Configuration file {env_path} already exists.")
        if not get_yes_no("Do you want to overwrite it?", default=False):
            print("Setup cancelled.")
            return False
    
    # Collect configuration
    config = {}
    
    print("\n🔑 API Configuration:")
    print("You'll need a Google AI Studio API key for content analysis.")
    print("Get one at: https://makersuite.google.com/app/apikey")
    
    while True:
        api_key = get_input("Google AI Studio API Key", required=True)
        if validate_api_key(api_key):
            config['GOOGLE_API_KEY'] = api_key
            break
    
    print("\n📢 Notification Configuration:")
    print("You'll need a WeChat Work webhook URL for notifications.")
    print("Create one in your WeChat Work group settings.")
    
    while True:
        webhook = get_input("WeChat Webhook URL", required=True)
        if validate_webhook_url(webhook):
            config['WECHAT_WEBHOOK'] = webhook
            break
    
    print("\n🎯 Content Filtering:")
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
    
    print("\n⚙️  System Configuration:")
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
            f.write(f"GOOGLE_API_KEY={config['GOOGLE_API_KEY']}\n")
            f.write(f"RELEVANCE_THRESHOLD={config['RELEVANCE_THRESHOLD']}\n")
            f.write(f"INTEREST_PROMPT={config['INTEREST_PROMPT']}\n\n")
            
            f.write("# Notification Configuration\n")
            f.write(f"WECHAT_WEBHOOK={config['WECHAT_WEBHOOK']}\n\n")
            
            f.write("# System Configuration\n")
            f.write("LOG_LEVEL=INFO\n")
            f.write("NAV_TIMEOUT_MS=30000\n")
            f.write("MAX_RETRIES=3\n")
            f.write("BASE_BACKOFF_SECONDS=1.5\n")
        
        print(f"✅ Configuration saved to {env_path}")
        return True
        
    except Exception as e:
        print(f"❌ Failed to save configuration: {e}")
        return False


def validate_setup():
    """Validate the setup configuration."""
    print("\n🔍 Validating configuration...")
    
    try:
        result = validate_config()
        
        if result['valid']:
            print("✅ Configuration is valid!")
            return True
        else:
            print("❌ Configuration validation failed:")
            for error in result['errors']:
                print(f"   • {error}")
            
            if result['warnings']:
                print("\n⚠️  Warnings:")
                for warning in result['warnings']:
                    print(f"   • {warning}")
            
            return False
            
    except Exception as e:
        print(f"❌ Validation failed: {e}")
        return False


def setup_directories():
    """Create necessary directories."""
    print("\n📁 Creating directories...")
    
    directories = ['./data', './user_data', './logs']
    
    for directory in directories:
        try:
            Path(directory).mkdir(parents=True, exist_ok=True)
            print(f"✅ Created {directory}")
        except Exception as e:
            print(f"❌ Failed to create {directory}: {e}")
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
    print(next_steps)


def run_setup_wizard():
    """Run the complete setup wizard."""
    try:
        print_banner()
        
        # Check if already configured
        if Path(".env").exists():
            print("🔍 Existing configuration detected.")
            if not get_yes_no("Do you want to run the setup wizard anyway?", default=False):
                print("Setup cancelled.")
                return
        
        # Setup steps
        if not setup_directories():
            print("❌ Failed to create directories. Setup aborted.")
            return
        
        if not setup_environment_file():
            print("❌ Failed to create configuration. Setup aborted.")
            return
        
        if not validate_setup():
            print("❌ Configuration validation failed. Please check your settings.")
            return
        
        print_next_steps()
        
    except KeyboardInterrupt:
        print("\n\n❌ Setup cancelled by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Setup failed with error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    run_setup_wizard()
