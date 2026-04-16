#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Check topic status"""
import sys
from linuxdo.api_scraper import LinuxDoAPIClient

def check_topic(topic_id):
    client = LinuxDoAPIClient()
    
    # Ensure client is initialized
    if not client.check_login_status():
        print("❌ 未登录")
        return False
    
    try:
        url = f'https://linux.do/t/{topic_id}.json'
        resp = client._make_request('GET', url)
        
        print(f"\n{'='*60}")
        print(f"主题 {topic_id} 状态检查")
        print(f"{'='*60}")
        print(f"HTTP状态: {resp.status_code}")
        
        if resp.status_code == 200:
            data = resp.json()
            print(f"✅ 主题存在")
            print(f"标题: {data.get('title', 'N/A')}")
            print(f"已锁定: {'是' if data.get('closed', False) else '否'}")
            print(f"已归档: {'是' if data.get('archived', False) else '否'}")
            print(f"可见性: {data.get('visible', True)}")
            print(f"帖子数: {data.get('posts_count', 0)}")
            
            # Check if can reply
            details = data.get('details', {})
            can_reply = details.get('can_reply_as_new_topic', True)
            print(f"可以回复: {'是' if can_reply else '否'}")
            
            return True
        elif resp.status_code == 404:
            print(f"❌ 主题不存在")
            return False
        elif resp.status_code == 403:
            if client.is_cloudflare_challenge(resp):
                print(f"❌ Cloudflare 质询拦截")
            else:
                print(f"❌ 无权限访问")
            return False
        else:
            print(f"⚠️  未知状态: {resp.status_code}")
            print(f"响应: {resp.text[:200]}")
            return False
            
    except Exception as e:
        print(f"❌ 检查失败: {e}")
        return False

if __name__ == '__main__':
    topic_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1084955
    check_topic(topic_id)
