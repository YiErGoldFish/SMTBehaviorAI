"""
静态文件服务器
用于托管Vue SPA应用，支持前端路由
"""

import os
import sys
import mimetypes
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse
import threading

from config.LoggerSetting import LOGGER


class SPAHandler(SimpleHTTPRequestHandler):
    """SPA应用请求处理器，支持前端路由和API代理转发"""
    
    static_dir = None
    api_port = None
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.static_dir, **kwargs)
    
    def do_GET(self):
        """处理GET请求，支持SPA路由和API代理"""
        parsed = urlparse(self.path)
        path = parsed.path
        
        if path.startswith('/api/'):
            self._proxy_api_request(path)
            return
        
        if self.static_dir is None:
            self.send_error(500, "Static directory not configured")
            return
        
        file_path = os.path.join(self.static_dir, path.lstrip('/'))
        
        if os.path.isfile(file_path):
            super().do_GET()
        else:
            index_path = os.path.join(self.static_dir, 'index.html')
            if os.path.isfile(index_path):
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                with open(index_path, 'rb') as f:
                    self.wfile.write(f.read())
            else:
                self.send_error(404, "File not found")
    
    def do_OPTIONS(self):
        """处理CORS预检请求"""
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith('/api/'):
            self.send_response(200)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.end_headers()
        else:
            super().do_OPTIONS()
    
    def _proxy_api_request(self, path):
        """代理API请求到DataAPIServer"""
        import urllib.request
        
        port = self.api_port or 8000
        try:
            url = f'http://127.0.0.1:{port}{path}'
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=10) as resp:
                self.send_response(resp.status)
                for key, val in resp.getheaders():
                    if key.lower() not in ('transfer-encoding', 'connection'):
                        self.send_header(key, val)
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(resp.read())
        except Exception as e:
            LOGGER.error(f"API代理请求失败: {e}")
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            import json
            self.wfile.write(json.dumps({'error': f'API代理错误: {e}'}).encode('utf-8'))
    
    def log_message(self, format, *args):
        """自定义日志格式"""
        LOGGER.debug(f"HTTP请求: {args[0]}")


class StaticFileServer:
    """静态文件服务器"""
    
    _instance = None
    
    def __init__(self):
        if StaticFileServer._instance is not None:
            raise RuntimeError("StaticFileServer is a singleton!")
        StaticFileServer._instance = self
        
        self._server = None
        self._thread = None
        self._port = None
        self._running = False
    
    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def start(self, static_dir, port=8080, api_port=None):
        """启动静态文件服务器
        
        :param static_dir: 静态文件目录
        :param port: HTTP服务器端口
        :param api_port: API代理目标端口（DataAPIServer端口）
        """
        if self._running:
            return self._port
        
        if not os.path.exists(static_dir):
            LOGGER.error(f"静态文件目录不存在: {static_dir}")
            return None
        
        SPAHandler.static_dir = static_dir
        SPAHandler.api_port = api_port
        
        for try_port in range(port, port + 100):
            try:
                self._server = HTTPServer(('127.0.0.1', try_port), SPAHandler)
                self._port = try_port
                break
            except OSError:
                continue
        
        if self._server is None:
            LOGGER.error("无法找到可用端口启动静态文件服务器")
            return None
        
        self._running = True
        self._thread = threading.Thread(target=self._run_server, daemon=True)
        self._thread.start()
        
        LOGGER.info(f"静态文件服务器已启动，端口: {self._port}, 目录: {static_dir}")
        return self._port
    
    def _run_server(self):
        """运行服务器"""
        try:
            self._server.serve_forever()
        except Exception as e:
            LOGGER.error(f"静态文件服务器错误: {e}")
    
    def stop(self):
        """停止服务器"""
        if self._server:
            self._server.shutdown()
            self._running = False
            LOGGER.info("静态文件服务器已停止")
    
    def get_port(self):
        """获取当前端口"""
        return self._port
    
    def is_running(self):
        """检查是否运行中"""
        return self._running
