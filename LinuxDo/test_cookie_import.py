#!/usr/bin/env python3
"""
Cookie 导入工具测试脚本
"""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cookie_import import UnifiedCookieImporter


def test_parse_json_object():
    """测试 JSON 对象格式解析"""
    print("测试 1: JSON 对象格式")
    importer = UnifiedCookieImporter()

    cookie_input = '{"_t": "token123", "_forum_session": "session456"}'
    result = importer.parse_cookies(cookie_input)

    assert result is not None, "解析失败"
    assert result['_t'] == 'token123', "_t 值错误"
    assert result['_forum_session'] == 'session456', "_forum_session 值错误"

    print("✅ 通过")


def test_parse_json_array():
    """测试 JSON 数组格式解析"""
    print("\n测试 2: JSON 数组格式")
    importer = UnifiedCookieImporter()

    cookie_input = '[{"name": "_t", "value": "token123"}, {"name": "_forum_session", "value": "session456"}]'
    result = importer.parse_cookies(cookie_input)

    assert result is not None, "解析失败"
    assert result['_t'] == 'token123', "_t 值错误"
    assert result['_forum_session'] == 'session456', "_forum_session 值错误"

    print("✅ 通过")


def test_parse_key_value_semicolon():
    """测试键值对格式 (分号分隔)"""
    print("\n测试 3: 键值对格式 (分号)")
    importer = UnifiedCookieImporter()

    cookie_input = '_t=token123; _forum_session=session456; cf_clearance=cf789'
    result = importer.parse_cookies(cookie_input)

    assert result is not None, "解析失败"
    assert result['_t'] == 'token123', "_t 值错误"
    assert result['_forum_session'] == 'session456', "_forum_session 值错误"
    assert result['cf_clearance'] == 'cf789', "cf_clearance 值错误"

    print("✅ 通过")


def test_parse_key_value_newline():
    """测试键值对格式 (换行分隔)"""
    print("\n测试 4: 键值对格式 (换行)")
    importer = UnifiedCookieImporter()

    cookie_input = '''_t=token123
_forum_session=session456
cf_clearance=cf789'''
    result = importer.parse_cookies(cookie_input)

    assert result is not None, "解析失败"
    assert result['_t'] == 'token123', "_t 值错误"
    assert result['_forum_session'] == 'session456', "_forum_session 值错误"
    assert result['cf_clearance'] == 'cf789', "cf_clearance 值错误"

    print("✅ 通过")


def test_parse_netscape_format():
    """测试 Netscape 格式解析"""
    print("\n测试 5: Netscape 格式")
    importer = UnifiedCookieImporter()

    cookie_input = '''# Netscape HTTP Cookie File
.linux.do	TRUE	/	FALSE	0	_t	token123
.linux.do	TRUE	/	FALSE	0	_forum_session	session456'''
    result = importer.parse_cookies(cookie_input)

    assert result is not None, "解析失败"
    assert result['_t'] == 'token123', "_t 值错误"
    assert result['_forum_session'] == 'session456', "_forum_session 值错误"

    print("✅ 通过")


def test_detect_linuxdo():
    """测试 LinuxDo 站点检测"""
    print("\n测试 6: LinuxDo 站点检测")
    importer = UnifiedCookieImporter()

    cookies = {'_t': 'token123', '_forum_session': 'session456'}
    detected = importer.detect_site(cookies)

    assert detected == 'linuxdo', f"检测错误: {detected}"

    print("✅ 通过")


def test_detect_zuanke8():
    """测试赚客吧站点检测"""
    print("\n测试 7: 赚客吧站点检测")
    importer = UnifiedCookieImporter()

    # 测试 htVD 前缀
    cookies = {'htVD_2132_saltkey': 'salt123', 'htVD_2132_auth': 'auth456'}
    detected = importer.detect_site(cookies)
    assert detected == 'zuanke8', f"检测错误 (htVD): {detected}"

    # 测试 ki1e 前缀 (用户实际情况)
    cookies = {'ki1e_2132_saltkey': 'salt123', 'ki1e_2132_auth': 'auth456'}
    detected = importer.detect_site(cookies)
    assert detected == 'zuanke8', f"检测错误 (ki1e): {detected}"

    # 测试任意前缀
    cookies = {'test_2132_saltkey': 'salt123', 'test_2132_auth': 'auth456'}
    detected = importer.detect_site(cookies)
    assert detected == 'zuanke8', f"检测错误 (test): {detected}"

    print("✅ 通过")


