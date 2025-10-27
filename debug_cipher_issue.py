#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
调试密码套件问题的脚本
模拟您遇到的具体情况
"""

import pycurl
import sys
from io import BytesIO

def debug_cipher_issue():
    """调试密码套件问题"""
    print("=== 调试密码套件问题 ===")
    
    # 模拟您的代码配置
    print("模拟您的代码配置:")
    print("SUPPORT_CIPHERS = \"ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20\"")
    print("self.__curl.setopt(pycurl.SSLVERSION, pycurl.SSLVERSION_TLSv1_2)")
    print()
    
    # 测试不同的场景
    test_scenarios = [
        {
            "name": "场景1: 强制TLS 1.2 + 您的密码套件配置",
            "ssl_version": pycurl.SSLVERSION_TLSv1_2,
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20"
        },
        {
            "name": "场景2: 允许TLS 1.2和1.3 + 您的密码套件配置",
            "ssl_version": pycurl.SSLVERSION_TLSv1_2,
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20"
        },
        {
            "name": "场景3: 强制TLS 1.2 + 更严格的密码套件配置",
            "ssl_version": pycurl.SSLVERSION_TLSv1_2,
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20:!TLS_CHACHA20_POLY1305_SHA256"
        }
    ]
    
    # 测试URL
    test_urls = [
        "https://www.google.com",
        "https://httpbin.org/get",
        "https://example.com"
    ]
    
    for scenario in test_scenarios:
        print(f"\\n{scenario['name']}")
        print(f"SSL版本: {scenario['ssl_version']}")
        print(f"密码套件: {scenario['ciphers']}")
        print("-" * 60)
        
        for url in test_urls:
            print(f"\\n测试URL: {url}")
            
            try:
                curl = pycurl.Curl()
                curl.setopt(pycurl.URL, url)
                curl.setopt(pycurl.FOLLOWLOCATION, 1)
                curl.setopt(pycurl.TIMEOUT, 10)
                curl.setopt(pycurl.CONNECTTIMEOUT, 5)
                
                # 设置SSL选项
                curl.setopt(pycurl.SSLVERSION, scenario['ssl_version'])
                curl.setopt(pycurl.SSL_CIPHER_LIST, scenario['ciphers'])
                curl.setopt(pycurl.SSL_VERIFYPEER, 0)
                curl.setopt(pycurl.SSL_VERIFYHOST, 0)
                
                # 设置响应处理
                response_buffer = BytesIO()
                curl.setopt(pycurl.WRITEFUNCTION, response_buffer.write)
                
                # 执行请求
                curl.perform()
                
                # 获取连接信息
                try:
                    ssl_version = curl.getinfo(pycurl.SSLVERSION)
                    print(f"  实际SSL版本: {ssl_version}")
                    
                    # 尝试获取密码套件
                    try:
                        cipher_used = curl.getinfo(pycurl.SSL_CIPHER)
                        print(f"  使用的密码套件: {cipher_used}")
                        
                        if 'CHACHA20' in cipher_used.upper():
                            print(f"  ❌ 问题: 使用了CHACHA20相关套件!")
                        else:
                            print(f"  ✅ 正常: 未使用CHACHA20相关套件")
                    except:
                        print(f"  无法获取密码套件信息")
                        
                except Exception as e:
                    print(f"  无法获取SSL信息: {e}")
                
                print(f"  响应状态码: {curl.getinfo(pycurl.RESPONSE_CODE)}")
                
            except Exception as e:
                print(f"  连接失败: {e}")
            finally:
                if 'curl' in locals():
                    curl.close()

def test_tls13_behavior():
    """测试TLS 1.3的行为"""
    print("\\n=== TLS 1.3 行为测试 ===")
    print("注意: TLS 1.3的密码套件处理方式与TLS 1.2不同")
    print("TLS 1.3中，密码套件选择主要由服务器决定")
    print()
    
    # 测试允许TLS 1.3的情况
    try:
        curl = pycurl.Curl()
        curl.setopt(pycurl.URL, "https://www.google.com")
        curl.setopt(pycurl.FOLLOWLOCATION, 1)
        curl.setopt(pycurl.TIMEOUT, 10)
        curl.setopt(pycurl.CONNECTTIMEOUT, 5)
        
        # 不限制SSL版本，允许TLS 1.3
        curl.setopt(pycurl.SSL_CIPHER_LIST, "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20")
        curl.setopt(pycurl.SSL_VERIFYPEER, 0)
        curl.setopt(pycurl.SSL_VERIFYHOST, 0)
        
        response_buffer = BytesIO()
        curl.setopt(pycurl.WRITEFUNCTION, response_buffer.write)
        
        curl.perform()
        
        try:
            ssl_version = curl.getinfo(pycurl.SSLVERSION)
            print(f"SSL版本: {ssl_version}")
            
            if ssl_version >= 4:  # TLS 1.3
                print("  ⚠️  使用了TLS 1.3，密码套件选择可能不受客户端控制")
                print("  在TLS 1.3中，服务器可能会选择CHACHA20套件")
            
        except Exception as e:
            print(f"无法获取SSL版本: {e}")
            
    except Exception as e:
        print(f"TLS 1.3测试失败: {e}")
    finally:
        if 'curl' in locals():
            curl.close()

if __name__ == "__main__":
    print("密码套件问题调试工具")
    print("=" * 50)
    
    debug_cipher_issue()
    test_tls13_behavior()
    
    print("\\n=== 调试完成 ===")
    print("\\n可能的原因分析:")
    print("1. 如果服务器支持TLS 1.3，可能会忽略客户端的密码套件限制")
    print("2. 某些服务器可能强制使用CHACHA20套件")
    print("3. libcurl版本可能对密码套件排除语法的支持有限")
    print("4. TLS 1.3的密码套件选择机制与TLS 1.2不同")