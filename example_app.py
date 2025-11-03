#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
示例Python应用程序
这个脚本创建一个简单的Web服务器，用于演示从创建文件到部署运行的完整流程。
"""

import http.server
import socketserver
import json
from datetime import datetime

PORT = 8000

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        # 设置响应头
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        
        # 准备响应数据
        response_data = {
            "message": "Hello from deployed Python application!",
            "timestamp": datetime.now().isoformat(),
            "server_info": "Python HTTP Server"
        }
        
        # 发送响应
        self.wfile.write(json.dumps(response_data).encode('utf-8'))
    
    def log_message(self, format, *args):
        # 禁用默认日志输出
        return

def run_server():
    print(f"Starting server at http://localhost:{PORT}")
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped by user")
            httpd.shutdown()

if __name__ == "__main__":
    run_server()