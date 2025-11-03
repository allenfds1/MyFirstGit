#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
测试脚本
用于验证example_app.py是否能正常运行
"""

import subprocess
import time
import requests
import sys
import signal

def run_test():
    print("开始测试应用...")
    
    # 启动应用服务器
    server_process = subprocess.Popen(
        [sys.executable, "example_app.py"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    
    # 等待服务器启动
    print("等待服务器启动...")
    time.sleep(2)
    
    try:
        # 发送请求测试服务器
        response = requests.get("http://localhost:8000", timeout=5)
        response.raise_for_status()  # 如果状态码不是200，抛出异常
        
        # 检查响应内容
        data = response.json()
        print("测试成功！服务器返回:")
        print(f"- 状态码: {response.status_code}")
        print(f"- 消息: {data.get('message')}")
        print(f"- 时间戳: {data.get('timestamp')}")
        print(f"- 服务器信息: {data.get('server_info')}")
        
        return True
        
    except Exception as e:
        print(f"测试失败: {e}")
        # 获取服务器错误输出
        stderr_output = server_process.stderr.read().decode('utf-8') if server_process.stderr else ""
        if stderr_output:
            print(f"服务器错误输出:\n{stderr_output}")
        return False
    
    finally:
        # 终止服务器进程
        print("停止测试服务器...")
        try:
            # 发送终止信号
            server_process.send_signal(signal.SIGINT)
            # 等待进程终止，最多等待3秒
            server_process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            # 如果进程没有在超时时间内终止，强制终止
            server_process.kill()

if __name__ == "__main__":
    # 检查是否安装了requests库
    try:
        import requests
    except ImportError:
        print("错误: 缺少requests库。请先安装: pip install requests")
        sys.exit(1)
    
    success = run_test()
    if success:
        print("\n应用测试通过，可以进行后续的Git上传和部署操作。")
    else:
        print("\n应用测试失败，请检查代码后再进行后续操作。")
        sys.exit(1)