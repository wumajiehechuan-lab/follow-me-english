---
name: follow-me-english
description: "启动与维护「跟我读英语」本地朗读工具。当用户说“启动跟我读英语”，或投喂图片、PDF、Word 后要求生成英语点读页、朗读页、单词音标与句子翻译时使用。负责定位项目、准备运行环境、启动本地 Web 服务，并把阅读材料整理成朗读页 JSON 写入 data/reading_pages/。"
---

# 跟我读英语

面向家庭局域网的英语点读工具：把图片/PDF/Word 中的英语内容整理成可点读的朗读页，孩子点击喇叭用浏览器 TTS 发音。

代码仓库：`https://github.com/wumajiehechuan-lab/follow-me-english`。本 Skill 只负责调度，项目目录里必须有仓库本体，缺少时先按下面第 1 步处理。

## 1. 定位项目目录

按优先级判断，命中即停：

1. 环境变量 `FOLLOW_ME_ENGLISH_HOME` 指向的目录（需存在 `app.py`）。
2. 当前工作区根目录（需存在 `app.py` 与 `modules/store.py`）。
3. 以上都不满足时，**停下来问用户**：「项目要放在哪个目录？」提供两个选择：
   - 用户给出已有路径 → 校验存在 `app.py` 后使用。
   - 用户指定新路径 → 得到确认后再克隆。路径必须是绝对路径；用户给的是相对路径时，先用当前目录拼成绝对路径，与用户确认无误再执行：

     ```bash
     git clone https://github.com/wumajiehechuan-lab/follow-me-english.git "<绝对路径>"
     ```

禁止由 agent 自己决定安装位置：不得自行克隆、复制，或在用户目录、C 盘、临时目录新建副本。用户明确指定位置时按其指定执行，同时提示 C 盘与用户目录可能受系统同步、清理或权限限制影响。

确定目录后，先向用户回报完整的绝对路径，再在该目录下执行后续命令。

## 2. 准备运行环境（仅首次）

判断依据：项目目录下不存在 `.venv`。需要 Python 3.10+，优先用 uv：

```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt --index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

macOS / Linux：

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt --index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

没有 uv 时用标准库 venv，再装依赖（同样走清华镜像）：

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

依赖装不上时，如实告诉用户需要先在有网络的机器上准备依赖，不要假装安装成功。

## 3. 启动服务

在项目根目录执行：

- Windows：`.venv\Scripts\python.exe scripts\start_server.py`
- macOS / Linux：`.venv/bin/python scripts/start_server.py`

启动前先探活，避免重复启动：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

macOS / Linux（本机有代理时需绕开）：`curl --noproxy '*' http://127.0.0.1:8000/api/health`。返回 `{"status":"ok"}` 说明已在运行。

如果当前环境不允许常驻后台进程（子进程会被回收，或被安全策略拦截），**不要谎称已完成启动**：把命令原样交给用户，说明「请在一个终端里执行，然后告诉我」。服务就绪后再核对 `/api/health`。

默认端口 `8000`，被占用会自动顺延，以启动输出里打印的端口为准。

启动成功后向用户返回：

```text
启动成功
本机访问：http://127.0.0.1:8000
局域网访问：http://192.168.x.x:8000
```

局域网地址取项目目录下 `.venv/bin/python -c "from utils.network import get_local_ips; print(' '.join(get_local_ips()))"`（Windows 换成 `.venv\Scripts\python.exe`）的输出。

## 4. 生成朗读页

一次投喂（可包含多张图片、多个 PDF/Word）只生成一个朗读页，不覆盖历史页面。

1. 阅读并理解输入内容，保留原始顺序、章节标题与段落分组；图片按视觉结构理解，无需用户手动 OCR。
2. 整理出单词、短语、句子三类条目：
   - 每个单词补美式音标（`phonetic`），格式如 `/ˈæpəl/`。
   - 短语、句子不补音标。
   - 输入中已有中文翻译时原样保留；句子缺少翻译时补上。
3. 在系统临时目录写一个 JSON 文件（不要写进项目目录），结构：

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
   - `id`、`created_at`、`folder_id`、`favorite` 由服务端生成或取默认值，不需要写。
   - 页面名称用输入的章节名或主题，不要用时间戳。

4. 写入（在项目根目录执行）：

   ```powershell
   .venv\Scripts\python.exe scripts\add_page.py <json 文件路径>
   ```

5. 返回页面名称、页面 ID，并提示刷新浏览器即可在导航栏看到新页面。

## 注意事项

- 服务没启动也可以写入数据文件，页面会在服务启动后出现。
- 不要删除 `data/` 下的历史朗读页与 `folders.json`。
- 需要改前端或接口时看 `app.py`、`modules/store.py`、`static/app.js`。
- 服务只监听局域网，数据全部保存在 `data/`，不联网、不上传。
