#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检查当前请求头配置"""
import sys
from linuxdo.api_scraper import LinuxDoAPIClient

def check_headers():
    client = LinuxDoAPIClient()
    
    # 触发session初始化
    client.check_login_status()
    
    print("\n" + "="*70)
    print("📋 当前请求头配置")
    print("="*70)
    
    # Check if session exists
    if not client.session:
        print("❌ Session未初始化")
        return
    
    print("\n🔍 Session Headers:")
    for key, value in client.session.headers.items():
        # 隐藏敏感信息
        if key.lower() in ['authorization', 'x-csrf-token', 'cookie']:
            value = f"{value[:20]}..." if len(value) > 20 else value
        print(f"  {key}: {value}")
    
    print("\n🔍 Session Cookies:")
    if hasattr(client.session, 'cookies') and client.session.cookies:
        try:
            for name, value in client.session.cookies.items():
                print(f"  {name}: {str(value)[:20]}...")
        except:
            print(f"  Cookie数量: {len(client.session.cookies)}")
    else:
        print("  (无Cookie)")
    
    print("\n💡 建议的浏览器请求头（绕过CF）:")
    recommended = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'DNT': '1',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none',
        'Sec-Fetch-User': '?1',
        'Cache-Control': 'max-age=0',
    }
    
    for key, value in recommended.items():
        print(f"  {key}: {value}")
    
    print("\n" + "="*70)

if __name__ == '__main__':
    check_headers()
