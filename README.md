# 跟我读英语

[![GitHub stars](https://img.shields.io/github/stars/wumajiehechuan-lab/follow-me-english?style=flat-square)](https://github.com/wumajiehechuan-lab/follow-me-english/stargazers)
[![license](https://img.shields.io/badge/license-MIT%20%2B%20Noncommercial-orange?style=flat-square)](LICENSE)
![platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-blue?style=flat-square)

给孩子用的英语点读工具：把课本、讲义里的单词、短语和句子整理成可以点读的页面，点一下喇叭就用浏览器自带的语音朗读，不用再一个个查发音。

电脑上跑一个本地服务，平板连同一个 Wi-Fi 就能打开，页面数据全部存在本地，不联网、不上传。

![界面截图](docs/screenshot.png)

## 功能

- **点读**：单词、短语、句子各自独立朗读，点一次读一次；优先选择美式英语语音
- **音标与翻译**：单词带美式音标，句子带中文翻译，输入里原有的翻译原样保留
- **保留原结构**：按输入的章节、段落分组，不打乱顺序
- **导航管理**：搜索标题与内容、收藏筛选、两级文件夹、拖动排序、重命名、移动、删除
- **本地持久化**：朗读页、文件夹、排序、收藏都写在本机 JSON 文件里，关掉浏览器不丢
- **自动出现**：服务运行期间新生成的朗读页，刷新页面即可在导航栏看到
- **平板可用**：局域网地址访问，鼠标和触摸都能拖动排序

## 快速开始

需要 Python 3.10+ 和 [uv](https://docs.astral.sh/uv/)。

```powershell
# 1. 创建虚拟环境
uv venv .venv

# 2. 安装依赖
uv pip install --python .venv\Scripts\python.exe -r requirements.txt

# 3. 启动服务
.venv\Scripts\python.exe scripts\start_server.py
```

启动后终端会打印访问地址：

```text
启动成功
本机访问：http://127.0.0.1:8000
局域网访问：http://192.168.31.139:8000
按 Ctrl+C 停止服务。
```

- 电脑上打开「本机访问」地址即可使用
- 平板连同一 Wi-Fi，打开「局域网访问」地址
- 默认端口 `8000`，被占用时会自动顺延到下一个可用端口，以终端输出为准
- 平板打不开时，先确认 Windows 防火墙放行了该端口（首次运行时在弹出的提示里允许「专用网络」即可）

## 生成朗读页

朗读页由 Agent 投喂图片、PDF、Word 后自动生成，也可以手动写。

### 让 Agent 来做

项目内的 Skill 在 `skills/follow-me-english/SKILL.md`。应用源码已内置在 Skill 的 `assets/app/` 中，不需要从 GitHub 拉取；在支持 Skill 的 Agent 里说「启动跟我读英语」，或直接投喂图片/PDF/Word 并说明要生成朗读页，Agent 会按流程准备运行副本、检查服务、整理内容并写入数据目录。

运行副本、虚拟环境与朗读页数据放在外置 HOME 目录（结构为 `app/`、`.venv/`、`data/`），与 Skill 目录分离，升级或重装 Skill 不会丢数据。Agent 按「环境变量 `FOLLOW_ME_ENGLISH_HOME` → 当前工作区已有 `data/` → 询问用户」的顺序确定 HOME，不会自行在用户目录里新建副本。

### 用脚本写入

先把内容整理成 JSON：

```json
{
  "title": "Unit 2 重点词汇与短语",
  "source_files": ["1.png", "2.jpg"],
  "sections": [
    {
      "title": "Developing ideas · 重点词汇",
      "items": [
        { "type": "word", "text": "hold", "phonetic": "/hoʊld/", "translation": "握住，抓住；抱住" }
      ]
    },
    {
      "title": "Developing ideas · 重点短语",
      "items": [
        { "type": "phrase", "text": "hold up", "translation": "举起" }
      ]
    },
    {
      "title": "重点句型",
      "items": [
        { "type": "sentence", "text": "Emma shakes her head and stops writing.", "translation": "埃玛摇摇头，并停止写作。" }
      ]
    }
  ]
}
```

再写入数据目录：

```powershell
.venv\Scripts\python.exe scripts\add_page.py page.json
```

字段约定：

| 字段 | 说明 |
| --- | --- |
| `type` | 只能是 `word`、`phrase`、`sentence` |
| `text` | 英文原文，必填 |
| `phonetic` | 美式音标，单词必填，短语和句子可省略 |
| `translation` | 中文翻译，缺省时页面只显示英文 |
| `id` / `created_at` / `folder_id` / `favorite` | 由服务端生成，不需要写 |

每次写入都会新建一页，即使内容完全相同也不会覆盖历史页面。

### 走接口写入

服务运行时也可以直接调接口：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/pages -H "Content-Type: application/json" --data-binary "@page.json"
```

## 接口一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查，返回朗读页数量 |
| GET | `/api/state` | 导航栏数据：文件夹列表 + 朗读页元数据 |
| GET | `/api/search?q=` | 在标题、分组标题、原文、音标、翻译中搜索 |
| POST | `/api/pages` | 新建朗读页 |
| GET | `/api/pages/{id}` | 读取朗读页完整内容 |
| PATCH | `/api/pages/{id}` | 改名称、所属文件夹、收藏状态 |
| DELETE | `/api/pages/{id}` | 删除朗读页 |
| POST | `/api/pages/order` | 保存导航栏排序 |
| POST | `/api/folders` | 新建文件夹（最多两级） |
| PATCH | `/api/folders/{id}` | 重命名或调整层级 |
| DELETE | `/api/folders/{id}` | 删除文件夹，内容上移到上一层 |

接口文档：服务运行时访问 `http://127.0.0.1:8000/docs`。

## 目录结构

```text
跟我读英语/
├── app.py                       # FastAPI 应用与接口
├── requirements.txt
├── modules/
│   └── store.py                 # JSON 持久化层（原子写入）
├── utils/
│   └── network.py               # 局域网地址、端口可用性检查
├── scripts/
│   ├── start_server.py          # 启动服务并打印访问地址
│   ├── add_page.py              # 写入朗读页
│   └── build_skill.py           # 同步 Skill 内置源码快照与 manifest、打包 zip
├── static/
│   ├── index.html
│   ├── styles.css
│   └── app.js                   # 导航树、朗读、拖拽、对话框
├── skills/
│   └── follow-me-english/
│       ├── SKILL.md             # 给 Agent 的启动与生成流程说明
│       └── assets/
│           ├── icon.png
│           └── app/             # 应用源码快照（由 build_skill.py 生成）
├── data/
│   ├── folders.json             # 文件夹
│   ├── navigation.json          # 朗读页排序
│   └── reading_pages/           # 每个朗读页一个 JSON
└── docs/
    └── screenshot.png
```

修改根目录源码后，运行下面的命令把源码同步到 Skill 快照、更新 `app-manifest.json` 并重建 `skills/follow-me-english.zip`；加 `--check` 只校验快照是否与源码一致：

```powershell
.venv\Scripts\python.exe scripts\build_skill.py
.venv\Scripts\python.exe scripts\build_skill.py --check
```

## 常见问题

**点了喇叭没有声音？**
语音由浏览器和系统提供，不同设备音色不同。若设备上没有安装英语语音，页面会提示「这个设备上没有可用的英语语音」，此时换用 Chrome / Edge，或在系统里安装英语语音包。

**平板上打不开局域网地址？**
确认电脑和平板在同一 Wi-Fi、地址端口没写错、Windows 防火墙放行了 Python 的专用网络访问。

**改错了内容怎么办？**
朗读页内容直接存在 `data/reading_pages/*.json`，用编辑器改完刷新浏览器即可，不需要重启服务。名称、所属文件夹、收藏、排序可以在页面上直接改。

**数据会被上传吗？**
不会。服务只监听局域网，数据全部在 `data/` 目录里，可以拷到别的电脑继续用。

**Agent 每次都问「数据放在哪个目录」？**
设一次环境变量把外置 HOME 固定下来：

```powershell
[Environment]::SetEnvironmentVariable('FOLLOW_ME_ENGLISH_HOME', 'E:\00_work\01_Orca\projects\跟我读英语', 'User')
```

新开的终端和会话会生效，Skill 定位 HOME 时优先读它。HOME 下会包含 `app/`（运行副本）、`.venv/` 和 `data/`；路径换成你自己的目录即可，换机器或移动目录时记得同步修改。

## 未包含的能力

按 v1 范围，暂不做：账号与多用户、云同步、发音录音与评分、学习进度统计、循环或整段朗读、语速调节、内容导出、自动 OCR。

## 许可证

[MIT（附非商业限制）](LICENSE) © 2026 wumajiehechuan-lab

个人学习、家庭使用、教学与研究等非商业用途可以自由使用、修改和分享；商业使用需取得书面授权。

由于附加了禁止商业使用的条款，本项目不属于 OSI 认可的开源项目。

