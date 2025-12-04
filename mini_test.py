#!/usr/bin/env python3
# -*- coding: utf-8 -*-

print("[1] 脚本开始执行")

# 测试基本导入
print("[2] 开始导入基本模块")
import os
import time
print("[2] 基本模块导入成功")

# 测试文件访问
print("[3] 测试文件访问")
pdf_path = "0.LangChain技术生态介绍.pdf"
print(f"[3] PDF文件路径: {pdf_path}")
if os.path.exists(pdf_path):
    print(f"[3] 文件存在，大小: {os.path.getsize(pdf_path)/1024:.2f} KB")
else:
    print(f"[3] 警告: 文件不存在: {pdf_path}")

# 测试PyMuPDF导入
print("[4] 测试PyMuPDF导入")
try:
    import fitz
    print("[4] PyMuPDF导入成功")
    # 尝试打开PDF
    if os.path.exists(pdf_path):
        doc = fitz.open(pdf_path)
        print(f"[4] 成功打开PDF，页数: {len(doc)}")
        doc.close()
    else:
        print("[4] 跳过PDF打开测试，文件不存在")
except Exception as e:
    print(f"[4] PyMuPDF导入或使用失败: {e}")

# 测试unstructured库导入（分步骤）
print("[5] 测试unstructured库导入（分步）")
try:
    print("[5.1] 尝试导入unstructured基础模块")
    import unstructured
    print(f"[5.1] unstructured基础模块导入成功，版本: {getattr(unstructured, '__version__', '未知')}")
    
    print("[5.2] 尝试导入unstructured.partition基础模块")
    from unstructured.partition import base
    print("[5.2] unstructured.partition基础模块导入成功")
    
    print("[5.3] 尝试导入unstructured.partition.pdf模块")
    from unstructured.partition.pdf import partition_pdf
    print("[5.3] unstructured.partition.pdf模块导入成功")
except Exception as e:
    print(f"[5] unstructured库导入失败: {type(e).__name__}: {e}")
    
print("[6] 脚本执行完成")