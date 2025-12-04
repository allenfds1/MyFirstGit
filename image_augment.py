import os, re, io, base64, requests, json, socket, time
from PIL import Image
from pathlib import Path

DEFAULT_PROMPT = (
    "You are an OCR & document understanding assistant.\n"
    "Analyze this image region and produce:\n"
    "1) ALT: a very short alt text (<=12 words).\n"
    "2) CAPTION: a 1-2 sentence concise caption.\n"
    "3) CONTENT_MD: if the image contains a table, output a clean Markdown table;"
    " if it contains a formula, output LaTeX ($...$ or $...$);"
    " otherwise provide 3-6 bullet points summarizing key content, in Markdown.\n"
    "Return strictly in the following format:\n"
    "ALT: <short alt>\n"
    "CAPTION: <one or two sentences>\n"
    "CONTENT_MD:\n"
    "<markdown content here>\n"
)
IMG_PATTERN = re.compile(r'!\[[^\]]*\]\(([^)]+)\)')
def check_server_connection(server_url):
    """
    检查与vLLM服务器的连接状态
    
    Args:
        server_url (str): vLLM服务器URL
    
    Returns:
        bool: 连接是否成功
    """
    print(f"检查与服务器的连接: {server_url}")
    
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
        
        print(f"✅ 服务器端口 {host}:{port} 开放，服务器正在运行")
        return True
    except Exception as e:
        print(f"检查服务器连接时发生错误: {e}")
        return False

def call_olmocr_image(vllm_url, model, img_path,
                     temperature=0.2, max_tokens=2048,
                     prompt=DEFAULT_PROMPT):
    """调用 vLLM(olmOCR) 进行图片解析，返回 {alt, caption, content_md}"""
    try:
        with Image.open(img_path) as im:
            bio = io.BytesIO()
            im.save(bio, format="PNG")
            img_bytes = bio.getvalue()
        
        # 准备请求数据
        payload = {
            "model": model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url",
                     "image_url": {"url": f"data:image/png;base64,{base64.b64encode(img_bytes).decode()}", 
                                  "detail": "auto"}}
                ]
            }],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        
        # 构建正确的API端点URL
        # 简化的URL处理逻辑，确保总是使用正确的端点
        base_url = vllm_url.rstrip('/')
        # 明确构建完整的API端点
        if base_url.endswith('/v1'):
            api_url = f"{base_url}/chat/completions"
        elif '/v1/' in base_url:
            # 避免重复路径
            api_url = f"{base_url.split('/v1')[0]}/v1/chat/completions"
        else:
            # 添加完整的API路径
            api_url = f"{base_url}/v1/chat/completions"
        
        print(f"使用API端点: {api_url}")
        print(f"正在向服务器发送请求: {api_url}")
        
        print(f"正在请求模型分析图片: {img_path}")
        start_time = time.time()
        try:
            r = requests.post(api_url, json=payload, timeout=180)
            r.raise_for_status()
            duration = time.time() - start_time
            print(f"模型响应完成，耗时: {duration:.2f}秒")
            print(f"响应状态码: {r.status_code}")
        except requests.exceptions.HTTPError as e:
            print(f"HTTP错误: {e}")
            print(f"请求URL: {api_url}")
            print(f"响应内容: {r.text[:500]}..." if 'r' in locals() else "无响应内容")
            raise
        except requests.exceptions.RequestException as e:
            print(f"请求异常: {e}")
            print(f"请求URL: {api_url}")
            raise
        
        text = r.json()["choices"][0]["message"]["content"].strip()
        
        # 解析返回
        alt, caption, content_md_lines = "", "", []
        mode = None
        for line in text.splitlines():
            l = line.strip()
            if l.upper().startswith("ALT:"):
                alt = l.split(":", 1)[1].strip()
                mode = None
            elif l.upper().startswith("CAPTION:"):
                caption = l.split(":", 1)[1].strip()
                mode = None
            elif l.upper().startswith("CONTENT_MD:"):
                mode = "content"
            else:
                if mode == "content":
                    content_md_lines.append(line.rstrip())
        
        return {
            "alt": alt or "Figure",
            "caption": caption or alt or "",
            "content_md": "\n".join(content_md_lines).strip()
        }
    except Exception as e:
        print(f"调用模型分析图片时出错: {e}")
        # 返回默认值，确保程序可以继续运行
        return {
            "alt": "Error processing image",
            "caption": f"无法分析图片: {str(e)}，请检查服务器连接",
            "content_md": "\n- 图片分析失败\n- 请检查模型服务是否正常运行\n- 请检查图片文件是否可读"
        }

