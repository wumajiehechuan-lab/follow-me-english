"""把 Agent 生成的朗读页 JSON 写入数据目录。

用法：
    python scripts/add_page.py page.json
    Get-Content page.json -Raw | python scripts/add_page.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from modules.store import DataError, DataStore


def main() -> int:
    """读取 JSON（文件或标准输入）并新建朗读页。"""
    parser = argparse.ArgumentParser(description="新增一个朗读页")
    parser.add_argument("json_file", nargs="?", help="朗读页 JSON 文件路径，缺省时从标准输入读取")
    args = parser.parse_args()

    if args.json_file:
        try:
            raw = Path(args.json_file).read_text(encoding="utf-8")
        except OSError as exc:
            print(f"无法读取文件：{exc}", file=sys.stderr)
            return 1
    else:
        raw = sys.stdin.read()

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"JSON 解析失败：{exc}", file=sys.stderr)
        return 1

    store = DataStore()
    try:
        page = store.create_page(payload)
    except DataError as exc:
        print(f"写入失败：{exc}", file=sys.stderr)
        return 1

    total = store.get_state()["page_count"]
    print(f"朗读页已生成：{page['title']}")
    print(f"页面 ID：{page['id']}")
    print(f"打开方式：在服务地址后加 #{page['id']}")
    print(f"当前共 {total} 个朗读页")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