def test_validate_cookies_linuxdo():
    """测试 LinuxDo cookies 验证"""
    print("\n测试 8: LinuxDo cookies 验证")
    importer = UnifiedCookieImporter()

    # 完整 cookies
    cookies = {'_t': 'token', '_forum_session': 'session', 'cf_clearance': 'cf'}
    is_valid, found, missing = importer.validate_cookies(cookies, 'linuxdo')

    assert is_valid, "验证失败"
    assert len(found) == 3, f"找到数量错误: {found}"
    assert len(missing) == 0, f"缺失检测错误: {missing}"

    # 部分 cookies
    cookies = {'_t': 'token'}
    is_valid, found, missing = importer.validate_cookies(cookies, 'linuxdo')

    assert is_valid, "应该有效 (至少有 _t)"
    assert len(found) == 1, f"找到数量错误: {found}"
    assert len(missing) == 2, f"缺失数量错误: {missing}"

    print("✅ 通过")


def test_sites_config():
    """测试站点配置"""
    print("\n测试 9: 站点配置")

    sites = UnifiedCookieImporter.SITES

    assert 'linuxdo' in sites, "LinuxDo 配置缺失"
    assert 'zuanke8' in sites, "赚客吧配置缺失"
    assert 'xianbao' in sites, "线报屋配置缺失"

    for site_key, site_info in sites.items():
        assert 'name' in site_info, f"{site_key} 缺少 name"
        assert 'domains' in site_info, f"{site_key} 缺少 domains"
        assert 'important_cookies' in site_info, f"{site_key} 缺少 important_cookies"
        assert 'cookie_file' in site_info, f"{site_key} 缺少 cookie_file"

    print("✅ 通过")


def test_mixed_format_json_array():
    """测试混合格式 JSON 数组 (Name/Value 大写)"""
    print("\n测试 10: 混合格式 JSON 数组")
    importer = UnifiedCookieImporter()

    # 浏览器扩展可能用大写字段
    cookie_input = '[{"Name": "_t", "Value": "token123"}, {"name": "_forum_session", "value": "session456"}]'
    result = importer.parse_cookies(cookie_input)

    assert result is not None, "解析失败"
    assert '_t' in result, "_t 缺失"
    assert '_forum_session' in result, "_forum_session 缺失"

    print("✅ 通过")


def test_zuanke8_prefix_variations():
    """测试赚客吧不同前缀的验证"""
    print("\n测试 11: 赚客吧前缀变化")
    importer = UnifiedCookieImporter()

    # ki1e 前缀 (用户实际情况)
    cookies = {'ki1e_2132_saltkey': 'salt', 'ki1e_2132_auth': 'auth'}
    is_valid, found, missing = importer.validate_cookies(cookies, 'zuanke8')
    assert is_valid, "ki1e 前缀验证失败"
    assert len(found) == 2, f"找到数量错误: {found}"
    assert 'ki1e_2132_saltkey' in found[0], "saltkey 匹配错误"
    assert 'ki1e_2132_auth' in found[1], "auth 匹配错误"

    # htVD 前缀
    cookies = {'htVD_2132_saltkey': 'salt', 'htVD_2132_auth': 'auth'}
    is_valid, found, missing = importer.validate_cookies(cookies, 'zuanke8')
    assert is_valid, "htVD 前缀验证失败"
    assert len(found) == 2, f"找到数量错误: {found}"

    # 混合前缀 (理论上不会出现,但也应该支持)
    cookies = {'ki1e_2132_saltkey': 'salt', 'htVD_2132_auth': 'auth'}
    is_valid, found, missing = importer.validate_cookies(cookies, 'zuanke8')
    assert is_valid, "混合前缀验证失败"

    print("✅ 通过")


def run_all_tests():
    """运行所有测试"""
    print("=" * 50)
    print("🧪 Cookie 导入工具测试")
    print("=" * 50)

    tests = [
        test_parse_json_object,
        test_parse_json_array,
        test_parse_key_value_semicolon,
        test_parse_key_value_newline,
        test_parse_netscape_format,
        test_detect_linuxdo,
        test_detect_zuanke8,
        test_validate_cookies_linuxdo,
        test_sites_config,
        test_mixed_format_json_array,
        test_zuanke8_prefix_variations,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"❌ 失败: {e}")
            failed += 1
        except Exception as e:
            print(f"❌ 错误: {e}")
            failed += 1

    print("\n" + "=" * 50)
    print(f"测试结果: {passed} 通过, {failed} 失败")
    print("=" * 50)

    if failed == 0:
        print("\n🎉 所有测试通过!")
        return 0
    else:
        print(f"\n⚠️  有 {failed} 个测试失败")
        return 1


if __name__ == "__main__":
    sys.exit(run_all_tests())
