import os
import time
import fitz
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any

# 配置参数
pdf_path = "0.LangChain技术生态介绍.pdf"
output_dir = "pdf_images"

# 创建输出目录
print(f"[开始] PDF转Markdown转换任务")
print(f"[配置] 输入PDF: {pdf_path}")
print(f"[配置] 图片输出目录: {output_dir}")

# 检查输入文件是否存在
if not os.path.exists(pdf_path):
    print(f"[错误] 输入文件不存在: {pdf_path}")
    exit(1)

print(f"[准备] 创建输出目录...")
os.makedirs(output_dir, exist_ok=True)
print(f"[准备] 输出目录创建完成")
# 数据类定义，用于模拟unstructured库的元素结构
@dataclass
class ElementMetadata:
    page_number: Optional[int] = None
    text_as_html: Optional[str] = None
    coordinates: Dict[str, float] = field(default_factory=dict)

@dataclass
class PDFElement:
    category: str
    text: str
    metadata: ElementMetadata

# Step 1: 提取文本/结构化内容
start_time = time.time()
print(f"[阶段1] 开始提取文本/结构化内容...")
print(f"[阶段1] 使用PyMuPDF (fitz)提取PDF内容")
print(f"[阶段1] 输入文件: {pdf_path}，文件大小: {os.path.getsize(pdf_path)/1024:.2f} KB")

elements = []
doc = None
try:
    # 打开PDF文档
    doc = fitz.open(pdf_path)
    print(f"[阶段1] 成功打开PDF，总页数: {len(doc)}")
    
    for page_num, page in enumerate(doc, start=1):
        print(f"[阶段1] 处理页面 {page_num}/{len(doc)}...")
        
        # 提取页面中的所有文本块
        blocks = page.get_text("blocks")
        print(f"[阶段1] 页面 {page_num} 包含 {len(blocks)} 个文本块")
        
        # 分析文本块并创建元素
        for block_idx, block in enumerate(blocks):
            # block格式: (x0, y0, x1, y1, text, block_no, block_type)
            x0, y0, x1, y1, text, block_no, block_type = block
            
            # 跳过空白文本块
            if not text.strip():
                continue
            
            # 尝试判断文本类型
            category = "Text"
            
            # 基于文本特征进行简单分类
            lines = text.strip().split('\n')
            first_line = lines[0].strip()
            
            # 简单的标题检测逻辑
            if len(first_line) < 50 and len(text.strip()) < 200 and not any(char.isdigit() for char in first_line):
                # 检查字体大小（如果可用）
                spans = page.get_text("dict")["blocks"][block_no-1].get("lines", [])
                max_font_size = 0
                for line in spans:
                    for span in line.get("spans", []):
                        max_font_size = max(max_font_size, span.get("size", 0))
                
                if max_font_size > 16:
                    category = "Title"
                elif max_font_size > 12:
                    category = "Header"
            
            # 检测列表项
            if first_line.startswith(('- ', '• ', '* ', '+ ')):
                category = "ListItem"
            
            # 创建元数据
            metadata = ElementMetadata(
                page_number=page_num,
                coordinates={"x0": x0, "y0": y0, "x1": x1, "y1": y1}
            )
            
            # 创建元素
            element = PDFElement(
                category=category,
                text=text.strip(),
                metadata=metadata
            )
            
            elements.append(element)
            
            # 显示处理进度
            if (block_idx + 1) % 10 == 0 or block_idx + 1 == len(blocks):
                print(f"[阶段1] 页面 {page_num} 处理进度: {block_idx + 1}/{len(blocks)} 块")
    
    # 尝试检测表格
    print(f"[阶段1] 开始检测表格内容...")
    table_count = 0
    for page_num, page in enumerate(doc, start=1):
        # 使用PyMuPDF的表格检测功能
        try:
            tabs = page.find_tables()
            if tabs:
                print(f"[阶段1] 页面 {page_num} 发现 {len(tabs.tables)} 个表格")
                for tab_idx, table in enumerate(tabs.tables):
                    # 提取表格为HTML或简单文本
                    table_html = table.to_html()
                    table_text = table.to_text()
                    
                    if table_html:
                        # 创建表格元素
                        metadata = ElementMetadata(
                            page_number=page_num,
                            text_as_html=table_html
                        )
                        
                        element = PDFElement(
                            category="Table",
                            text=table_text,
                            metadata=metadata
                        )
                        
                        elements.append(element)
                        table_count += 1
                        print(f"[阶段1] 页面 {page_num} 提取表格 {tab_idx + 1}")
        except Exception as e:
            print(f"[阶段1] 页面 {page_num} 表格检测出错: {e}")
            # 继续处理下一页
    
    duration = time.time() - start_time
    print(f"[阶段1] 提取完成，耗时: {duration:.2f}秒")
    print(f"[阶段1] 提取到 {len(elements)} 个元素")
    print(f"[阶段1] 其中包含 {table_count} 个表格")
    
    # 对元素按页面和坐标进行排序
    elements.sort(key=lambda x: (x.metadata.page_number, x.metadata.coordinates.get("y0", 0), x.metadata.coordinates.get("x0", 0)))
    print(f"[阶段1] 元素已按页面顺序和位置排序")
    
