---
name: follow-me-english
version: 1.1.0
display_name: 跟我读英语
display_name_en: Follow Me English
description: "启动与维护「跟我读英语」本地朗读工具。当用户说“启动跟我读英语”，或投喂图片、PDF、Word 后要求生成英语点读页、朗读页、单词音标与句子翻译时使用。应用源码已内置在 skill 的 assets/app/，不访问 GitHub；负责准备外置 HOME 目录、启动本地 Web 服务，并把阅读材料整理成朗读页 JSON 写入数据目录。"
description_zh: 内置应用源码，把图片、PDF、Word 里的英语单词、短语和句子整理成可点读的朗读页，并在本机启动 Web 服务，供平板和电脑在同一局域网内浏览发音。
description_en: Bundle the app source inside the skill, turn English words, phrases and sentences from images, PDFs or Word files into clickable read-aloud pages, and serve them from a local web app for tablets and computers on the same network.
---

# 跟我读英语

面向家庭局域网的英语点读工具：把图片/PDF/Word 中的英语内容整理成可点读的朗读页，孩子点击喇叭用浏览器 TTS 发音。

应用源码已内置在本 skill 中，全程不访问 GitHub、不执行 `git clone`。运行环境与用户数据放在外置 HOME 目录，与 skill 目录分离。

## 1. 定位内置源码

以本 SKILL.md 所在目录为 skill 根目录，源码快照位于 `assets/app/`，必须存在：

- `assets/app/app.py`
- `assets/app/modules/store.py`
- `assets/app/app-manifest.json`

规则：

- `assets/app/` 是模板快照，**只复制和运行，不要把源码文件读进上下文**。
- 快照缺失或 manifest 损坏时，说明 skill 安装不完整，直接告诉用户重新安装 skill；不要尝试联网下载或克隆。
- 不修改 skill 目录内的文件；需要改代码时改仓库根目录的开发源码，再重新生成快照。

## 2. 确定外置 HOME（运行环境 + 数据）

HOME 是存放运行副本、虚拟环境和朗读页数据的目录，结构固定：

```text
<HOME>/
├── app/        # 从 assets/app 复制的运行副本（可随时刷新）
├── .venv/      # Python 虚拟环境
└── data/       # 朗读页数据：folders.json、navigation.json、reading_pages/
```

按优先级判断，命中即停：

1. 环境变量 `FOLLOW_ME_ENGLISH_HOME` 指向的目录（必须是绝对路径）。
2. 当前工作区本身已有运行痕迹：存在 `data/folders.json` 或 `data/reading_pages/`，或工作区就是本项目仓库（存在 `skills/follow-me-english/assets/app`）→ 用当前工作区作为 HOME。
3. 以上都不满足时，**停下来问用户**：「朗读页数据和运行环境放在哪个目录？」并说明数据独立于 skill，升级或重装 skill 不会丢。不要自行决定位置，不得在 C 盘、用户目录或临时目录新建副本。用户给相对路径时，先用当前目录拼成绝对路径，与用户确认无误再执行。

确定 HOME 后，先向用户回报两个完整的绝对路径：skill 内置源码目录 `<skill>/assets/app` 与外置 HOME `<HOME>`，再执行后续命令。

### 2.1 同步运行副本

对比 `<skill>/assets/app/app-manifest.json` 与 `<HOME>/app/app-manifest.json`：

- 两者都存在、内容完全一致且 `<HOME>/app/` 下文件齐全 → 跳过复制。
- 否则把 `<skill>/assets/app/` 下的全部文件复制到 `<HOME>/app/`（覆盖同名文件；旧 manifest 中有而新快照没有的文件逐个删除）。只操作 `<HOME>/app/`，**绝不触碰 `<HOME>/data/`**。

## 3. 准备运行环境（仅首次）

判断依据：`<HOME>/.venv` 不存在。需要 Python 3.10+，优先用 uv：

```powershell
uv venv <HOME>\.venv
uv pip install --python <HOME>\.venv\Scripts\python.exe -r <HOME>\app\requirements.txt --index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

macOS / Linux：

```bash
uv venv <HOME>/.venv
uv pip install --python <HOME>/.venv/bin/python -r <HOME>/app/requirements.txt --index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

没有 uv 时用标准库 venv，再装依赖（同样走清华镜像）：

```powershell
py -m venv <HOME>\.venv
<HOME>\.venv\Scripts\python.exe -m pip install -r <HOME>\app\requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

依赖装不上时，如实告诉用户需要先在有网络的机器上准备依赖，不要假装安装成功。依赖安装只访问清华 PyPI 镜像，不访问 GitHub。

## 4. 启动服务

在 `<HOME>/app` 目录下执行启动命令，并设置环境变量 `FOLLOW_ME_ENGLISH_HOME=<HOME>`：

- Windows：`<HOME>\.venv\Scripts\python.exe <HOME>\app\scripts\start_server.py`
- macOS / Linux：`<HOME>/.venv/bin/python <HOME>/app/scripts/start_server.py`

### 4.1 先探活，避免重复启动

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

macOS / Linux（本机有代理时需绕开）：`curl --noproxy '*' http://127.0.0.1:8000/api/health`。

返回含 `"status":"ok"` 且 `data_dir` 指向 `<HOME>/data` 才说明已有可用实例，直接跳到 4.4 回报地址。`data_dir` 与 `<HOME>/data` 不一致说明是另一份数据目录的实例，不能复用（比较时忽略大小写与末尾斜杠）。

