#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模拟您看到的密码套件列表情况
"""

import pycurl
import ssl
import subprocess
from io import BytesIO

def simulate_cipher_list_display():
    """模拟密码套件列表的显示"""
    print("=== 模拟密码套件列表显示 ===")
    
    # 您看到的密码套件列表
    cipher_suites = [
        "TLS_AES_256_GCM_SHA384 (0x1302)",
        "TLS_CHACHA20_POLY1305_SHA256 (0x1303)",  # 这是您担心的问题
        "TLS_AES_128_GCM_SHA256 (0x1301)",
        "TLS_ECDHE_ECDSA_WITH_AES_256_CCM (0xc0ad)",
        "TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384 (0xc030)",
        "TLS_EMPTY_RENEGOTIATION_INFO_SCSV (0x00ff)"
    ]
    
    print("您看到的密码套件列表:")
    print("Cipher Suites (6 suites)")
    for suite in cipher_suites:
        print(f"    Cipher Suite: {suite}")
    
    print("\\n分析:")
    print("1. TLS_AES_256_GCM_SHA384 (0x1302) - TLS 1.3套件")
    print("2. TLS_CHACHA20_POLY1305_SHA256 (0x1303) - TLS 1.3套件 ⚠️")
    print("3. TLS_AES_128_GCM_SHA256 (0x1301) - TLS 1.3套件")
    print("4. TLS_ECDHE_ECDSA_WITH_AES_256_CCM (0xc0ad) - TLS 1.2套件")
    print("5. TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384 (0xc030) - TLS 1.2套件")
    print("6. TLS_EMPTY_RENEGOTIATION_INFO_SCSV (0x00ff) - 重协商信息")
    
    print("\\n关键问题:")
    print("- TLS_CHACHA20_POLY1305_SHA256 是 TLS 1.3 的密码套件")
    print("- 您的代码设置了 SSLVERSION_TLSv1_2，但服务器可能协商到 TLS 1.3")
    print("- TLS 1.3 的密码套件选择机制与 TLS 1.2 不同")

def test_actual_connection():
    """测试实际连接使用的密码套件"""
    print("\\n=== 测试实际连接 ===")
    
    # 使用您的配置
    ciphers = "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20"
    
    print(f"配置的密码套件: {ciphers}")
    print("强制使用 TLS 1.2")
    
    try:
        curl = pycurl.Curl()
        curl.setopt(pycurl.URL, "https://www.google.com")
        curl.setopt(pycurl.SSLVERSION, pycurl.SSLVERSION_TLSv1_2)
        curl.setopt(pycurl.SSL_CIPHER_LIST, ciphers)
        curl.setopt(pycurl.SSL_VERIFYPEER, 0)
        curl.setopt(pycurl.SSL_VERIFYHOST, 0)
        curl.setopt(pycurl.TIMEOUT, 10)
        
        response_buffer = BytesIO()
        curl.setopt(pycurl.WRITEFUNCTION, response_buffer.write)
        
        curl.perform()
        
        # 获取实际使用的SSL信息
        try:
            ssl_version = curl.getinfo(pycurl.SSLVERSION)
            print(f"实际SSL版本: {ssl_version}")
            
            if ssl_version == 6:  # TLS 1.2
                print("✅ 成功使用 TLS 1.2")
            elif ssl_version >= 4:  # TLS 1.3
                print("⚠️  意外使用了 TLS 1.3")
            
            # 尝试获取密码套件
            try:
                cipher_used = curl.getinfo(pycurl.SSL_CIPHER)
                print(f"使用的密码套件: {cipher_used}")
                
                if 'CHACHA20' in cipher_used.upper():
                    print("❌ 问题: 使用了CHACHA20套件")
                else:
                    print("✅ 正常: 未使用CHACHA20套件")
            except:
                print("无法获取密码套件信息")
                
        except Exception as e:
            print(f"无法获取SSL信息: {e}")
        
        print(f"响应状态码: {curl.getinfo(pycurl.RESPONSE_CODE)}")
        
    except Exception as e:
        print(f"连接失败: {e}")
    finally:
        if 'curl' in locals():
            curl.close()

def test_with_openssl_s_client():
    """使用OpenSSL s_client测试"""
    print("\\n=== 使用OpenSSL s_client测试 ===")
    
    try:
        # 使用OpenSSL s_client测试连接
        cmd = [
            "openssl", "s_client", "-connect", "www.google.com:443",
            "-tls1_2", "-cipher", "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20",
            "-quiet"
        ]
        
        result = subprocess.run(cmd, input="\\n", text=True, capture_output=True, timeout=10)
        
        if result.returncode == 0:
            print("OpenSSL s_client 连接成功")
            # 从输出中查找密码套件信息
            lines = result.stderr.split('\\n')
            for line in lines:
                if 'Cipher' in line and ':' in line:
                    print(f"密码套件: {line.strip()}")
                    if 'CHACHA20' in line.upper():
                        print("❌ 问题: 使用了CHACHA20套件")
                    else:
                        print("✅ 正常: 未使用CHACHA20套件")
                    break
        else:
            print(f"OpenSSL s_client 失败: {result.stderr}")
            
    except subprocess.TimeoutExpired:
        print("OpenSSL s_client 超时")
    except Exception as e:
        print(f"OpenSSL s_client 错误: {e}")

if __name__ == "__main__":
    print("密码套件列表模拟工具")
    print("=" * 50)
    
    simulate_cipher_list_display()
    test_actual_connection()
    test_with_openssl_s_client()
    
    print("\\n=== 总结 ===")
    print("如果您看到TLS_CHACHA20_POLY1305_SHA256出现在密码套件列表中，")
    print("可能的原因是:")
    print("1. 服务器协商到了TLS 1.3，而不是TLS 1.2")
    print("2. TLS 1.3的密码套件选择不受客户端SSL_CIPHER_LIST完全控制")
    print("3. 需要同时限制TLS版本和密码套件")
    print("4. 某些服务器可能强制使用特定的密码套件")