#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图片转Markdown工具
使用olmocr.pipeline将图片文件转换为Markdown格式
"""

import os
import sys
import subprocess
import argparse
import time
from pathlib import Path
import requests
import socket

# 尝试导入img2pdf库作为备用方案
try:
    import img2pdf
    IMG2PDF_AVAILABLE = True
    print(f"备用图片转PDF方案已就绪: img2pdf库")
except ImportError:
    IMG2PDF_AVAILABLE = False
    print("警告: 未找到img2pdf库作为备用方案")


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
        
        # 由于vLLM服务器可能不提供/models端点，我们只检查端口是否开放
        # 不再依赖API响应状态码，因为端口开放已经表明服务器正在运行
        print(f"✅ 服务器端口 {host}:{port} 开放，服务器正在运行")
        print("注意: 我们不再检查模型列表端点，因为vLLM服务器可能以基本模式运行")
        return True
    except Exception as e:
        print(f"检查服务器连接时发生错误: {e}")
        return False

def check_dependencies():
    """
    检查必需的依赖项是否已安装
    
    Returns:
        bool: 所有依赖项是否已安装
    """
    try:
        # 使用Python的import机制来检查img2pdf是否已安装
        import img2pdf
        print(f"✅ img2pdf已成功导入，版本: {getattr(img2pdf, '__version__', '未知')}")
        return True
    except ImportError:
        print("⚠️  错误: 无法导入img2pdf模块，这是处理图片必需的依赖项")
        print("请运行以下命令安装img2pdf:")
        print("  pip install img2pdf")
        return False
    except Exception as e:
        print(f"检查依赖项时出错: {e}")
        return False

def convert_image_to_pdf_with_python(image_path, output_pdf_path):
    """
    使用Python的img2pdf库将图片转换为PDF
    
    Args:
        image_path (str): 图片文件路径
        output_pdf_path (str): 输出PDF文件路径
    
    Returns:
        bool: 转换是否成功
    """
    try:
        if not IMG2PDF_AVAILABLE:
            print("错误: img2pdf库不可用，无法执行Python转换")
            return False
        
        print(f"使用Python的img2pdf库将图片 {image_path} 转换为PDF {output_pdf_path}")
        
        # 读取图片文件
        with open(image_path, "rb") as f:
            image_data = f.read()
        
        # 转换为PDF
        pdf_bytes = img2pdf.convert(image_data)
        
        # 写入PDF文件
        with open(output_pdf_path, "wb") as f:
            f.write(pdf_bytes)
        
        print(f"✅ 成功将图片转换为PDF: {output_pdf_path}")
        return True
    except Exception as e:
        print(f"使用Python的img2pdf库转换图片时出错: {e}")
        return False

def run_olmocr_pipeline(workspace_dir, server_url, image_path, model_name, force=False):
    """
    运行olmocr.pipeline将图片转换为Markdown
    
    Args:
        workspace_dir (str): 工作空间目录
        server_url (str): vLLM服务器URL
        image_path (str): 图片文件路径
        model_name (str): 使用的模型名称
        force (bool): 是否强制重新处理
    """
    # 检查依赖项（现在只是警告，不会阻止执行，因为我们有备用方案）
    if not check_dependencies():
        print("警告: 依赖项检查失败，但将尝试使用备用方案继续执行")
        if not IMG2PDF_AVAILABLE:
            print("严重警告: 没有找到任何可用的img2pdf工具或库")
            print("请先运行 'pip install img2pdf' 安装必要的依赖")
            return False
    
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
    image_file = Path(image_path)
    
    if not workspace.exists():
        print(f"创建工作空间目录: {workspace}")
        workspace.mkdir(parents=True, exist_ok=True)
    
    if not image_file.exists():
        print(f"错误: 图片文件不存在: {image_file}")
        return False
    
    print("\n等待3秒后开始转换...")
    time.sleep(3)
    
    # 预先将图片转换为PDF（作为备用方案）
    output_pdf = workspace / f"{image_file.stem}.pdf"
    if not output_pdf.exists():
        print(f"预先将图片 {image_file} 转换为PDF {output_pdf}")
        convert_image_to_pdf_with_python(image_file, output_pdf)
    
    # 构建命令 - 参考pdf_to_markdown.py的成功实现
    command = [
        sys.executable,
        "-m", "olmocr.pipeline",
        str(workspace),
        "--server", server_url,
        "--model", model_name,  # 指定模型名称
        "--markdown",
        "--pdfs", str(output_pdf),  # 使用预先转换的PDF文件
        "--verbose",  # 添加详细输出选项
        "--debug",  # 添加调试选项以获取更多信息
        "--no_cache"  # 禁用缓存以避免可能的问题
    ]
    
    # 如果图片文件路径不是绝对路径，打印警告
    if not image_file.is_absolute():
        print(f"警告: 图片文件路径是相对路径: {image_file}")
        print(f"绝对路径: {image_file.resolve()}")
    
    # 检查图片文件是否可读
    try:
        with open(image_file, 'rb') as f:
            print(f"图片文件可正常读取，大小: {os.path.getsize(image_file) / 1024:.2f} KB")
    except Exception as e:
        print(f"警告: 检查图片文件可读性时出错: {e}")
    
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
            print("4. 检查图片文件路径是否正确")
            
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
    parser = argparse.ArgumentParser(description='使用olmocr将图片转换为Markdown')
    
    # 默认配置 - 根据实际情况调整
    parser.add_argument('--workspace', 
                        default='./workspace_image', 
                        help='工作空间目录 (默认: ./workspace_image)')
    
    parser.add_argument('--server', 
                        default='http://localhost:8000/v1', 
                        help='vLLM服务器URL (默认: http://localhost:8000/v1)')
    
    parser.add_argument('--image', 
                        default='./olmocr_sample.png', 
                        help='图片文件路径 (默认: ./olmocr_sample.png)')
    
    parser.add_argument('--force', 
                        action='store_true', 
                        help='强制重新处理图片文件，即使存在完成标志')
    
    # 添加调试模式选项
    parser.add_argument('--debug', 
                        action='store_true', 
                        help='启用调试模式，显示更详细的输出信息')
    
    args = parser.parse_args()
    
    print("="*60)
    print("图片转Markdown工具")
    print("="*60)
    print(f"配置信息:")
    print(f"  工作空间: {args.workspace}")
    print(f"  服务器URL: {args.server}")
    print(f"  图片文件: {args.image}")
    print(f"  强制重新处理: {args.force}")
    print(f"  调试模式: {args.debug}")
    print(f"  Python解释器: {sys.executable}")
    print()
    
    # 显示环境信息
    print("环境信息:")
    print(f"  操作系统: {sys.platform}")
    print(f"  Python版本: {sys.version.split()[0]}")
    print()
    
    # 不指定模型名称，让服务器使用默认模型
    success = run_olmocr_pipeline(args.workspace, args.server, args.image, "", args.force)
    
    if success:
        print("\n图片转Markdown完成!")
    else:
        print("\n转换失败，请检查错误信息。")
        sys.exit(1)


if __name__ == "__main__":
    main()