---
name: follow-me-english
description: "启动与维护「跟我读英语」本地朗读工具。当用户说“启动跟我读英语”，或投喂图片、PDF、Word 后要求生成英语点读页、朗读页、单词音标与句子翻译时使用。负责启动本地 Web 服务、把阅读材料整理成朗读页 JSON 并写入 data/reading_pages/。"
---

# 跟我读英语

面向家庭局域网的英语点读工具：把图片/PDF/Word 中的英语内容整理成可点读的朗读页，孩子点击喇叭用浏览器 TTS 发音。

## 先定位项目目录

项目目录由用户决定，不写死在 Skill 里。按下面的优先级确定，**禁止在用户目录、C 盘或临时目录自行新建副本**：

1. 存在环境变量 `FOLLOW_ME_ENGLISH_HOME` 时用它，并校验该目录下有 `app.py`。
2. 当前工作区根目录下有 `app.py` 与 `modules/store.py` 时，直接用当前工作区。
3. 依次检查常见位置，命中即用（存在 `app.py` 才算命中）：
   - `E:\00_work\01_Orca\projects\跟我读英语`
   - `E:\Github\follow-me-english`
   - `%USERPROFILE%\follow-me-english`
4. 以上都没有时，停下来问用户「项目放在哪个目录？」，并给出两个选择：提供已有路径，或指定一个新路径后从远端克隆：

   ```powershell
   gh repo clone wumajiehechuan-lab/follow-me-english <用户指定的路径>
   ```

未经用户确认，不要克隆、复制或新建目录。确定目录后，后续命令都在该目录下执行。

## 环境

- 虚拟环境：`.venv`（`uv venv .venv` + `uv pip install -r requirements.txt`）
- 启动命令（PowerShell，在项目根目录执行）：
  ```powershell
  Start-Process -FilePath ".venv\Scripts\python.exe" -ArgumentList "scripts\start_server.py" -WindowStyle Hidden -RedirectStandardOutput "logs\server.log" -RedirectStandardError "logs\server.err.log"
  ```

## 启动服务

1. 请求 `http://127.0.0.1:8000/api/health`（本机配了代理时 curl 要加 `--noproxy '*'`）：返回 `{"status":"ok"}` 说明已在运行，跳到第 4 步。
2. 未运行则执行上面的启动命令（先确保 `logs/` 存在）。端口被占用时服务会自动顺延，以日志里打印的端口为准。
3. 等待 2 秒后再次查询 `/api/health` 确认启动成功。
4. 向用户返回：
   ```text
   启动成功
   本机访问：http://127.0.0.1:8000
   局域网访问：http://192.168.x.x:8000
   ```
   局域网地址取 `python -c "from utils.network import get_local_ips; print(' '.join(get_local_ips()))"` 的输出。

## 生成朗读页

一次投喂（可包含多张图片、多个 PDF/Word）只生成一个朗读页，不覆盖历史页面。

1. 阅读并理解输入内容，保留原始顺序、章节标题与段落分组；图片按视觉结构理解，无需用户手动 OCR。
2. 整理出单词、短语、句子三类条目：
   - 每个单词补美式音标（`phonetic`），格式如 `/ˈæpəl/`。
   - 短语、句子不补音标。
   - 输入中已有中文翻译时原样保留；句子缺少翻译时补上。
3. 写一个临时 JSON 文件（放 `%TEMP%`，不要放项目目录），结构：

   ```json
   {
     "title": "Unit 1 Words",
     "source_files": ["image_001.png", "unit_1.pdf"],
     "sections": [
       {
         "title": "Words",
         "items": [
           { "type": "word", "text": "apple", "phonetic": "/ˈæpəl/", "translation": "苹果" },
           { "type": "phrase", "text": "look after", "translation": "照顾" },
           { "type": "sentence", "text": "I go to school by bus.", "translation": "我坐公交车上学。" }
         ]
       }
     ]
   }
   ```

   - `type` 只能是 `word` / `phrase` / `sentence`。
   - `id`、`created_at`、`folder_id`、`favorite` 由服务端生成或默认，不需要写。
   - 页面名称用输入的章节名或主题，不要用时间戳。

4. 写入：
   ```powershell
   .venv\Scripts\python.exe scripts\add_page.py "$env:TEMP\page.json"
   ```

5. 返回页面名称、页面 ID，并提示刷新浏览器即可在导航栏看到新页面。

## 注意

- 服务未启动时也可以直接写入数据文件，页面会在服务启动后出现。
- 需要改前端或接口时读 `app.py`、`modules/store.py`、`static/app.js`。
- 不要删除 `data/` 下的历史朗读页与 `folders.json`。
