#!/usr/bin/env python3
"""
统一的 Cookie 导入工具 - 支持多站点、多格式、多种导入方式

整合了之前三个工具的优点:
- simple_cookie_import.py: END 标记结束输入
- quick_cookie_import.py: 图形界面
- cookie_import_helper.py: 高级功能

新增功能:
- 支持多站点 (linuxdo, zuanke8, xianbao)
- 自动检测站点类型
- 更强大的格式解析
- 更友好的错误提示
"""

import sys
import os
import json
import argparse
from pathlib import Path
from typing import Dict, Optional, List

# Add project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from linuxdo.cookie_manager import CookieManager
from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager


class UnifiedCookieImporter:
    """统一的 Cookie 导入器"""

    SITES = {
        'linuxdo': {
            'name': 'Linux.do',
            'domains': ['linux.do', '.linux.do'],
            'important_cookies': ['_t', '_forum_session', 'cf_clearance'],
            'manager_class': CookieManager,
            'cookie_file': './user_data/cookies.json'
        },
        'zuanke8': {
            'name': '赚客吧',
            'domains': ['zuanke8.com', '.zuanke8.com'],
            'important_cookies': ['_saltkey', '_auth'],  # 使用后缀匹配,支持不同前缀
            'cookie_patterns': [r'.*_2132_saltkey$', r'.*_2132_auth$'],  # 正则匹配
            'manager_class': Zuanke8CookieManager,
            'cookie_file': './user_data/zuanke8_cookies.json'
        },
        'xianbao': {
            'name': '线报屋',
            'domains': ['hxm5.com', '.hxm5.com'],
            'important_cookies': ['PHPSESSID', 'user_token'],
            'manager_class': CookieManager,  # 使用通用管理器
            'cookie_file': './user_data/xianbao_cookies.json'
        }
    }

    def __init__(self, site: Optional[str] = None):
        """
        初始化导入器

        Args:
            site: 站点名称 (linuxdo, zuanke8, xianbao), None 则自动检测
        """
        self.site = site
        self.detected_site = None
        self.cookie_manager = None

    def detect_site(self, cookies: Dict[str, str]) -> Optional[str]:
        """
        根据 cookies 内容自动检测站点

        Args:
            cookies: Cookie 字典

        Returns:
            检测到的站点名称或 None
        """
        import re

        for site_key, site_info in self.SITES.items():
            # 优先使用正则模式匹配 (用于赚客吧等前缀可变的站点)
            if 'cookie_patterns' in site_info:
                patterns = site_info['cookie_patterns']
                for pattern in patterns:
                    if any(re.match(pattern, cookie_name) for cookie_name in cookies.keys()):
                        return site_key

            # 回退到精确匹配或后缀匹配
            important = site_info['important_cookies']
            for cookie_name in cookies.keys():
                for important_cookie in important:
                    # 精确匹配或后缀匹配
                    if cookie_name == important_cookie or cookie_name.endswith(important_cookie):
                        return site_key

        return None

    def parse_cookies(self, cookie_input: str) -> Optional[Dict[str, str]]:
        """
        解析各种格式的 cookies 输入

        支持格式:
        1. JSON 对象: {"name": "value", ...}
        2. JSON 数组: [{"name": "...", "value": "..."}, ...]
        3. Netscape 格式: 以 # 开头的行
        4. 键值对: name=value; name2=value2
        5. 键值对换行: name=value\nname2=value2

        Args:
            cookie_input: 原始输入字符串

        Returns:
            解析后的 cookies 字典或 None
        """
        cookie_input = cookie_input.strip()

        if not cookie_input:
            return None

        # 1. 尝试解析 JSON 数组格式 (浏览器扩展导出)
        if cookie_input.startswith('[') and cookie_input.endswith(']'):
            try:
                cookie_array = json.loads(cookie_input)
                cookies = {}
                for item in cookie_array:
                    if isinstance(item, dict):
                        # 支持多种字段名
                        name = item.get('name') or item.get('Name') or item.get('key')
                        value = item.get('value') or item.get('Value')
                        if name and value:
                            cookies[name] = value
                return cookies if cookies else None
            except json.JSONDecodeError:
                pass

        # 2. 尝试解析 JSON 对象格式
        if cookie_input.startswith('{') and cookie_input.endswith('}'):
            try:
                cookies = json.loads(cookie_input)
                if isinstance(cookies, dict):
                    return cookies
            except json.JSONDecodeError:
                pass

        # 3. 尝试解析 Netscape 格式
        if cookie_input.startswith('#'):
            return self._parse_netscape_format(cookie_input)

        # 4. 尝试解析键值对格式
        if '=' in cookie_input:
            return self._parse_key_value_format(cookie_input)

        return None

    def _parse_netscape_format(self, cookie_input: str) -> Optional[Dict[str, str]]:
        """解析 Netscape Cookie 格式"""
        cookies = {}
        for line in cookie_input.strip().split('\n'):
            line = line.strip()
            if line.startswith('#') or not line:
                continue

            parts = line.split('\t')
            if len(parts) >= 7:
                name = parts[5]
                value = parts[6]
                cookies[name] = value

        return cookies if cookies else None

    def _parse_key_value_format(self, cookie_input: str) -> Optional[Dict[str, str]]:
        """解析键值对格式"""
        cookies = {}

        # 分号分隔
        if ';' in cookie_input:
            pairs = cookie_input.split(';')
        else:
            # 换行分隔
            pairs = cookie_input.split('\n')

        for pair in pairs:
            pair = pair.strip()
            if '=' in pair:
                parts = pair.split('=', 1)
                if len(parts) == 2:
                    name, value = parts
                    cookies[name.strip()] = value.strip()

        return cookies if cookies else None

    def validate_cookies(self, cookies: Dict[str, str], site: str) -> tuple[bool, List[str], List[str]]:
        """
        验证 cookies 的完整性

        Args:
            cookies: Cookie 字典
            site: 站点名称

        Returns:
            (是否有效, 找到的重要cookies列表, 缺失的重要cookies列表)
        """
        import re

        site_info = self.SITES[site]
        important = site_info['important_cookies']

        found = []
        missing = []

        # 使用正则模式匹配 (对于赚客吧等前缀可变的站点)
        if 'cookie_patterns' in site_info:
            patterns = site_info['cookie_patterns']
            for i, pattern in enumerate(patterns):
                matched = [name for name in cookies.keys() if re.match(pattern, name)]
                if matched:
                    found.append(f"{important[i]} (匹配: {matched[0]})")
                else:
                    missing.append(important[i])
        else:
            # 精确匹配或后缀匹配
            for important_cookie in important:
                matched = False
                for cookie_name in cookies.keys():
                    if cookie_name == important_cookie or cookie_name.endswith(important_cookie):
                        found.append(cookie_name)
                        matched = True
                        break
                if not matched:
                    missing.append(important_cookie)

        is_valid = len(found) > 0  # 至少有一个重要 cookie

        return is_valid, found, missing

    def import_cookies(self, cookie_input: str, site: Optional[str] = None) -> bool:
        """
        导入 cookies

        Args:
            cookie_input: Cookie 输入字符串
            site: 指定站点名称,None 则自动检测

        Returns:
            是否导入成功
        """
        # 解析 cookies
        cookies = self.parse_cookies(cookie_input)

        if not cookies:
            print("❌ 无法解析 cookies 格式")
            self._show_supported_formats()
            return False

        print(f"✅ 成功解析 {len(cookies)} 个 cookies")

        # 检测或验证站点
        if site is None:
            detected = self.detect_site(cookies)
            if detected:
                print(f"🔍 自动检测到站点: {self.SITES[detected]['name']}")
                site = detected
            else:
                print("⚠️  无法自动检测站点类型")
                site = self._select_site_interactive()
                if not site:
                    return False

        self.detected_site = site

        # 验证 cookies
        is_valid, found, missing = self.validate_cookies(cookies, site)

        print(f"\n📊 Cookie 验证结果:")
        print(f"站点: {self.SITES[site]['name']}")
        print(f"总数: {len(cookies)}")

        if found:
            print(f"✅ 找到重要 cookies: {', '.join(found)}")

        if missing:
            print(f"⚠️  缺失重要 cookies: {', '.join(missing)}")

        if not is_valid:
            print("\n⚠️  警告: 未找到任何重要的认证 cookies,可能导致登录失败")
            confirm = input("是否仍要导入? (y/N): ").strip().lower()
            if confirm not in ['y', 'yes']:
                print("导入已取消")
                return False

        # 保存 cookies
        try:
            site_info = self.SITES[site]

            if site == 'zuanke8':
                # 使用赚客吧专用管理器
                config = {'cookie_file': site_info['cookie_file']}
                manager = Zuanke8CookieManager(config)

                # 转换为 JSON 格式
                cookie_json = json.dumps([
                    {'name': k, 'value': v, 'domain': '.zuanke8.com'}
                    for k, v in cookies.items()
                ])

                if manager.import_from_browser(cookie_json):
                    print(f"\n✅ 成功导入到 {site_info['name']}")
                    print(f"📁 保存位置: {site_info['cookie_file']}")
                    return True
                else:
                    print(f"\n❌ 导入到 {site_info['name']} 失败")
                    return False
            else:
                # 使用通用管理器
                manager = CookieManager()
                manager.cookie_file = Path(site_info['cookie_file'])
                manager.cookie_file.parent.mkdir(parents=True, exist_ok=True)

                manager.save_cookies(cookies)
                print(f"\n✅ 成功导入到 {site_info['name']}")
                print(f"📁 保存位置: {site_info['cookie_file']}")
                return True

        except Exception as e:
            print(f"\n❌ 导入失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _select_site_interactive(self) -> Optional[str]:
        """交互式选择站点"""
        print("\n请选择站点:")
        sites = list(self.SITES.keys())
        for i, site_key in enumerate(sites, 1):
            print(f"{i}. {self.SITES[site_key]['name']}")

        try:
            choice = input("\n请输入数字 (1-{}): ".format(len(sites))).strip()
            idx = int(choice) - 1
            if 0 <= idx < len(sites):
                return sites[idx]
        except (ValueError, IndexError):
            pass

        print("❌ 无效选择")
        return None

    def _show_supported_formats(self):
        """显示支持的格式说明"""
        print("\n💡 支持的 Cookie 格式:")
        print("1. JSON 对象:")
        print('   {"_t": "token", "_forum_session": "session"}')
        print("\n2. JSON 数组 (浏览器扩展导出):")
        print('   [{"name": "_t", "value": "token"}, ...]')
        print("\n3. 键值对 (分号分隔):")
        print('   _t=token; _forum_session=session')
        print("\n4. 键值对 (换行分隔):")
        print('   _t=token')
        print('   _forum_session=session')
        print("\n5. Netscape 格式:")
        print('   # Netscape HTTP Cookie File')
        print('   .domain.com  TRUE  /  FALSE  0  name  value')


def cli_mode(site: Optional[str] = None):
    """命令行交互模式"""
    print("🍪 统一 Cookie 导入工具")
    print("=" * 50)

    if site:
        site_info = UnifiedCookieImporter.SITES.get(site)
        if site_info:
            print(f"目标站点: {site_info['name']}")
        else:
            print(f"❌ 未知站点: {site}")
            return
    else:
        print("模式: 自动检测站点")

    print("=" * 50)

    importer = UnifiedCookieImporter(site)

    print("\n📋 请选择导入方式:")
    print("1. 粘贴 cookies (输入 END 结束)")
    print("2. 从文件导入")
    print("3. 手动输入关键 cookies")

    choice = input("\n请选择 (1/2/3): ").strip()

    if choice == '1':
        print("\n📝 请粘贴您的 cookies:")
        print("粘贴完成后,在新行输入 END 并按回车:")
        print("-" * 50)

        lines = []
        while True:
            try:
                line = input()
                if line.strip().upper() == 'END':
                    break
                lines.append(line)
            except (EOFError, KeyboardInterrupt):
                break

        cookie_input = '\n'.join(lines)

        if importer.import_cookies(cookie_input, site):
            print("\n🎉 导入完成!")
            print(f"\n📖 下一步:")
            print(f"python -m linuxdo.cli cookie status --site {importer.detected_site or site or 'linuxdo'}")
            print(f"python -m linuxdo.cli run")

    elif choice == '2':
        file_path = input("\n📁 请输入文件路径: ").strip()

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                cookie_input = f.read()

            print(f"✅ 成功读取文件: {len(cookie_input)} 字符")

            if importer.import_cookies(cookie_input, site):
                print("\n🎉 导入完成!")

        except Exception as e:
            print(f"❌ 读取文件失败: {e}")

    elif choice == '3':
        # 手动输入模式
        if not site:
            site = importer._select_site_interactive()
            if not site:
                return

        site_info = UnifiedCookieImporter.SITES[site]
        important = site_info['important_cookies']

        print(f"\n✋ 手动输入 {site_info['name']} 关键 cookies:")
        cookies = {}

        for i, cookie_name in enumerate(important, 1):
            is_required = i <= 2  # 前两个必需
            prompt = f"{i}. {cookie_name} - {'必需' if is_required else '可选'}"
            value = input(f"{prompt}\n   请输入值: ").strip()

            if value:
                cookies[cookie_name] = value
            elif is_required:
                print(f"❌ {cookie_name} 是必需的")
                return

        # 直接保存
        cookie_json = json.dumps(cookies)
        if importer.import_cookies(cookie_json, site):
            print("\n🎉 导入完成!")

    else:
        print("❌ 无效选择")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='统一的 Cookie 导入工具')
    parser.add_argument(
        '--site',
        choices=['linuxdo', 'zuanke8', 'xianbao'],
        help='指定站点 (不指定则自动检测)'
    )
    parser.add_argument(
        '--file',
        help='从文件导入 cookies'
    )
    parser.add_argument(
        '--gui',
        action='store_true',
        help='使用图形界面 (需要 tkinter)'
    )

    args = parser.parse_args()

    if args.gui:
        # 图形界面模式
        try:
            import tkinter as tk
            from tkinter import scrolledtext, messagebox, filedialog
            print("🎨 启动图形界面...")
            # TODO: 实现图形界面
            print("❌ 图形界面暂未实现,请使用命令行模式")
        except ImportError:
            print("❌ tkinter 未安装,无法使用图形界面")
            print("提示: 使用命令行模式或安装 tkinter")

    elif args.file:
        # 文件导入模式
        importer = UnifiedCookieImporter(args.site)

        try:
            with open(args.file, 'r', encoding='utf-8') as f:
                cookie_input = f.read()

            if importer.import_cookies(cookie_input, args.site):
                print("✅ 导入成功")
            else:
                sys.exit(1)

        except Exception as e:
            print(f"❌ 导入失败: {e}")
            sys.exit(1)

    else:
        # 交互模式
        try:
            cli_mode(args.site)
        except KeyboardInterrupt:
            print("\n\n❌ 操作已取消")
        except Exception as e:
            print(f"\n❌ 发生错误: {e}")
            import traceback
            traceback.print_exc()


if __name__ == "__main__":
    main()
