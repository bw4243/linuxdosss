#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检查Cloudflare质询"""
import sys
from linuxdo.api_scraper import LinuxDoAPIClient

def check_cf_challenge(topic_id):
    client = LinuxDoAPIClient()
    
    # 确保登录
    if not client.check_login_status():
        print("❌ 未登录")
        return

    if not client.has_valid_auth_cookies(require_cf_clearance=True):
        print("⚠️  当前缺少 cf_clearance，写接口大概率会被 Cloudflare 拦截")
    
    print("\n" + "="*70)
    print(f"🔍 检查主题 {topic_id} 的CF质询状态")
    print("="*70)
    
    # 尝试访问主题
    try:
        url = f'https://linux.do/t/{topic_id}.json'
        print(f"\n📡 请求: {url}")
        
        resp = client._make_request('GET', url)
        
        print(f"\n📊 响应状态:")
        print(f"  HTTP状态码: {resp.status_code}")
        
        # 检查CF质询特征
        cf_mitigated = resp.headers.get('cf-mitigated', None)
        cf_ray = resp.headers.get('cf-ray', None)
        
        print(f"\n🛡️  Cloudflare Headers:")
        print(f"  cf-mitigated: {cf_mitigated if cf_mitigated else '(无)'}")
        print(f"  cf-ray: {cf_ray if cf_ray else '(无)'}")
        
        # 检查是否是CF质询
        if client.is_cloudflare_challenge(resp):
            print(f"\n⚠️  检测到 Cloudflare 质询！")
            print(f"  这是5秒盾拦截，需要手动过盾")
            print(f"\n💡 解决方案:")
            print(f"  1. 在浏览器访问: https://linux.do/challenge")
            print(f"  2. 完成质询后，cf_clearance cookie会更新")
            print(f"  3. 重新运行测试")
            return False
        elif resp.status_code == 403:
            print(f"\n❌ 403 Forbidden")
            print(f"  可能原因:")
            print(f"  - CF质询但header未返回")
            print(f"  - 真实的权限限制")
            print(f"  - cf_clearance cookie过期")
            
            # 显示响应内容片段
            if resp.text:
                text_preview = resp.text[:500]
                if 'challenge' in text_preview.lower() or 'cloudflare' in text_preview.lower():
                    print(f"\n  响应内容包含 'challenge/cloudflare'，很可能是CF质询")
            return False
        elif resp.status_code == 200:
            print(f"\n✅ 访问成功！没有CF质询")
            
            # 显示主题信息
            try:
                data = resp.json()
                print(f"\n📄 主题信息:")
                print(f"  标题: {data.get('title', 'N/A')}")
                print(f"  帖子数: {data.get('posts_count', 0)}")
                print(f"  已锁定: {'是' if data.get('closed', False) else '否'}")
            except:
                pass
            return True
        else:
            print(f"\n⚠️  未知状态码: {resp.status_code}")
            return False
            
    except Exception as e:
        print(f"\n❌ 请求失败: {e}")
        return False

if __name__ == '__main__':
    topic_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1084955
    check_cf_challenge(topic_id)
