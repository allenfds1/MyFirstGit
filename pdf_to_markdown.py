#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PDF转Markdown工具
使用olmocr.pipeline将PDF文件转换为Markdown格式
"""

import os
import sys
import subprocess
import argparse
import time
from pathlib import Path
import requests
import socket


def check_server_connection(server_url):
    """
    检查与vLLM服务器的连接状态
    
    Args:
        server_url (str): vLLM服务器URL
    
    Returns:
        bool: 连接是否成功
    """
    print(f"检查与服务器的连接: {server_url}")
    
    # 检查服务器是否可访问
    try:
        # 尝试解析URL获取主机和端口
        from urllib.parse import urlparse
        parsed_url = urlparse(server_url)
        host = parsed_url.hostname or 'localhost'
        port = parsed_url.port or 8000
        
        # 使用socket检查端口是否开放
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(2)
            result = sock.connect_ex((host, port))
            if result != 0:
                print(f"错误: 无法连接到服务器 {host}:{port}")
                return False
        
        # 尝试访问模型列表端点
        models_url = f"{server_url}/v1/models" if not server_url.endswith('/v1') else f"{server_url}/models"
        try:
            response = requests.get(models_url, timeout=3)
            if response.status_code == 200:
                print(f"✅ 服务器连接成功，模型列表端点可访问")
                try:
                    models = response.json().get('data', [])
                    if models:
                        print(f"可用模型: {', '.join([model.get('id', '未知') for model in models])}")
                except:
                    print("获取模型列表时解析JSON失败，但服务器响应正常")
                return True
            else:
                print(f"⚠️  服务器返回非200状态码: {response.status_code}")
                print(f"响应内容: {response.text[:100]}...")
                
                # 尝试另一个常见的端点
                health_url = f"{server_url}/health" if not server_url.endswith('/health') else server_url
                try:
                    health_response = requests.get(health_url, timeout=3)
                    if health_response.status_code == 200:
                        print(f"✅ 服务器健康检查端点可访问")
                        return True
                except:
                    pass
                
                return False
        except requests.RequestException as e:
            print(f"⚠️  访问模型列表端点失败: {e}")
            # 端口开放但API访问失败，可能是服务器正在启动或API路径不同
            print("注意: 端口已开放，但API访问失败。服务器可能正在启动或使用不同的API路径。")
            return True  # 继续尝试，因为端口是开放的
    except Exception as e:
        print(f"检查服务器连接时发生错误: {e}")
        return False

def run_olmocr_pipeline(workspace_dir, server_url, pdf_path, model_name, force=False):
    """
    运行olmocr.pipeline将PDF转换为Markdown
    
    Args:
        workspace_dir (str): 工作空间目录
        server_url (str): vLLM服务器URL
        pdf_path (str): PDF文件路径
        model_name (str): 使用的模型名称
        force (bool): 是否强制重新处理
    """
    # 如果强制重新处理，删除done_flags目录中的标志文件
    if force:
        done_flags_dir = Path(workspace_dir) / 'done_flags'
        if done_flags_dir.exists():
            print(f"强制模式: 清除{done_flags_dir}目录中的完成标志文件...")
            for flag_file in done_flags_dir.glob('*.flag'):
                try:
                    flag_file.unlink()
                    print(f"  删除: {flag_file.name}")
                except Exception as e:
                    print(f"  删除{flag_file.name}时出错: {e}")
    # 检查服务器连接
    if not check_server_connection(server_url):
        print("警告: 服务器连接检查失败，但将继续尝试执行命令")
    
    # 确保路径存在
    workspace = Path(workspace_dir)
    pdf_file = Path(pdf_path)
    
    if not workspace.exists():
        print(f"创建工作空间目录: {workspace}")
        workspace.mkdir(parents=True, exist_ok=True)
    
    if not pdf_file.exists():
        print(f"错误: PDF文件不存在: {pdf_file}")
        return False
    
    print("\n等待3秒后开始转换...")
    time.sleep(3)
    
    # 构建命令
    command = [
        sys.executable,
        "-m", "olmocr.pipeline",
        str(workspace),
        "--server", server_url,
        "--model", model_name,  # 指定模型名称
        "--markdown",
        "--pdfs", str(pdf_file),
        "--verbose",  # 添加详细输出选项
        "--debug"  # 添加调试选项以获取更多信息
    ]
    
    # 如果PDF文件路径不是绝对路径，打印警告
    if not pdf_file.is_absolute():
        print(f"警告: PDF文件路径是相对路径: {pdf_file}")
        print(f"绝对路径: {pdf_file.resolve()}")
    
    # 检查PDF文件是否可读
    try:
        with open(pdf_file, 'rb') as f:
            print(f"PDF文件可正常读取，大小: {os.path.getsize(pdf_file) / 1024:.2f} KB")
    except Exception as e:
        print(f"警告: 检查PDF文件可读性时出错: {e}")
    
    print(f"执行命令: {' '.join(command)}")
    print("=== 开始转换 (实时输出) ===")
    
    try:
        # 使用Popen实时输出子进程的输出
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,  # 合并stdout和stderr
            text=True,
            bufsize=1  # 行缓冲
        )
        
        # 实时输出进程的输出
        all_output = []
        for line in iter(process.stdout.readline, ''):
            line = line.strip()
            print(line)
            all_output.append(line)
            
            # 检查是否有模型相关的错误
            if "GET /models HTTP/1.1" in line and "404 Not Found" in line:
                print("\n⚠️  警告: 检测到模型列表端点404错误")
                print("建议: 请确保vLLM服务器以OpenAI兼容模式运行")
            
            # 检查进度
            if "Processing page" in line or "Progress" in line:
                print(f"✓ {line}")
        
        # 等待进程结束
        process.wait()
        
        if process.returncode == 0:
            print("\n=== 转换成功! ===")
            
            # 查找生成的Markdown文件
            markdown_files = list(workspace.glob("**/*.md"))
            if markdown_files:
                print("\n生成的Markdown文件:")
                for md_file in markdown_files:
                    print(f"- {md_file}")
                    
                    # 显示文件的部分内容
                    try:
                        with open(md_file, 'r', encoding='utf-8') as f:
                            content_preview = f.read(500)
                            print(f"  内容预览: {content_preview[:100]}...")
                    except Exception as e:
                        print(f"  无法预览文件内容: {e}")
            else:
                print("\n未找到生成的Markdown文件，请检查工作空间")
            
            return True
        else:
            print(f"\n=== 转换失败! 错误代码: {process.returncode} ===")
            
            # 分析输出找出可能的问题
            error_output = '\n'.join([line for line in all_output if any(err in line.lower() for err in ['error', 'fail', 'exception', 'not found'])])
            if error_output:
                print("\n检测到的错误信息:")
                print(error_output)
            
            # 提供故障排除建议
            print("\n故障排除建议:")
            print("1. 确保vLLM服务器已正确启动 (python /root/start_vllm_server.py)")
            print("2. 检查服务器URL是否正确 (http://localhost:8000)")
            print("3. 确认8000端口未被其他进程占用")
            print("4. 检查PDF文件路径是否正确")
            
            return False
            
    except KeyboardInterrupt:
        print("\n用户中断，正在停止转换...")
        process.terminate()
        process.wait(timeout=5)
        if process.poll() is None:
            process.kill()
        print("转换已停止")
        return False
    except Exception as e:
        print(f"发生异常: {e}")
        return False


def main():
    """
    主函数
    """
    parser = argparse.ArgumentParser(description='使用olmocr将PDF转换为Markdown')
    
    # 默认配置 - 根据实际情况调整
    parser.add_argument('--workspace', 
                        default='./workspace', 
                        help='工作空间目录 (默认: ./workspace)')
    
    parser.add_argument('--server', 
                        default='http://localhost:8000/v1', 
                        help='vLLM服务器URL (默认: http://localhost:8000/v1)')
    
    parser.add_argument('--pdf', 
                        default='./olmocr_3pg_sample.pdf', 
                        help='PDF文件路径 (默认: ./olmocr_3pg_sample.pdf)')
    
    parser.add_argument('--model', 
                        default='olmocr', 
                        help='使用的模型名称 (默认: olmocr)')
    
    parser.add_argument('--verbose', 
                        action='store_true', 
                        help='启用详细输出')
    
    parser.add_argument('--force', 
                        action='store_true', 
                        help='强制重新处理PDF文件，即使存在完成标志')
    
    args = parser.parse_args()
    
    print("="*60)
    print("PDF转Markdown工具 (增强版)")
    print("="*60)
    print(f"配置信息:")
    print(f"  工作空间: {args.workspace}")
    print(f"  服务器URL: {args.server}")
    print(f"  模型名称: {args.model}")
    print(f"  PDF文件: {args.pdf}")
    print(f"  强制重新处理: {args.force}")
    print(f"  Python解释器: {sys.executable}")
    print()
    
    # 显示环境信息
    print("环境信息:")
    print(f"  操作系统: {sys.platform}")
    print(f"  Python版本: {sys.version.split()[0]}")
    print()
    
    success = run_olmocr_pipeline(args.workspace, args.server, args.pdf, args.model, args.force)
    
    if success:
        print("\nPDF转Markdown完成!")
    else:
        print("\n转换失败，请检查错误信息。")
        sys.exit(1)


if __name__ == "__main__":
    main()