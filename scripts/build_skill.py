"""把仓库根目录的应用源码同步到 Skill 快照，并生成清单与分发包。

用法：
    python scripts/build_skill.py           # 同步 assets/app 并重建 zip
    python scripts/build_skill.py --check   # 只校验快照是否与源码一致，不写文件
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
SKILL_DIR = BASE_DIR / "skills" / "follow-me-english"
SNAPSHOT_DIR = SKILL_DIR / "assets" / "app"
MANIFEST_NAME = "app-manifest.json"
ZIP_PATH = BASE_DIR / "skills" / "follow-me-english.zip"

ROOT_FILES = ("app.py", "requirements.txt", "LICENSE")
ROOT_DIRS = ("modules", "static", "utils")
SCRIPT_FILES = ("scripts/start_server.py", "scripts/add_page.py")
MIN_PYTHON = "3.10"


def read_skill_version() -> str:
    """从 SKILL.md front matter 读取 version。"""
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    match = re.search(r"^version:\s*(\S+)\s*$", text, re.MULTILINE)
    if not match:
        raise ValueError("SKILL.md 缺少 version 字段")
    return match.group(1)


def source_files() -> list[Path]:
    """返回需要打包进快照的源码文件（相对仓库根目录）。"""
    files: list[Path] = [Path(name) for name in ROOT_FILES]
    for dirname in ROOT_DIRS:
        for path in sorted((BASE_DIR / dirname).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                files.append(path.relative_to(BASE_DIR))
    files.extend(Path(name) for name in SCRIPT_FILES)
    return sorted(files, key=lambda item: item.as_posix())


def sha256_of(path: Path) -> str:
    """计算文件 sha256 摘要。"""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(files: list[Path]) -> dict[str, Any]:
    """生成快照清单，记录版本、入口与每个文件的校验值。"""
    return {
        "name": "follow-me-english",
        "version": read_skill_version(),
        "min_python": MIN_PYTHON,
        "entry": "scripts/start_server.py",
        "requirements": "requirements.txt",
        "files": {rel.as_posix(): sha256_of(BASE_DIR / rel) for rel in files},
    }


def manifest_text(manifest: dict[str, Any]) -> str:
    """把清单序列化成稳定的 JSON 文本。"""
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def check() -> int:
    """校验快照目录与源码、manifest 是否一致。"""
    files = source_files()
    expected = build_manifest(files)
    problems: list[str] = []
    manifest_path = SNAPSHOT_DIR / MANIFEST_NAME
    if not manifest_path.exists():
        problems.append(f"缺少 {MANIFEST_NAME}")
    elif manifest_path.read_text(encoding="utf-8") != manifest_text(expected):
        problems.append(f"{MANIFEST_NAME} 与源码不一致")
    for rel in files:
        snapshot_file = SNAPSHOT_DIR / rel
        if not snapshot_file.exists():
            problems.append(f"缺少 {rel.as_posix()}")
        elif sha256_of(snapshot_file) != expected["files"][rel.as_posix()]:
            problems.append(f"内容不一致 {rel.as_posix()}")
    expected_names = set(expected["files"]) | {MANIFEST_NAME}
    for path in sorted(SNAPSHOT_DIR.rglob("*")):
        if path.is_file():
            rel_text = path.relative_to(SNAPSHOT_DIR).as_posix()
            if rel_text not in expected_names:
                problems.append(f"多余文件 {rel_text}")
    if problems:
        print("快照校验失败：")
        for item in problems:
            print(f"  - {item}")
        return 1
    print(f"快照校验通过：{len(files)} 个文件")
    return 0


def sync() -> int:
    """把源码复制到快照目录，更新清单并清理旧清单中记录的失效文件。"""
    files = source_files()
    manifest = build_manifest(files)
    manifest_path = SNAPSHOT_DIR / MANIFEST_NAME
    old_files: set[str] = set()
    if manifest_path.exists():
        try:
            old_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            old_manifest = {}
        if isinstance(old_manifest, dict) and isinstance(old_manifest.get("files"), dict):
            old_files = {str(name) for name in old_manifest["files"]}

    changed = 0
    for rel in files:
        src = BASE_DIR / rel
        dst = SNAPSHOT_DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists() or sha256_of(dst) != manifest["files"][rel.as_posix()]:
            shutil.copy2(src, dst)
            changed += 1

    for stale in sorted(old_files - set(manifest["files"])):
        stale_path = SNAPSHOT_DIR / stale
        if stale_path.is_file():
            stale_path.unlink()

    text = manifest_text(manifest)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    if not manifest_path.exists() or manifest_path.read_text(encoding="utf-8") != text:
        manifest_path.write_text(text, encoding="utf-8")
    print(f"快照已同步：{len(files)} 个文件，更新 {changed} 个")
    return 0


def build_zip() -> None:
    """把 SKILL.md 与 assets 目录打包成可安装的 zip。"""
    ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(SKILL_DIR / "SKILL.md", "follow-me-english/SKILL.md")
        for path in sorted((SKILL_DIR / "assets").rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                arcname = f"follow-me-english/{path.relative_to(SKILL_DIR).as_posix()}"
                zf.write(path, arcname)
    print(f"分发包已生成：{ZIP_PATH.relative_to(BASE_DIR)}")


def main() -> int:
    """解析参数并执行校验或同步。"""
    parser = argparse.ArgumentParser(description="同步 Skill 内置源码快照")
    parser.add_argument("--check", action="store_true", help="只校验快照是否与源码一致，不写文件")
    parser.add_argument("--no-zip", action="store_true", help="只同步快照，不重建 zip 分发包")
    args = parser.parse_args()
    if args.check:
        return check()
    code = sync()
    if code == 0 and not args.no_zip:
        build_zip()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
