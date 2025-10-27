#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
专门测试TLS 1.2密码套件配置的脚本
"""

import pycurl
import sys
from io import BytesIO

def test_tls12_cipher_configuration():
    """测试TLS 1.2的密码套件配置"""
    print("=== TLS 1.2 密码套件配置测试 ===")
    
    # 强制使用TLS 1.2
    print(f"PyCURL版本: {pycurl.version}")
    print(f"libcurl版本: {pycurl.version_info()}")
    print()
    
    # 测试不同的密码套件配置
    test_configs = [
        {
            "name": "原始配置",
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20"
        },
        {
            "name": "明确排除TLS_CHACHA20_POLY1305_SHA256",
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!TLS_CHACHA20_POLY1305_SHA256"
        },
        {
            "name": "排除所有CHACHA20变体",
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20:!TLS_CHACHA20_POLY1305_SHA256:!ECDHE-ECDSA-CHACHA20-POLY1305:!ECDHE-RSA-CHACHA20-POLY1305"
        },
        {
            "name": "只允许AES套件",
            "ciphers": "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384"
        }
    ]
    
    # 使用一个支持TLS 1.2的测试网站
    test_url = "https://httpbin.org/get"
    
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
            
            # 强制使用TLS 1.2
            curl.setopt(pycurl.SSLVERSION, pycurl.SSLVERSION_TLSv1_2)
            curl.setopt(pycurl.SSL_CIPHER_LIST, config['ciphers'])
            curl.setopt(pycurl.SSL_VERIFYPEER, 0)  # 跳过证书验证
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
                except Exception as e:
                    print(f"  无法获取密码套件信息: {e}")
                    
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

def test_with_curl_command():
    """使用curl命令行工具测试密码套件配置"""
    print("=== 使用curl命令行测试 ===")
    
    import subprocess
    
    test_configs = [
        "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20",
        "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!TLS_CHACHA20_POLY1305_SHA256",
        "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384"
    ]
    
    for i, ciphers in enumerate(test_configs, 1):
        print(f"测试配置 {i}: {ciphers}")
        
        try:
            # 使用curl命令行工具测试
            cmd = [
                "curl", "-s", "-v", "--tlsv1.2", 
                "--ciphers", ciphers,
                "--insecure",
                "https://httpbin.org/get"
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            
            if result.returncode == 0:
                # 从stderr中提取SSL信息
                stderr_lines = result.stderr.split('\n')
                cipher_info = None
                ssl_version_info = None
                
                for line in stderr_lines:
                    if 'SSL connection using' in line:
                        cipher_info = line
                    elif 'SSL version' in line:
                        ssl_version_info = line
                
                if cipher_info:
                    print(f"  {cipher_info}")
                    if 'CHACHA20' in cipher_info.upper():
                        print(f"  ⚠️  警告: 仍然使用了CHACHA20相关套件")
                    else:
                        print(f"  ✅ 成功: 未使用CHACHA20相关套件")
                else:
                    print(f"  无法获取密码套件信息")
                    
                if ssl_version_info:
                    print(f"  {ssl_version_info}")
                    
            else:
                print(f"  curl命令失败: {result.stderr}")
                
        except subprocess.TimeoutExpired:
            print(f"  超时")
        except Exception as e:
            print(f"  错误: {e}")
        
        print()

if __name__ == "__main__":
    print("TLS 1.2 密码套件配置测试")
    print("=" * 50)
    
    test_tls12_cipher_configuration()
    test_with_curl_command()
    
    print("=== 测试完成 ===")