def augment_markdown(md_path, out_path,
                    vllm_url="http://localhost:8000/v1",
                    model="olmocr",
                    temperature=0.2, max_tokens=2048,
                    image_root=".",
                    cache_json=None,
                    force_refresh=False):
    """
    增强Markdown文件，为其中的图片添加AI解析内容
    
    Args:
        md_path (str): 输入的Markdown文件路径
        out_path (str): 输出的增强Markdown文件路径
        vllm_url (str): vLLM服务器URL
        model (str): 使用的模型名称
        temperature (float): 生成温度参数
        max_tokens (int): 最大生成长度
        image_root (str): 图片路径的根目录
        cache_json (str, optional): 缓存文件路径，用于存储已分析的图片结果
    """
    print(f"[开始] 增强Markdown文件: {md_path}")
    print(f"[配置] 输出文件: {out_path}")
    print(f"[配置] 图片根目录: {image_root}")
    print(f"[配置] vLLM服务器: {vllm_url}")
    print(f"[配置] 使用模型: {model}")
    
    # 检查服务器连接
    if not check_server_connection(vllm_url):
        print("警告: 服务器连接检查失败，但将尝试继续处理")
    
    # 检查输入文件是否存在
    if not os.path.exists(md_path):
        print(f"错误: 输入文件不存在: {md_path}")
        return False
    
    # 确保输出目录存在
    out_dir = os.path.dirname(out_path)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)
        print(f"创建输出目录: {out_dir}")
    
    start_time = time.time()
    
    # 读取Markdown文件
    with open(md_path, "r", encoding="utf-8") as f:
        md_lines = f.read().splitlines()
    
    print(f"读取了 {len(md_lines)} 行Markdown内容")
    
    # 加载缓存
    cache = {}
    if cache_json:
        if os.path.exists(cache_json):
            try:
                cache = json.load(open(cache_json, "r", encoding="utf-8"))
                print(f"加载了缓存文件，包含 {len(cache)} 个已分析的图片")
            except Exception as e:
                print(f"加载缓存文件时出错: {e}")
                cache = {}
        else:
            print(f"缓存文件不存在，将创建: {cache_json}")
    
    out_lines = []
    processed_images = 0
    cached_images = 0
    
    for line_idx, line in enumerate(md_lines):
        out_lines.append(line)
        
        # 检查是否为图片行
        m = IMG_PATTERN.search(line)
        if not m:
            continue
        
        # 提取图片路径
        img_rel = m.group(1).strip().split("?")[0]
        
        # 处理路径拼接，避免重复目录
        if os.path.isabs(img_rel):
            img_path = img_rel
        else:
            # 规范化路径，去除相对路径前缀（如'./'）
            img_rel = img_rel.lstrip('./')
            # 避免image_root与img_rel路径部分重复
            if img_rel.startswith(os.path.basename(image_root) + os.sep):
                img_path = os.path.join(os.path.dirname(image_root), img_rel)
            else:
                img_path = os.path.join(image_root, img_rel)
        
        print(f"处理图片行 #{line_idx+1}: {img_rel}")
        
        # 检查图片文件是否存在
        if not os.path.exists(img_path):
            print(f"警告: 图片文件不存在: {img_path}")
            out_lines.append(f"<!-- WARN: image not found: {img_rel} -->")
            continue
        
        # 检查缓存
        if cache_json and img_path in cache:
            if force_refresh:
                print(f"强制刷新缓存，不使用旧缓存结果")
                # 调用模型分析图片
                result = call_olmocr_image(vllm_url, model, img_path, temperature, max_tokens)
                processed_images += 1
                # 更新缓存
                cache[img_path] = result
            else:
                print(f"使用缓存的分析结果")
                result = cache[img_path]
                cached_images += 1
        else:
            # 调用模型分析图片
            result = call_olmocr_image(vllm_url, model, img_path, temperature, max_tokens)
            processed_images += 1
            print(f"图片分析完成: {img_rel}")
            print(f"图片分析完成: {img_rel}")
            
            # 保存到缓存
            if cache_json:
                cache[img_path] = result
        
        # 获取分析结果
        alt, cap, body = result["alt"], result["caption"], result["content_md"]
        
        # 添加分析结果到输出
        if cap:
            out_lines.append(f"*{cap}*")
            print(f"添加图片说明: {cap}")
        
        if body:
            print("添加图片分析内容")
            out_lines.append("<details><summary>图片解析</summary>\n")
            out_lines.append(body)
            out_lines.append("\n</details>")
    
    # 写入输出文件
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines))
    
    # 保存缓存
    if cache_json:
        with open(cache_json, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
        print(f"缓存已保存: {cache_json}")
    
    duration = time.time() - start_time
    print(f"✅ 已写入增强后的 Markdown：{out_path}")
    print(f"📊 处理统计:")
    print(f"  - 处理时间: {duration:.2f}秒")
    print(f"  - 分析图片数: {processed_images}")
    print(f"  - 缓存图片数: {cached_images}")
    print(f"  - 输出行数: {len(out_lines)}")
    
    return True
def main():
    """
    主函数，提供命令行接口
    """
    import argparse
    
    parser = argparse.ArgumentParser(description='使用olmocr增强Markdown文件中的图片')
    
    # 默认配置 - 根据实际情况调整
    parser.add_argument('--md_path', 
                        default='output.md', 
                        help='输入的Markdown文件路径 (默认: output.md)')
    
    parser.add_argument('--out_path', 
                        default='output_augmented.md', 
                        help='输出的增强Markdown文件路径 (默认: output_augmented.md)')
    
    parser.add_argument('--server', 
                        default='http://localhost:8000/v1', 
                        help='vLLM服务器URL (默认: http://localhost:8000/v1)')
    
    parser.add_argument('--model', 
                        default='olmocr', 
                        help='使用的模型名称 (默认: olmocr)')
    
    parser.add_argument('--image_root', 
                        default='pdf_images', 
                        help='图片路径的根目录 (默认: pdf_images)')
    
    parser.add_argument('--cache_json', 
                        default='image_cache.json', 
                        help='缓存文件路径 (默认: image_cache.json)')
    
    parser.add_argument('--force_refresh', 
                        action='store_true', 
                        help='强制刷新缓存，重新分析所有图片')
    
    args = parser.parse_args()
    
    print("="*60)
    print("Markdown图片增强工具")
    print("="*60)
    print(f"配置信息:")
    print(f"  输入文件: {args.md_path}")
    print(f"  输出文件: {args.out_path}")
    print(f"  服务器URL: {args.server}")
    print(f"  使用模型: {args.model}")
    print(f"  图片根目录: {args.image_root}")
    print(f"  缓存文件: {args.cache_json}")
    print(f"  强制刷新缓存: {args.force_refresh}")
    print()
    
    # 执行增强
    success = augment_markdown(
        md_path=args.md_path,
        out_path=args.out_path,
        vllm_url=args.server,
        model=args.model,
        image_root=args.image_root,
        cache_json=args.cache_json,
        force_refresh=args.force_refresh
    )
    
    if success:
        print("\n图片增强完成!")
    else:
        print("\n处理失败，请检查错误信息。")
        import sys
        sys.exit(1)


if __name__ == "__main__":
    main()