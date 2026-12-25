# -*- coding: utf-8 -*-
"""viewer/serve.py — 本地静态服务 + 自动打开浏览器（供 启动Web查看器.bat / MENU 选 10 用）

- 只监听 127.0.0.1:8765（不对外网开放）；端口已占用时直接再开一个页面
- pythonw 无控制台: 关闭请求日志；.wasm / .glb / .js 补 MIME
- 环境变量 GDU_WEB_NO_BROWSER=1 时不自动开浏览器（自动化测试用）
"""
import functools
import http.server
import os
import socketserver
import threading
import time
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = 8765
URL = 'http://127.0.0.1:%d/' % PORT


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map)
    extensions_map.update({
        '.js': 'text/javascript; charset=utf-8',
        '.wasm': 'application/wasm',
        '.glb': 'model/gltf-binary',
    })

    def log_message(self, fmt, *args):       # pythonw: sys.stderr 为 None, 不能写日志
        pass


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _open_browser():
    time.sleep(0.7)
    try:
        webbrowser.open(URL)
    except Exception:
        pass


def main():
    no_browser = os.environ.get('GDU_WEB_NO_BROWSER') == '1'
    try:
        srv = Server(('127.0.0.1', PORT), functools.partial(Handler, directory=ROOT))
    except OSError:
        if not no_browser:
            webbrowser.open(URL)             # 端口已有查看器服务在跑 → 直接开页面
        return
    if not no_browser:
        threading.Thread(target=_open_browser, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
