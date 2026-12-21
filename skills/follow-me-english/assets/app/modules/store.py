"""朗读页、文件夹与导航顺序的本地 JSON 持久化。

数据目录解析顺序：
    1. 显式传入的 data_dir 参数
    2. 环境变量 FOLLOW_ME_ENGLISH_HOME 下的 data/
    3. 源码旁的 data/（仓库直接运行时的默认位置）

数据目录结构：
    data/
    ├── folders.json          # 文件夹列表
    ├── navigation.json       # 朗读页排序
    └── reading_pages/        # 每个朗读页一个 JSON 文件

所有写操作都先写临时文件再原子替换，避免写入中断导致数据损坏。
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TZ = timezone(timedelta(hours=8))
ITEM_TYPES = ("word", "phrase", "sentence")
_UNSET = object()


class DataError(ValueError):
    """数据校验失败，调用方应转成 400 响应。"""


def now_iso() -> str:
    """返回带时区的当前时间字符串。"""
    return datetime.now(TZ).isoformat(timespec="seconds")


def resolve_data_dir(data_dir: Path | None = None) -> Path:
    """解析数据目录：显式参数 > FOLLOW_ME_ENGLISH_HOME/data > 源码旁 data/。"""
    if data_dir is not None:
        return Path(data_dir)
    home = os.environ.get("FOLLOW_ME_ENGLISH_HOME", "").strip()
    if home:
        return Path(home).expanduser().resolve() / "data"
    return Path(__file__).resolve().parent.parent / "data"


class DataStore:
    """朗读页数据的读写入口，进程内通过可重入锁保证串行写入。"""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = resolve_data_dir(data_dir)
        self.pages_dir = self.data_dir / "reading_pages"
        self.folders_file = self.data_dir / "folders.json"
        self.nav_file = self.data_dir / "navigation.json"
        self._lock = threading.RLock()
        self._bootstrap()

    # ------------------------------------------------------------------ 基础读写

    def _bootstrap(self) -> None:
        self.pages_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            if not self.folders_file.exists():
                self._write_json(self.folders_file, {"folders": []})
            if not self.nav_file.exists():
                self._write_json(self.nav_file, {"page_order": []})

    @staticmethod
    def _read_json(path: Path, default: Any) -> Any:
        try:
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError):
            return default

    @staticmethod
    def _write_json(path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def _folders(self) -> list[dict[str, Any]]:
        data = self._read_json(self.folders_file, {"folders": []})
        folders = data.get("folders") if isinstance(data, dict) else None
        return folders if isinstance(folders, list) else []

    def _save_folders(self, folders: list[dict[str, Any]]) -> None:
        self._write_json(self.folders_file, {"folders": folders})

    def _page_order(self) -> list[str]:
        data = self._read_json(self.nav_file, {"page_order": []})
        order = data.get("page_order") if isinstance(data, dict) else None
        return [str(item) for item in order] if isinstance(order, list) else []

    def _save_order(self, order: list[str]) -> None:
        self._write_json(self.nav_file, {"page_order": list(order)})

    # ------------------------------------------------------------------ 朗读页读取

    def _page_path(self, page_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", page_id or ""):
            raise DataError("朗读页 ID 不合法")
        return self.pages_dir / f"{page_id}.json"

    def _page_files(self) -> list[Path]:
        return sorted(self.pages_dir.glob("*.json"))

    def get_page(self, page_id: str) -> dict[str, Any] | None:
        """读取单个朗读页，不存在时返回 None。"""
        path = self._page_path(page_id)
        if not path.exists():
            return None
        data = self._read_json(path, None)
        return data if isinstance(data, dict) else None

    def get_state(self) -> dict[str, Any]:
        """返回导航栏所需的文件夹与朗读页元数据。"""
        with self._lock:
            folders = sorted(
                self._folders(),
                key=lambda item: (str(item.get("created_at") or ""), str(item.get("name") or "")),
            )
            order = self._page_order()
            order_index = {page_id: index for index, page_id in enumerate(order)}
            metas: list[dict[str, Any]] = []
            for path in self._page_files():
                page = self._read_json(path, None)
                if isinstance(page, dict):
                    metas.append(self._meta(page, path.stem))
            metas.sort(key=lambda meta: (order_index.get(meta["id"], len(order)), str(meta.get("created_at") or "")))
            for index, meta in enumerate(metas):
                meta["order"] = index
            return {"folders": folders, "pages": metas, "page_count": len(metas)}

    @staticmethod
    def _meta(page: dict[str, Any], page_id: str) -> dict[str, Any]:
        return {
            "id": str(page.get("id") or page_id),
            "title": str(page.get("title") or "未命名朗读页"),
            "created_at": page.get("created_at"),
            "folder_id": page.get("folder_id") or None,
            "favorite": bool(page.get("favorite")),
        }

    # ------------------------------------------------------------------ 朗读页写入

    def create_page(self, payload: dict[str, Any]) -> dict[str, Any]:
        """新建朗读页，永不覆盖已存在的页面。"""
        if not isinstance(payload, dict):
            raise DataError("朗读页数据格式不正确")
        with self._lock:
            folder_ids = {str(folder["id"]) for folder in self._folders() if "id" in folder}
            page_id = str(payload.get("id") or self._next_page_id()).strip()
            path = self._page_path(page_id)
            if path.exists():
                raise DataError(f"朗读页 ID {page_id} 已存在，不能覆盖历史内容")
            page = self._normalize_page(payload, page_id, folder_ids)
            self._write_json(path, page)
            order = [item for item in self._page_order() if item != page_id]
            order.append(page_id)
            self._save_order(order)
            return page

    def _next_page_id(self) -> str:
        numbers = [
            int(match.group(1))
            for path in self._page_files()
            if (match := re.fullmatch(r"page_(\d+)", path.stem))
        ]
        return f"page_{(max(numbers) + 1) if numbers else 1:03d}"

    def _normalize_page(self, payload: dict[str, Any], page_id: str, folder_ids: set[str]) -> dict[str, Any]:
        title = str(payload.get("title") or "").strip() or "未命名朗读页"
        folder_id = payload.get("folder_id") or None
        if folder_id is not None and str(folder_id) not in folder_ids:
            raise DataError("指定的文件夹不存在")
        raw_sections = payload.get("sections")
        if not isinstance(raw_sections, list) or not raw_sections:
            raise DataError("朗读页至少需要一个内容分组")

        sections: list[dict[str, Any]] = []
        for raw_section in raw_sections:
            if not isinstance(raw_section, dict):
                raise DataError("内容分组格式不正确")
            raw_items = raw_section.get("items")
            if not isinstance(raw_items, list):
                raise DataError("内容分组缺少条目列表")
            items = [item for item in (self._normalize_item(raw) for raw in raw_items) if item]
            if items:
                sections.append({"title": str(raw_section.get("title") or "").strip(), "items": items})
        if not sections:
            raise DataError("朗读页至少需要一个可朗读条目")

        source_files = payload.get("source_files") or []
        if not isinstance(source_files, list):
            raise DataError("来源文件列表格式不正确")

        return {
            "id": page_id,
            "title": title[:120],
            "created_at": str(payload.get("created_at") or now_iso()),
            "folder_id": str(folder_id) if folder_id else None,
            "favorite": bool(payload.get("favorite")),
            "source_files": [str(name) for name in source_files],
            "sections": sections,
        }

    @staticmethod
    def _normalize_item(raw: Any) -> dict[str, Any] | None:
        if not isinstance(raw, dict):
            raise DataError("朗读条目格式不正确")
        text = str(raw.get("text") or "").strip()
        if not text:
            return None
        item_type = str(raw.get("type") or "word").strip()
        if item_type not in ITEM_TYPES:
            raise DataError(f"未知的内容类型：{item_type}")
        item: dict[str, Any] = {"type": item_type, "text": text}
        phonetic = str(raw.get("phonetic") or "").strip()
        if phonetic:
            item["phonetic"] = phonetic
        translation = str(raw.get("translation") or "").strip()
        if translation:
            item["translation"] = translation
        return item

    def update_page(
        self,
        page_id: str,
        *,
        title: Any = _UNSET,
        folder_id: Any = _UNSET,
        favorite: Any = _UNSET,
    ) -> dict[str, Any]:
        """更新朗读页的名称、所属文件夹或收藏状态。"""
        with self._lock:
            page = self.get_page(page_id)
            if page is None:
                raise KeyError(page_id)
            if title is not _UNSET:
                new_title = str(title or "").strip()
                if not new_title:
                    raise DataError("朗读页名称不能为空")
                page["title"] = new_title[:120]
            if folder_id is not _UNSET:
                if folder_id is not None:
                    folder_ids = {str(folder["id"]) for folder in self._folders() if "id" in folder}
                    if str(folder_id) not in folder_ids:
                        raise DataError("指定的文件夹不存在")
                page["folder_id"] = str(folder_id) if folder_id else None
            if favorite is not _UNSET:
                page["favorite"] = bool(favorite)
            self._write_json(self._page_path(page_id), page)
            return page

    def delete_page(self, page_id: str) -> None:
        """删除朗读页及其导航顺序记录。"""
        with self._lock:
            path = self._page_path(page_id)
            if not path.exists():
                raise KeyError(page_id)
            path.unlink()
            self._save_order([item for item in self._page_order() if item != page_id])

    def reorder_pages(self, ordered_ids: list[str]) -> list[str]:
        """按给定顺序重排朗读页，未知 ID 自动忽略并在末尾补齐。"""
        with self._lock:
            existing = [path.stem for path in self._page_files()]
            existing_set = set(existing)
            wanted: list[str] = []
            for page_id in ordered_ids:
                page_id = str(page_id)
                if page_id in existing_set and page_id not in wanted:
                    wanted.append(page_id)
            wanted_set = set(wanted)
            final = wanted + [item for item in self._page_order() if item in existing_set and item not in wanted_set]
            final_set = set(final)
            final += [item for item in existing if item not in final_set]
            self._save_order(final)
            return final

    def search(self, query: str) -> list[str]:
        """在朗读页标题、分组标题和条目内容中做不区分大小写的包含搜索。"""
        keyword = (query or "").strip().lower()
        if not keyword:
            return []
        hits: list[str] = []
        for path in self._page_files():
            page = self._read_json(path, None)
            if not isinstance(page, dict):
                continue
            chunks = [str(page.get("title") or "")]
            for section in page.get("sections") or []:
                if not isinstance(section, dict):
                    continue
                chunks.append(str(section.get("title") or ""))
                for item in section.get("items") or []:
                    if not isinstance(item, dict):
                        continue
                    chunks.extend(
                        [
                            str(item.get("text") or ""),
                            str(item.get("translation") or ""),
                            str(item.get("phonetic") or ""),
                        ]
                    )
            if keyword in "\n".join(chunks).lower():
                hits.append(str(page.get("id") or path.stem))
        return hits

    # ------------------------------------------------------------------ 文件夹

    def create_folder(self, name: str, parent_id: str | None = None) -> dict[str, Any]:
        """新建文件夹，最多两级嵌套。"""
        folder_name = str(name or "").strip()
        if not folder_name:
            raise DataError("文件夹名称不能为空")
        with self._lock:
            folders = self._folders()
            if parent_id:
                parent = next((item for item in folders if item.get("id") == parent_id), None)
                if parent is None:
                    raise DataError("上级文件夹不存在")
                if parent.get("parent_id"):
                    raise DataError("文件夹最多支持两级嵌套")
            folder = {
                "id": self._next_folder_id(folders),
                "name": folder_name[:60],
                "parent_id": parent_id or None,
                "created_at": now_iso(),
            }
            folders.append(folder)
            self._save_folders(folders)
            return folder

    @staticmethod
    def _next_folder_id(folders: list[dict[str, Any]]) -> str:
        numbers = [
            int(match.group(1))
            for folder in folders
            if (match := re.fullmatch(r"folder_(\d+)", str(folder.get("id") or "")))
        ]
        return f"folder_{(max(numbers) + 1) if numbers else 1:03d}"

    def update_folder(
        self,
        folder_id: str,
        *,
        name: Any = _UNSET,
        parent_id: Any = _UNSET,
    ) -> dict[str, Any]:
        """重命名文件夹或调整层级。"""
        with self._lock:
            folders = self._folders()
            folder = next((item for item in folders if item.get("id") == folder_id), None)
            if folder is None:
                raise KeyError(folder_id)
            if name is not _UNSET:
                new_name = str(name or "").strip()
                if not new_name:
                    raise DataError("文件夹名称不能为空")
                folder["name"] = new_name[:60]
            if parent_id is not _UNSET:
                new_parent = parent_id or None
                if new_parent == folder_id:
                    raise DataError("不能把文件夹移动到自身")
                if new_parent is not None:
                    parent = next((item for item in folders if item.get("id") == new_parent), None)
                    if parent is None:
                        raise DataError("上级文件夹不存在")
                    if parent.get("parent_id"):
                        raise DataError("文件夹最多支持两级嵌套")
                    if parent.get("parent_id") == folder_id:
                        raise DataError("不能移动到自己的子文件夹")
                    if any(item.get("parent_id") == folder_id for item in folders):
                        raise DataError("该文件夹下已有子文件夹，不能再移动")
                folder["parent_id"] = new_parent
            self._save_folders(folders)
            return folder

    def delete_folder(self, folder_id: str) -> None:
        """删除文件夹，其中的子文件夹与朗读页上移到上一级。"""
        with self._lock:
            folders = self._folders()
            folder = next((item for item in folders if item.get("id") == folder_id), None)
            if folder is None:
                raise KeyError(folder_id)
            parent_id = folder.get("parent_id") or None
            remaining: list[dict[str, Any]] = []
            for item in folders:
                if item.get("id") == folder_id:
                    continue
                if item.get("parent_id") == folder_id:
                    item["parent_id"] = parent_id
                remaining.append(item)
            self._save_folders(remaining)
            for path in self._page_files():
                page = self._read_json(path, None)
                if isinstance(page, dict) and page.get("folder_id") == folder_id:
                    page["folder_id"] = parent_id
                    self._write_json(path, page)
