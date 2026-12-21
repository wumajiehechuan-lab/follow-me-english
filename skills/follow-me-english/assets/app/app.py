"""跟我读英语——本地朗读页 Web 服务。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from modules.store import DataError, DataStore

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="跟我读英语", version="1.0.0")
store = DataStore()

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------- 请求模型


class ItemIn(BaseModel):
    """单个朗读条目。"""

    type: str = "word"
    text: str
    phonetic: str | None = None
    translation: str | None = None


class SectionIn(BaseModel):
    """内容分组，对应输入中的章节或段落。"""

    title: str = ""
    items: list[ItemIn] = Field(default_factory=list)


class PageIn(BaseModel):
    """新建朗读页的请求体。"""

    id: str | None = None
    title: str | None = None
    created_at: str | None = None
    folder_id: str | None = None
    favorite: bool = False
    source_files: list[str] = Field(default_factory=list)
    sections: list[SectionIn] = Field(default_factory=list)


class PagePatch(BaseModel):
    """朗读页的部分更新。"""

    title: str | None = None
    folder_id: str | None = None
    favorite: bool | None = None


class OrderIn(BaseModel):
    """导航栏排序。"""

    ids: list[str] = Field(default_factory=list)


class FolderIn(BaseModel):
    """新建文件夹。"""

    name: str
    parent_id: str | None = None


class FolderPatch(BaseModel):
    """文件夹重命名或调整层级。"""

    name: str | None = None
    parent_id: str | None = None


# ---------------------------------------------------------------------- 页面


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """返回单页前端入口。"""
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    """服务健康检查，返回数据目录用于区分不同 HOME 的实例。"""
    state = store.get_state()
    return {
        "status": "ok",
        "version": "1.0.0",
        "page_count": state["page_count"],
        "data_dir": str(store.data_dir),
    }


@app.get("/api/state")
def api_state() -> dict[str, Any]:
    """返回导航栏所需的文件夹与朗读页列表。"""
    return store.get_state()


@app.get("/api/search")
def api_search(q: str = Query(default="")) -> dict[str, Any]:
    """按标题与内容搜索朗读页。"""
    return {"ids": store.search(q)}


# ---------------------------------------------------------------------- 朗读页


@app.post("/api/pages", status_code=201)
def api_create_page(payload: PageIn) -> dict[str, Any]:
    """新建朗读页。"""
    try:
        return store.create_page(payload.model_dump(exclude_none=True))
    except DataError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/pages/{page_id}")
def api_get_page(page_id: str) -> dict[str, Any]:
    """读取单个朗读页的完整内容。"""
    try:
        page = store.get_page(page_id)
    except DataError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if page is None:
        raise HTTPException(status_code=404, detail="朗读页不存在")
    return page


@app.patch("/api/pages/{page_id}")
def api_update_page(page_id: str, body: PagePatch) -> dict[str, Any]:
    """更新朗读页名称、所属文件夹或收藏状态。"""
    fields = body.model_fields_set
    changes: dict[str, Any] = {}
    if "title" in fields:
        changes["title"] = body.title
    if "folder_id" in fields:
        changes["folder_id"] = body.folder_id
    if "favorite" in fields:
        if body.favorite is None:
            raise HTTPException(status_code=400, detail="收藏状态不合法")
        changes["favorite"] = body.favorite
    if not changes:
        raise HTTPException(status_code=400, detail="没有需要更新的字段")
    try:
        return store.update_page(page_id, **changes)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="朗读页不存在") from exc
    except DataError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/pages/{page_id}", status_code=204)
def api_delete_page(page_id: str) -> Response:
    """删除朗读页。"""
    try:
        store.delete_page(page_id)
    except (KeyError, DataError) as exc:
        raise HTTPException(status_code=404, detail="朗读页不存在") from exc
    return Response(status_code=204)


@app.post("/api/pages/order")
def api_reorder_pages(body: OrderIn) -> dict[str, Any]:
    """保存导航栏朗读页顺序。"""
    return {"page_order": store.reorder_pages(body.ids)}


# ---------------------------------------------------------------------- 文件夹


@app.post("/api/folders", status_code=201)
def api_create_folder(body: FolderIn) -> dict[str, Any]:
    """新建文件夹。"""
    try:
        return store.create_folder(body.name, body.parent_id)
    except DataError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/folders/{folder_id}")
def api_update_folder(folder_id: str, body: FolderPatch) -> dict[str, Any]:
    """重命名文件夹或调整层级。"""
    fields = body.model_fields_set
    changes: dict[str, Any] = {}
    if "name" in fields:
        changes["name"] = body.name
    if "parent_id" in fields:
        changes["parent_id"] = body.parent_id
    if not changes:
        raise HTTPException(status_code=400, detail="没有需要更新的字段")
    try:
        return store.update_folder(folder_id, **changes)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="文件夹不存在") from exc
    except DataError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/folders/{folder_id}", status_code=204)
def api_delete_folder(folder_id: str) -> Response:
    """删除文件夹，其中的内容上移到上一层。"""
    try:
        store.delete_folder(folder_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="文件夹不存在") from exc
    return Response(status_code=204)
