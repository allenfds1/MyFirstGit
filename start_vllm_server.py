import sys
import os
import time
import subprocess
import psutil

# 添加pip包安装目录到Python路径
sys.path.append('/root/autodl-tmp/pip_packages')

def check_port_usage(port):
    """检查指定端口是否被占用"""
    for conn in psutil.net_connections():
        if conn.laddr.port == port and conn.status == 'LISTEN':
            return True, conn.pid
    return False, None

def kill_process_on_port(port):
    """终止占用指定端口的进程"""
    in_use, pid = check_port_usage(port)
    if in_use:
        try:
            print(f"端口 {port} 被进程 {pid} 占用，正在终止该进程...")
            os.kill(pid, 9)
            print(f"进程 {pid} 已终止")
            return True
        except Exception as e:
            print(f"终止进程时出错: {e}")
    return False

def main():
    # 设置模型参数
    model_path = "/root/autodl-tmp/olmOCR-7B-0825-FP8/allenai/olmOCR-7B-0825-FP8"
    served_model_name = "olmocr"
    max_model_len = 16384
    port = 8000
    
    # 检查端口占用情况
    kill_process_on_port(port)
    time.sleep(2)  # 等待进程终止
    
    # 打印启动信息
    print(f"正在启动vLLM OpenAI兼容API服务")
    print(f"模型路径: {model_path}")
    print(f"服务模型名称: {served_model_name}")
    print(f"监听地址: 0.0.0.0:{port}")
    
    # 构建命令，使用OpenAI兼容API
    cmd = [
        sys.executable,  # 使用当前Python解释器
        "-m", "vllm.entrypoints.openai.api_server",  # OpenAI兼容API入口
        "--model", model_path,
        "--served-model-name", served_model_name,
        "--max-model-len", str(max_model_len),
        "--port", str(port),
        "--host", "0.0.0.0"  # 移除API密钥参数，完全禁用认证
    ]
    
    print(f"执行命令: {' '.join(cmd)}")
    
    try:
        # 直接运行进程，不使用check=True以便能够看到详细输出
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        
        # 实时输出进程的stdout
        for line in iter(process.stdout.readline, ''):
            print(line.strip())
            # 检查是否成功启动
            if "Uvicorn running" in line or "Application startup complete" in line:
                print("\n✅ vLLM OpenAI兼容API服务已成功启动")
                print(f"服务地址: http://0.0.0.0:{port}")
                print("OpenAI兼容端点: /v1/chat/completions, /v1/completions")
                print("模型列表端点: /v1/models")
        
        # 等待进程结束
        process.wait()
        
        if process.returncode != 0:
            print(f"vLLM服务异常退出，返回代码: {process.returncode}")
            sys.exit(1)
    except KeyboardInterrupt:
        print("\n用户中断，正在停止服务...")
        process.terminate()
        process.wait(timeout=5)
        if process.poll() is None:
            process.kill()
        print("服务已停止")
    except Exception as e:
        print(f"vLLM服务启动时出错: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()