8000 探不通或 `data_dir` 不一致时不能直接判定“没启动”：上一次实例可能顺延到了别的端口，或 8000 被其他数据目录的实例占用。先扫一遍 `8000–8019`（脚本从 8000 起最多试 20 个端口）：

```powershell
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -ge 8000 -and $_.LocalPort -le 8019 } | Select-Object LocalPort, OwningProcess
```

macOS / Linux：`lsof -nP -iTCP:8000-8019 -sTCP:LISTEN`。

对扫出的每个端口逐个探活 `/api/health`：命中 `"status":"ok"` 且 `data_dir` 与 `<HOME>/data` 一致就复用该实例，跳到 4.4 回报（地址用实际命中的端口）；一个都没有才进入 4.2 新启一个。这样不会因为端口顺延或数据目录不同而重复起进程。

### 4.2 后台启动并等就绪

把启动命令放到**后台任务**里跑（不要用 `Start-Process`，也不必先要求用户开终端），并带上环境变量：

```powershell
$env:FOLLOW_ME_ENGLISH_HOME = '<HOME>'
& '<HOME>\.venv\Scripts\python.exe' '<HOME>\app\scripts\start_server.py'
```

macOS / Linux：

```bash
FOLLOW_ME_ENGLISH_HOME='<HOME>' '<HOME>/.venv/bin/python' '<HOME>/app/scripts/start_server.py'
```

先从日志里取真实端口：

- 出现 `端口 8000 已被占用，改用 <port>。` 说明端口已顺延，实际端口是 `<port>`。
- 日志里的 `本机访问：http://127.0.0.1:<port>` 给出实际端口。
- 不要假设端口一定是 `8000`。

再对**实际端口**轮询探活，直到返回 `"status":"ok"` 且 `data_dir` 与 `<HOME>/data` 一致：

```powershell
Invoke-RestMethod http://127.0.0.1:<port>/api/health
```

唯一的就绪标准是 `/api/health` 返回 `ok` 且 `data_dir` 匹配。脚本打印的「启动成功」在 `uvicorn.run()` 之前就输出，此时端口还没监听，**不能当成就绪证据**。

### 4.3 真的起不来时才交给用户

只有在后台启动被安全策略拦截，或探活连续多次（不少于 3 次、间隔数秒）仍拿不到 `ok` 时，才停止尝试，把命令原样交给用户：「请在一个终端里执行，然后告诉我」，并在服务就绪后重新核对 `/api/health`。**不要谎称已完成启动**。同时提醒先确认依赖装全：`.venv` 存在不代表依赖完整，可重跑第 3 步的安装命令。

### 4.4 回报地址

就绪后向用户返回（端口与 IP 均以启动日志为准）：

```text
启动成功
本机访问：http://127.0.0.1:<port>
局域网访问：http://<ip>:<port>
```

局域网地址直接取日志里的 `局域网访问：http://<ip>:<port>`，脚本已按网卡逐条打印，多张网卡时取第一条即可；不要另跑 python 命令重复计算。

### 4.5 说明进程归属

后台任务启动的进程挂在本会话上，关掉客户端或任务被终止时可能随之中断。回报地址时要补一句：本次可直接在浏览器里用；若要长期常驻（关掉客户端后孩子仍能用），建议在自己的终端里执行同一行命令，进程生命周期归用户。用户主动要双击启动入口时再生成（`启动.bat` 放 `<HOME>/app`），不要主动创建文件。

## 5. 生成朗读页

一次投喂（可包含多张图片、多个 PDF/Word）只生成一个朗读页，不覆盖历史页面。

1. 阅读并理解输入内容，保留原始顺序、章节标题与段落分组；图片按视觉结构理解，无需用户手动 OCR。
2. 整理出单词、短语、句子三类条目：
   - 每个单词补美式音标（`phonetic`），格式如 `/ˈæpəl/`。
   - 短语、句子不补音标。
   - 输入中已有中文翻译时原样保留；句子缺少翻译时补上。
3. 在系统临时目录写一个 JSON 文件（不要写进 skill 目录），结构：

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

4. 写入（带上环境变量，数据会写到 `<HOME>/data/`）：

   ```powershell
   $env:FOLLOW_ME_ENGLISH_HOME = '<HOME>'
   & '<HOME>\.venv\Scripts\python.exe' '<HOME>\app\scripts\add_page.py' <json 文件路径>
   ```

   macOS / Linux：

   ```bash
   FOLLOW_ME_ENGLISH_HOME='<HOME>' '<HOME>/.venv/bin/python' '<HOME>/app/scripts/add_page.py' <json 文件路径>
   ```

5. 返回页面名称、页面 ID，并提示刷新浏览器即可在导航栏看到新页面。

## 注意事项

- 服务没启动也可以写入数据文件，页面会在服务启动后出现。
- 不要删除 `<HOME>/data/` 下的历史朗读页与 `folders.json`；刷新运行副本时也不动 `data/`。
- 不访问 GitHub，源码来自 skill 内置的 `assets/app/`。更新代码需重新安装新版 skill，或在仓库根目录运行 `scripts/build_skill.py` 重新生成快照与 `app-manifest.json`。
- 需要改前端或接口时看仓库根目录的 `app.py`、`modules/store.py`、`static/app.js`，改完运行 `scripts/build_skill.py` 同步 `assets/app/`；不要直接改 `assets/app/`。
- 服务只监听局域网，数据全部保存在 `<HOME>/data/`，不联网、不上传。
