#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试密码套件配置的脚本
用于验证为什么设置了!CHACHA20但仍然出现TLS_CHACHA20_POLY1305_SHA256
"""

import pycurl
import sys
import ssl
from io import BytesIO

def test_cipher_suite_configuration():
    """测试密码套件配置"""
    print("=== 密码套件配置测试 ===")
    
    # 检查pycurl和libcurl版本
    print(f"PyCURL版本: {pycurl.version}")
    print(f"libcurl版本: {pycurl.version_info()}")
    print()
    
    # 测试不同的密码套件配置
    test_configs = [
        {
            "name": "当前配置 (包含!CHACHA20)",
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20"
        },
        {
            "name": "明确排除CHACHA20相关套件",
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20:!TLS_CHACHA20_POLY1305_SHA256"
        },
        {
            "name": "只允许AES套件",
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!AES128:!CHACHA20:!TLS_CHACHA20_POLY1305_SHA256"
        },
        {
            "name": "使用OpenSSL格式排除",
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:-CHACHA20:-TLS_CHACHA20_POLY1305_SHA256"
        }
    ]
    
    # 测试URL (使用一个支持TLS 1.3的HTTPS网站)
    test_url = "https://www.google.com"
    
    for config in test_configs:
        print(f"测试配置: {config['name']}")
        print(f"密码套件: {config['ciphers']}")
        
        try:
            # 创建curl对象
            curl = pycurl.Curl()
            
            # 设置基本选项
            curl.setopt(pycurl.URL, test_url)
            curl.setopt(pycurl.FOLLOWLOCATION, 1)
            curl.setopt(pycurl.TIMEOUT, 10)
            curl.setopt(pycurl.CONNECTTIMEOUT, 5)
            
            # 设置SSL选项
            curl.setopt(pycurl.SSLVERSION, pycurl.SSLVERSION_TLSv1_2)
            curl.setopt(pycurl.SSL_CIPHER_LIST, config['ciphers'])
            curl.setopt(pycurl.SSL_VERIFYPEER, 0)  # 跳过证书验证以便测试
            curl.setopt(pycurl.SSL_VERIFYHOST, 0)
            
            # 设置响应处理
            response_buffer = BytesIO()
            curl.setopt(pycurl.WRITEFUNCTION, response_buffer.write)
            
            # 执行请求
            curl.perform()
            
            # 获取SSL信息
            try:
                ssl_version = curl.getinfo(pycurl.SSLVERSION)
                print(f"  SSL版本: {ssl_version}")
                
                # 尝试获取密码套件信息
                try:
                    cipher_used = curl.getinfo(pycurl.SSL_CIPHER)
                    print(f"  使用的密码套件: {cipher_used}")
                    
                    # 检查是否使用了CHACHA20
                    if 'CHACHA20' in cipher_used.upper():
                        print(f"  ⚠️  警告: 仍然使用了CHACHA20相关套件: {cipher_used}")
                    else:
                        print(f"  ✅ 成功: 未使用CHACHA20相关套件")
                except:
                    print(f"  无法获取密码套件信息 (可能使用了TLS 1.3)")
                    
            except Exception as e:
                print(f"  无法获取SSL信息: {e}")
            
            print(f"  响应状态码: {curl.getinfo(pycurl.RESPONSE_CODE)}")
            print()
            
        except Exception as e:
            print(f"  错误: {e}")
            print()
        finally:
            if 'curl' in locals():
                curl.close()

def test_openssl_cipher_support():
    """测试OpenSSL支持的密码套件"""
    print("=== OpenSSL密码套件支持测试 ===")
    
    try:
        # 获取OpenSSL版本
        ssl_context = ssl.create_default_context()
        print(f"OpenSSL版本: {ssl.OPENSSL_VERSION}")
        
        # 测试可用的密码套件
        print("\n可用的密码套件:")
        ciphers = ssl_context.get_ciphers()
        for cipher in ciphers:
            if 'CHACHA20' in cipher['name'].upper():
                print(f"  CHACHA20相关: {cipher['name']} - {cipher['description']}")
        
        print(f"\n总共支持的密码套件数量: {len(ciphers)}")
        
    except Exception as e:
        print(f"OpenSSL测试失败: {e}")

def test_libcurl_cipher_behavior():
    """测试libcurl的密码套件行为"""
    print("=== libcurl密码套件行为测试 ===")
    
    # 测试不同的排除语法
    exclusion_syntaxes = [
        "!CHACHA20",
        "!TLS_CHACHA20_POLY1305_SHA256", 
        "-CHACHA20",
        "-TLS_CHACHA20_POLY1305_SHA256",
        "!CHACHA20:!TLS_CHACHA20_POLY1305_SHA256",
        "-CHACHA20:-TLS_CHACHA20_POLY1305_SHA256"
    ]
    
    base_ciphers = "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384"
    
    for syntax in exclusion_syntaxes:
        print(f"\n测试排除语法: {syntax}")
        full_cipher_list = f"{base_ciphers}:{syntax}"
        print(f"完整密码套件列表: {full_cipher_list}")
        
        try:
            curl = pycurl.Curl()
            curl.setopt(pycurl.URL, "https://httpbin.org/get")
            curl.setopt(pycurl.SSLVERSION, pycurl.SSLVERSION_TLSv1_2)
            curl.setopt(pycurl.SSL_CIPHER_LIST, full_cipher_list)
            curl.setopt(pycurl.SSL_VERIFYPEER, 0)
            curl.setopt(pycurl.SSL_VERIFYHOST, 0)
            curl.setopt(pycurl.TIMEOUT, 5)
            
            response_buffer = BytesIO()
            curl.setopt(pycurl.WRITEFUNCTION, response_buffer.write)
            
            curl.perform()
            
            try:
                cipher_used = curl.getinfo(pycurl.SSL_CIPHER)
                print(f"  实际使用的密码套件: {cipher_used}")
                
                if 'CHACHA20' in cipher_used.upper():
                    print(f"  ❌ 失败: 仍然使用了CHACHA20")
                else:
                    print(f"  ✅ 成功: 未使用CHACHA20")
            except:
                print(f"  无法获取密码套件信息")
                
        except Exception as e:
            print(f"  错误: {e}")
        finally:
            if 'curl' in locals():
                curl.close()

if __name__ == "__main__":
    print("密码套件配置问题诊断工具")
    print("=" * 50)
    
    test_cipher_suite_configuration()
    test_openssl_cipher_support()
    test_libcurl_cipher_behavior()
    
    print("\n=== 诊断完成 ===")
    print("如果仍然出现TLS_CHACHA20_POLY1305_SHA256，可能的原因:")
    print("1. libcurl版本不支持!CHACHA20语法")
    print("2. 需要使用更具体的排除语法")
    print("3. TLS 1.3的密码套件处理方式不同")
    print("4. 服务器强制使用CHACHA20套件")