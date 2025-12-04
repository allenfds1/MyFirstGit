# PDF转图片并使用vLLM(olmocr)进行OCR
# 需要安装!pip install pdf2image pillow requests base64
import os, base64, requests
from pdf2image import convert_from_path
from PIL import Image

# 配置参数
PDF_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "olmocr_3pg_sample.pdf")
MAX_PAGES = 5  # 只处理前N页
DPI = 200  # 200~300 dpi 常用
OUTPUT_FOLDER = "conver2image"
OUT_MD = "out.md"  # 输出Markdown文件路径

# vLLM服务配置（根据start_vllm_server.py中的配置）
VLLM_ENDPOINT = "http://localhost:8000/generate"  # vLLM 默认API
MODEL_NAME = "olmocr"  # 必须与vLLM的--served-model-name一致

# 确保输出文件夹存在
if not os.path.exists(OUTPUT_FOLDER):
    os.makedirs(OUTPUT_FOLDER)

print(f"开始将PDF转换为图片，输出目录: {OUTPUT_FOLDER}")

# 1) PDF -> images
try:
    pages = convert_from_path(PDF_PATH, dpi=DPI)
    print(f"成功读取PDF，共{len(pages)}页")
    
    processed_count = 0
    for i, img in enumerate(pages[:MAX_PAGES], start=1):
        # 可选：限制最长边
        max_side = max(img.size)
        if max_side > 1600:
            scale = 1600 / max_side
            img = img.resize((int(img.width*scale), int(img.height*scale)), Image.LANCZOS)
            print(f"第{i}页图片已调整大小")
        
        # 保存到指定文件夹
        buf_path = os.path.join(OUTPUT_FOLDER, f"page_{i}.png")
        img.save(buf_path, "PNG")
        print(f"第{i}页已保存到: {buf_path}")
        processed_count += 1
    
        # 收集转换后的图片路径用于OCR处理
    image_paths = [os.path.join(OUTPUT_FOLDER, f"page_{i}.png") for i in range(1, processed_count + 1)]
    print(f"PDF转图片完成，共处理{processed_count}页")
    
    # 2) 构造每页的聊天消息并调用 vLLM（OpenAI兼容协议）
    print("开始对图片进行OCR处理...")
    
    def to_data_uri(img_path: str) -> str:
        with open(img_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return f"data:image/png;base64,{b64}"

    def ocr_page(img_path: str) -> str:
        print(f"正在处理图片: {img_path}")
        # vLLM的请求格式
        prompt = (
            "Convert this page into clean Markdown in natural reading order. "
            "Remove headers/footers. Keep tables as Markdown tables. "
            "Represent math as LaTeX ($...$ or $...$). "
            "Do not invent missing content.\n"
            f"<image>{to_data_uri(img_path)}</image>"
        )
        payload = {
            "prompt": prompt,
            "temperature": 0.2,
            "max_tokens": 4096
            # 移除skip_special_tokens，保留基本的采样参数
        }
        
        # 发送请求到vLLM服务
        try:
            print(f"正在发送请求到: {VLLM_ENDPOINT}")
            r = requests.post(VLLM_ENDPOINT, json=payload, timeout=300)  # 增加超时时间
            r.raise_for_status()
            result = r.json()
            if "text" in result:
                return result["text"]
            elif "choices" in result and len(result["choices"]) > 0 and "text" in result["choices"][0]:
                return result["choices"][0]["text"]
            else:
                return f"\n\n<!-- ERROR: 无效的响应格式 {result} -->\n\n"
        except Exception as e:
            print(f"OCR处理出错: {e}")
            return f"\n\n<!-- ERROR on {img_path}: {str(e)} -->\n\n"

    # 3) 逐页解析并合并
    md_pages = []
    for img_path in image_paths:
        try:
            md_content = ocr_page(img_path)
            md_pages.append(md_content)
            print(f"图片 {img_path} OCR完成")
        except Exception as e:
            error_msg = f"\n\n<!-- ERROR on {img_path}: {str(e)} -->\n\n"
            md_pages.append(error_msg)
            print(error_msg)
    
    # 合并所有页面的Markdown内容
    full_md = "\n\n\\pagebreak\n\n".join(md_pages)
    
    # 保存结果到文件
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write(full_md)
    
    print(f"OCR处理完成，已保存Markdown到: {OUT_MD}")
    
except Exception as e:
    print(f"处理过程中出错: {e}")
    import traceback
    traceback.print_exc()