except PermissionError as e:
    print(f"[阶段1] 权限错误: 无法访问文件 {pdf_path}")
    print(f"[阶段1] 错误详情: {e}")
    raise
except Exception as e:
    print(f"[阶段1] 提取过程中出错: {type(e).__name__}: {e}")
    raise
finally:
    # 确保文档关闭
    if doc is not None:
        doc.close()
        print(f"[阶段1] 已关闭PDF文档")

# Step 2: 提取图片并保存
start_time = time.time()
print(f"[阶段2] 开始提取图片并保存...")

# 打开PDF文档
doc = None
try:
    doc = fitz.open(pdf_path)
    print(f"[阶段2] 成功打开PDF，总页数: {len(doc)}")
    
    image_map = {}  # 映射 page_num -> list of image paths
    total_images = 0
    
    for page_num, page in enumerate(doc, start=1):
        print(f"[阶段2] 处理页面 {page_num}/{len(doc)}...")
        image_map[page_num] = []
        
        # 先记录文本块的边界，用于过滤掉可能是文本的图片
        text_blocks = page.get_text("blocks")
        text_rects = [fitz.Rect(block[0], block[1], block[2], block[3]) for block in text_blocks]
        
        images = page.get_images(full=True)
        print(f"[阶段2] 页面 {page_num} 包含 {len(images)} 张图片")
        
        for img_index, img in enumerate(images, start=1):
            xref = img[0]
            print(f"[阶段2] 页面 {page_num}，提取图片 {img_index}/{len(images)}，xref={xref}")
            
            # 尝试获取图片的位置信息
            img_rect = None
            for annot in page.annots():
                if annot.type[0] == 8 and annot.info.get("image") == xref:
                    img_rect = annot.rect
                    break
            
            # 跳过看起来像文本的图片（如果图片区域与文本块高度重叠）
            is_likely_text = False
            if img_rect:
                for text_rect in text_rects:
                    # 计算重叠面积比例
                    intersection = img_rect.intersect(text_rect)
                    overlap_ratio = intersection.area / img_rect.area if img_rect.area > 0 else 0
                    if overlap_ratio > 0.8:
                        print(f"[阶段2] 页面 {page_num}，图片 {img_index} 看起来是文本，跳过")
                        is_likely_text = True
                        break
            
            if is_likely_text:
                continue
            
            try:
                pix = fitz.Pixmap(doc, xref)
                img_path = os.path.join(output_dir, f"page{page_num}_img{img_index}.png")
                
                # 检查图片大小，跳过非常小的图片
                if pix.width < 10 or pix.height < 10:
                    print(f"[阶段2] 页面 {page_num}，图片 {img_index} 太小 ({pix.width}x{pix.height})，跳过")
                    pix = None
                    continue
                
                if pix.n < 5:  # RGB / Gray
                    print(f"[阶段2] 保存图片 {img_path} (RGB/Gray)")
                    pix.save(img_path)
                else:  # CMYK 转 RGB
                    print(f"[阶段2] 保存图片 {img_path} (CMYK转RGB)")
                    pix = fitz.Pixmap(fitz.csRGB, pix)
                    pix.save(img_path)
                
                image_map[page_num].append(img_path)
                total_images += 1
                
                # 创建图片元素
                metadata = ElementMetadata(
                    page_number=page_num,
                    coordinates={"x0": img_rect.x0, "y0": img_rect.y0, "x1": img_rect.x1, "y1": img_rect.y1} if img_rect else {}
                )
                
                image_element = PDFElement(
                    category="Image",
                    text=f"Image at page {page_num}",
                    metadata=metadata
                )
                
                elements.append(image_element)
                
            except Exception as img_error:
                print(f"[阶段2] 页面 {page_num}，处理图片 {img_index} 时出错: {img_error}")
            finally:
                # 释放资源
                if 'pix' in locals() and pix is not None:
                    pix = None
    
    duration = time.time() - start_time
    print(f"[阶段2] 图片提取完成，耗时: {duration:.2f}秒")
    print(f"[阶段2] 总共提取 {total_images} 张图片")
    
    # 再次排序元素，确保新添加的图片元素也在正确位置
    elements.sort(key=lambda x: (x.metadata.page_number, x.metadata.coordinates.get("y0", 0), x.metadata.coordinates.get("x0", 0)))
    print(f"[阶段2] 元素已重新排序")
    
except Exception as e:
    print(f"[阶段2] 图片提取过程中出错: {e}")
    raise
finally:
    # 确保文档关闭
    if doc is not None:
        doc.close()
        print(f"[阶段2] 已关闭PDF文档")

# Step 3: 转换为 Markdown
start_time = time.time()
print(f"[阶段3] 开始转换为Markdown格式...")

