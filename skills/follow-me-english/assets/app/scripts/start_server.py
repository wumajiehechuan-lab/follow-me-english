"""启动「跟我读英语」本地 Web 服务，并输出本机与局域网访问地址。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import uvicorn

from utils.network import find_available_port, get_local_ips, is_port_available


def main() -> int:
    """解析参数、选择端口并启动 uvicorn。"""
    parser = argparse.ArgumentParser(description="启动跟我读英语本地服务")
    parser.add_argument("--port", type=int, default=8000, help="监听端口，默认 8000")
    parser.add_argument("--host", default="0.0.0.0", help="监听地址，默认 0.0.0.0（允许局域网访问）")
    parser.add_argument("--no-auto-port", action="store_true", help="端口被占用时直接报错，不自动切换")
    parser.add_argument("--reload", action="store_true", help="开发模式，代码变更自动重启")
    args = parser.parse_args()

    port = args.port
    if not is_port_available(port, args.host):
        if args.no_auto_port:
            print(f"端口 {port} 已被占用，请更换端口后重试。", file=sys.stderr)
            return 1
        try:
            port = find_available_port(port, host=args.host)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"端口 {args.port} 已被占用，改用 {port}。")

    print("启动成功", flush=True)
    print(f"本机访问：http://127.0.0.1:{port}", flush=True)
    local_ips = get_local_ips()
    if local_ips:
        for ip in local_ips:
            print(f"局域网访问：http://{ip}:{port}", flush=True)
    else:
        print("局域网访问：未检测到可用网卡地址", flush=True)
    print("按 Ctrl+C 停止服务。", flush=True)

    uvicorn.run("app:app", host=args.host, port=port, reload=args.reload, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
