"""网络工具：获取本机与局域网访问地址、检查端口可用性。"""

from __future__ import annotations

import ipaddress
import socket


def get_local_ips() -> list[str]:
    """返回本机可用的局域网 IPv4 地址列表（排除回环与链路本地地址）。"""
    candidates: list[str] = []
    try:
        # UDP 探测默认出口地址，不会真正发包，无需联网
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.2)
            sock.connect(("8.8.8.8", 80))
            candidates.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            candidates.append(str(info[4][0]))
    except OSError:
        pass

    result: list[str] = []
    for candidate in candidates:
        try:
            address = ipaddress.IPv4Address(candidate)
        except ipaddress.AddressValueError:
            continue
        if address.is_loopback or address.is_link_local:
            continue
        if candidate not in result:
            result.append(candidate)
    return result


def is_port_available(port: int, host: str = "0.0.0.0") -> bool:
    """尝试绑定端口，判断端口是否可用。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError:
            return False
        return True


def find_available_port(preferred: int = 8000, attempts: int = 20, host: str = "0.0.0.0") -> int:
    """从 preferred 开始向后寻找可用端口。"""
    for port in range(preferred, preferred + attempts):
        if is_port_available(port, host):
            return port
    raise RuntimeError(f"端口 {preferred} - {preferred + attempts - 1} 均被占用")