md_lines = []
inserted_images = set()  # 用来记录已经插入过的图片，避免重复
cat_counts = {}

# 检查elements是否为空
if not elements:
    print(f"[阶段3] 警告: 没有提取到任何元素，无法生成Markdown")
else:
    print(f"[阶段3] 开始处理 {len(elements)} 个元素...")
    
    for idx, el in enumerate(elements):
        # 每处理10个元素显示一次进度
        if (idx + 1) % 10 == 0 or idx + 1 == len(elements):
            print(f"[阶段3] 处理进度: {idx + 1}/{len(elements)}")
        
        try:
            cat = el.category
            text = el.text if hasattr(el, 'text') else ''
            
            # 更新类型计数
            if cat in cat_counts:
                cat_counts[cat] += 1
            else:
                cat_counts[cat] = 1
            
            # 获取页码
            page_num = None
            if hasattr(el, 'metadata') and hasattr(el.metadata, 'page_number'):
                page_num = el.metadata.page_number
            
            # 根据元素类型应用不同的Markdown格式
            if cat == "Title" and text.strip().startswith("- "):
                md_lines.append(text + "\n")
            elif cat == "Title":
                # 简单的标题级别检测
                lines = text.strip().split('\n')
                if len(lines) == 1 and len(text) < 50:
                    md_lines.append(f"# {text}\n")
                else:
                    md_lines.append(f"## {text}\n")
            elif cat in ["Header", "Subheader"]:
                md_lines.append(f"## {text}\n")
            elif cat == "ListItem":
                # 保留列表格式
                md_lines.append(text + "\n")
            elif cat == "Table":
                if hasattr(el.metadata, "text_as_html") and el.metadata.text_as_html:
                    try:
                        from html2text import html2text
                        print(f"[阶段3] 转换表格内容为Markdown")
                        md_lines.append(html2text(el.metadata.text_as_html) + "\n")
                    except ImportError:
                        print(f"[阶段3] 警告: 缺少html2text库，将使用表格文本")
                        md_lines.append("\n**表格**\n\n" + el.text + "\n")
                else:
                    md_lines.append("\n**表格**\n\n" + el.text + "\n")
            elif cat == "Image":
                # 避免重复插入：只插入当前图片对应的文件
                if page_num and page_num in image_map:
                    for img_path in image_map.get(page_num, []):
                        if img_path not in inserted_images:
                            md_lines.append(f"![Image](./{img_path})\n")
                            inserted_images.add(img_path)
                            print(f"[阶段3] 插入图片: {img_path}")
            else:  # 普通文本
                # 清理文本，移除多余的空行
                clean_text = '\n'.join([line for line in text.split('\n') if line.strip()])
                md_lines.append(clean_text + "\n")
        except Exception as e:
            print(f"[阶段3] 处理元素 #{idx+1} 时出错: {e}")
            # 继续处理下一个元素
    
    # 打印元素类型统计
    print(f"[阶段3] 元素类型统计:")
    for cat, count in cat_counts.items():
        print(f"  - {cat}: {count}个")

duration = time.time() - start_time
print(f"[阶段3] Markdown转换完成，耗时: {duration:.2f}秒")
print(f"[阶段3] 生成 {len(md_lines)} 行Markdown内容")
print(f"[阶段3] 插入 {len(inserted_images)} 张图片")

# Step 4: 写入 Markdown 文件
start_time = time.time()
print(f"[阶段4] 开始写入Markdown文件...")

output_md = "output.md"

# 检查md_lines是否有内容
if not md_lines:
    print(f"[阶段4] 警告: 没有生成任何Markdown内容")
    # 至少写入一个空文件
    with open(output_md, "w", encoding="utf-8") as f:
        f.write("# 空文档\n\n没有从PDF中提取到内容")
    print(f"[阶段4] 已创建空Markdown文件")
else:
    print(f"[阶段4] 写入 {len(md_lines)} 行内容到 {output_md}")
    with open(output_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    
    # 检查文件大小
    file_size = os.path.getsize(output_md) if os.path.exists(output_md) else 0
    print(f"[阶段4] 文件写入完成，文件大小: {file_size} 字节")

duration = time.time() - start_time
print(f"[阶段4] 写入操作完成，耗时: {duration:.2f}秒")

# 最终统计信息
print(f"\n[完成] PDF转Markdown任务执行完毕")
print(f"✅ 转换完成，已生成 {output_md} 和 {output_dir}/ 图片文件夹")
print(f"🗂️  转换统计:")
print(f"  - 输入PDF: {pdf_path}")
print(f"  - 输出MD文件: {output_md}")
print(f"  - 图片目录: {output_dir}")
print(f"  - Markdown行数: {len(md_lines)}")
print(f"  - 插入图片数: {len(inserted_images)}")
if 'cat_counts' in locals():
    print(f"  - 元素类型统计: {', '.join([f'{k}:{v}' for k, v in cat_counts.items()])}")