#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PDF文档OCR转换工具
功能：将PDF文档通过vLLM服务运行的olmocr模型转换为Markdown格式
作者：AI助手
日期：2023-11-19
更新：添加图片分块处理功能，解决提示词长度超出模型限制的问题
"""

# 添加自定义包路径，确保能找到已安装的库
import sys
sys.path.append('/root/autodl-tmp/pip_packages')

# 导入必要的库
import os
import base64
import requests
from pdf2image import convert_from_path
from PIL import Image
from tqdm import tqdm  # 用于显示进度条

# === 配置参数 ===
# vLLM服务端点，确保与启动的服务地址一致
VLLM_ENDPOINT = "http://localhost:8000/generate"
# 模型名称，必须与vLLM启动时--served-model-name参数一致
MODEL_NAME = "olmocr"
# 输入PDF文件路径
PDF_PATH = "olmocr_3pg_sample.pdf"
# 输出Markdown文件路径
OUT_MD = "out.md"
# 最大处理页数，对于长文档可限制处理范围
MAX_PAGES = 5
# PDF转换为图片的DPI设置
# 即使使用分块处理，也需要适当降低DPI以控制整体质量和处理速度
dpi = 72
# 图片最大边长限制
MAX_IMAGE_SIDE = 800
# 图片质量设置，用于JPEG压缩
JPEG_QUALITY = 70
# 分块处理参数 - 更激进的设置
BLOCK_SIZE = 300  # 大幅减小块大小
OVERLAP = 30      # 减小重叠
# 更激进的图片压缩参数
JPEG_QUALITY = 60  # 降低图片质量


def main():
    """主函数，协调整个PDF转Markdown的流程"""
    print(f"开始处理PDF文件: {PDF_PATH}")
    
    # 1) PDF -> 图片转换
    # 将PDF文档转换为图片列表
    pages = convert_from_path(PDF_PATH, dpi=dpi)
    print(f"成功加载PDF，共{len(pages)}页，将处理前{min(MAX_PAGES, len(pages))}页")
    
    # 处理图片列表，调整大小并保存临时文件
    images = []
    for i, img in enumerate(pages[:MAX_PAGES], start=1):
        # 强制缩小图片，确保预处理后的图片不会太大
        max_side = max(img.size)
        # 目标尺寸更小，确保分块处理更有效
        target_max_side = 1200  # 预处理后图片的最大边长
        if max_side > target_max_side:
            scale = target_max_side / max_side
            new_width = int(img.width * scale)
            new_height = int(img.height * scale)
            print(f"  调整第{i}页图片大小: {img.size} -> ({new_width}, {new_height})")
            img = img.resize((new_width, new_height), Image.LANCZOS)
        
        # 保存为临时JPEG文件，JPEG压缩通常比PNG更有效
        buf_path = f"__page_{i}.jpg"
        # 使用JPEG格式和质量压缩选项保存图片
        img.save(buf_path, "JPEG", quality=JPEG_QUALITY, optimize=True)
        
        # 检查图片文件大小
        img_size_kb = os.path.getsize(buf_path) / 1024
        print(f"  已保存第{i}页图片: {buf_path} ({img_size_kb:.1f} KB)")
        images.append(buf_path)
    
    # 2) 逐页OCR处理
    # 调用vLLM服务进行OCR识别
    print("\n开始OCR识别处理:")
    md_pages = []
    for p in tqdm(images, desc="处理进度"):
        try:
            md_content = ocr_page(p)
            md_pages.append(md_content)
            print(f"  ✅ 成功处理: {p}")
        except Exception as e:
            error_msg = f"\n\n<!-- ERROR on {p}: {e} -->\n\n"
            md_pages.append(error_msg)
            print(f"  ❌ 处理失败: {p}, 错误: {str(e)}")
    
    # 3) 合并结果并保存
    # 将所有页面的Markdown内容合并并保存到文件
    full_md = "\n\n\\pagebreak\n\n".join(md_pages)
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write(full_md)
    
    # 清理临时文件
    print("\n清理临时文件...")
    for p in images:
        if os.path.exists(p):
            os.remove(p)
    
    # 清理可能遗留的块临时文件
    import glob
    for block_file in glob.glob("__block_*.jpg"):
        if os.path.exists(block_file):
            try:
                os.remove(block_file)
            except:
                pass
    
    print(f"\n完成! Markdown已保存到: {OUT_MD}")


def to_data_uri(img_path: str) -> str:
    """
    将图片文件转换为data URI格式
    参数:
        img_path: 图片文件路径
    返回:
        str: base64编码的data URI字符串
    """
    with open(img_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    
    # 记录base64字符串长度，用于调试
    b64_len = len(b64)
    file_size_kb = os.path.getsize(img_path) / 1024
    print(f"  文件大小: {file_size_kb:.1f} KB, base64长度: {b64_len} 字符 ({b64_len/1024:.1f} KB)")
    
    # 根据文件扩展名确定MIME类型
    ext = os.path.splitext(img_path)[1].lower()
    mime_type = "image/jpeg" if ext == ".jpg" else "image/png"
    return f"{mime_type};base64,{b64}"


def split_image_into_blocks(image, block_size, overlap):
    """
    将图片分割成多个重叠的小块
    参数:
        image: PIL Image对象
        block_size: 块的最大边长
        overlap: 块之间的重叠像素数
    返回:
        list: 包含(块图像, 坐标)元组的列表
    """
    blocks = []
    width, height = image.size
    
    # 计算水平和垂直方向上的块数
    x_steps = (width + block_size - overlap - 1) // (block_size - overlap)
    y_steps = (height + block_size - overlap - 1) // (block_size - overlap)
    
    print(f"  图片尺寸: {width}x{height}, 将分割为 {x_steps}x{y_steps} 个块")
    
    # 分割图片
    for y_step in range(y_steps):
        for x_step in range(x_steps):
            # 计算块的起始和结束坐标
            start_x = x_step * (block_size - overlap)
            start_y = y_step * (block_size - overlap)
            end_x = min(start_x + block_size, width)
            end_y = min(start_y + block_size, height)
            
            # 截取块
            block = image.crop((start_x, start_y, end_x, end_y))
            blocks.append((block, (start_x, start_y, end_x, end_y)))
    
    return blocks

def ocr_block(block_image, block_coords):
    """
    对图片块进行OCR识别
    参数:
        block_image: PIL Image对象
        block_coords: 块的坐标 (x1, y1, x2, y2)
    返回:
        str: 识别出的文本
    """
    # 调整块大小，如果仍然太大
    block_width, block_height = block_image.size
    max_block_dim = max(block_width, block_height)
    
    # 如果块仍然太大，进一步缩小
    if max_block_dim > BLOCK_SIZE:
        scale = BLOCK_SIZE / max_block_dim
        new_width = int(block_width * scale)
        new_height = int(block_height * scale)
        print(f"    进一步缩小块: {block_width}x{block_height} -> {new_width}x{new_height}")
        block_image = block_image.resize((new_width, new_height), Image.LANCZOS)
    
    # 保存块为临时文件，使用更低的质量
    block_path = f"__block_{block_coords[0]}_{block_coords[1]}.jpg"
    block_image.save(block_path, "JPEG", quality=JPEG_QUALITY-10, optimize=True)
    
    # 构造极简的OCR请求提示词
    prompt = (
        "Read text.\n"
        f"<image>{to_data_uri(block_path)}</image>"
    )
    
    # 调试提示词长度
    print(f"    提示词长度: {len(prompt)} 字符")
    
    # 构造vLLM API请求payload
    payload = {
        "prompt": prompt,
        "temperature": 0.1,  # 进一步降低随机性
        "max_tokens": 2048,  # 块处理可以减少token需求
    }
    
    try:
        # 发送请求到vLLM服务
        response = requests.post(
            VLLM_ENDPOINT,
            json=payload,
            timeout=180
        )
        response.raise_for_status()
        
        # 解析响应
        result = response.json()
        text = result["text"][0] if "text" in result and result["text"] else ""
        
        # 清理临时文件
        if os.path.exists(block_path):
            os.remove(block_path)
        
        print(f"    已处理块 {block_coords[0]},{block_coords[1]} -> {block_coords[2]},{block_coords[3]}")
        return text.strip()
    except Exception as e:
        print(f"    块处理失败 {block_coords}: {str(e)}")
        # 尝试清理临时文件
        if os.path.exists(block_path):
            os.remove(block_path)
        return ""

def ocr_page(img_path: str) -> str:
    """
    对单页图片进行分块OCR识别并拼接结果
    参数:
        img_path: 图片文件路径
    返回:
        str: 识别出的Markdown格式文本
    """
    # 加载图片
    image = Image.open(img_path)
    
    # 将图片分割成块
    blocks = split_image_into_blocks(image, BLOCK_SIZE, OVERLAP)
    
    # 强制使用分块处理，即使块数量少
    print(f"  强制使用分块处理，共{len(blocks)}个块")
    print(f"  原始图片尺寸: {image.size}, 分块大小: {BLOCK_SIZE}x{BLOCK_SIZE}")
    
    print(f"  开始分块OCR处理，共{len(blocks)}个块")
    
    # 逐块进行OCR
    block_results = []
    for block_image, block_coords in tqdm(blocks, desc="  块处理进度"):
        block_text = ocr_block(block_image, block_coords)
        if block_text:  # 只添加非空结果
            block_results.append((block_coords, block_text))
    
    # 按坐标排序块结果（从上到下，从左到右）
    block_results.sort(key=lambda x: (x[0][1], x[0][0]))
    
    # 简单拼接结果
    # 注意：更复杂的拼接策略可以考虑文本重叠去重等
    full_text = "\n\n".join([text for _, text in block_results])
    
    # 简单格式化，避免再次调用可能导致长度问题的API
    if full_text:
        print("  拼接结果完成，使用简单格式化")
        # 移除重复的空行和多余空格
        lines = full_text.splitlines()
        formatted_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped or (formatted_lines and formatted_lines[-1]):
                formatted_lines.append(stripped)
        
        # 添加基本的Markdown格式提示
        result = "\n".join(formatted_lines)
        result = f"<!-- 分块OCR结果，共{len(blocks)}个块 -->\n\n" + result
        return result
    
    return "<OCR处理失败，无返回内容>"


if __name__ == "__main__":
    """程序入口点"""
    try:
        main()
    except KeyboardInterrupt:
        print("\n程序被用户中断")
    except Exception as e:
        print(f"程序运行出错: {e}")
        raise