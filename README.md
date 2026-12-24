# PCI Med · PCI 术后用药管理助手

面向基层医生与 PCI 术后患者的双端 Web 应用：医生端把检查报告识别、结构化录入、确定性用药规则、指南检索增强问答、患者档案与随访连成闭环；患者端只查看医生确认并发布的复诊计划。

> 本项目用于科研与竞赛演示，不替代医生诊疗判断；公开演示与测试仅使用模拟病例，不接入真实患者数据。

## 项目亮点

- **多模态识别 + 确定性映射**：使用通义千问 `qwen3-vl-plus` 读取化验单/心电图报告，再由 `backend/ocr_map.py` 的确定性字段字典映射与单位校验，模型不直接写表单、不做医学判断。
- **规则引擎与报告生成**：`backend/rule_engine.py` 内置 68 条确定性规则（13 条红线 + 55 条常规，覆盖 14 个领域）；`rule_engine`、`patient_normalize`、`report_builder` 共同输出分级、结构化的精简/详细报告，全过程不调用生成式模型。
- **可溯源 RAG 指南问答**：本地 `BGE-M3` 向量化 + ChromaDB 持久化检索（26 份指南/共识，16,283 个片段，Top-4），DeepSeek 通过 SSE 流式组织回答；提示词要求先给结论、逐句标注来源编号、关键数值逐字照引，证据不足时拒答并提示咨询上级医师。
- **医生-患者随访闭环**：医生归档评估快照，按时间轴查看指标趋势与用药变化；发布复诊计划后，患者使用独立的账号和一次性显示的登录码在手机端查看用药、注意事项和复诊时间，可导出日历、开启网页推送。
- **本地优先与安全边界**：医生密码 PBKDF2-HMAC-SHA256 加盐存储、会话令牌摘要存储；患者账号、会话、复诊计划和设备订阅按账号隔离；指南向量库和检索均在本地，生成模型仅接收问题与召回片段，图像模型仅接收用户主动上传的报告图片。
- **现代前端工程**：Vue 3 + TypeScript + Vite + Element Plus；分步表单、浏览器草稿恢复、多图 OCR 状态管理、响应式患者端、打印样式、玻璃拟态视觉与降级动效。

## 技术架构

```
┌──────────────────────────── 浏览器 ─────────────────────────────┐
│ 医生工作台（Vue 3 + TypeScript + Element Plus）                │
│   用药评估 · 患者中心 · AI 用药问答 · OCR 多图核对             │
│ 患者端（轻量页面 + Service Worker）                            │
│   /portal/ · 复诊计划 · .ics 日历 · Web Push                   │
└──────────────────────────────┬─────────────────────────────────┘
                               │ 同源 HTTP / SSE
┌──────────────────────────────▼─────────────────────────────────┐
│ FastAPI（backend/api.py）+ 患者门户路由（backend/portal）       │
│  /api/auth/*   医生注册/登录/会话                              │
│  /api/analyze  规范化 → 规则引擎 → 报告组装 → 可选归档         │
│  /api/ocr      qwen3-vl-plus 读单 → 确定性字段映射             │
│  /api/chat     本地检索 → DeepSeek SSE 流式回答                │
│  /api/patients 档案列表/随访时间轴（按医生账号隔离）            │
│  /portal/*     患者登录、复诊计划、复诊确认、网页推送订阅       │
└───────┬──────────────────────┬───────────────────┬─────────────┘
        │                      │                   │
┌───────▼────────┐   ┌─────────▼──────────┐  ┌────▼──────────────┐
│ SQLite         │   │ ChromaDB（本地）   │  │ 外部模型 API       │
│ 账号/会话      │   │ BGE-M3 向量索引    │  │ DeepSeek 对话      │
│ 就诊快照       │   │ 16,283 片段        │  │ qwen3-vl-plus OCR  │
│ 门户计划/设备  │   │ models/bge-m3      │  └───────────────────┘
└────────────────┘   └────────────────────┘
```

### 目录结构

```
backend/                 FastAPI 后端、规则引擎、RAG、OCR、门户
  api.py                 接口入口、静态资源托管
  auth.py / records.py   医生账号会话、患者档案快照
  patient_normalize.py   确定性字段规范化
  rule_engine.py         68 条用药/风险规则
  report_builder.py      结构化报告
  rag.py / ask.py        BGE-M3 检索 + DeepSeek 生成
  ocr.py / ocr_map.py    多模态识别与确定性映射
  portal/                患者门户与随访/网页推送
  requirements.txt       后端依赖清单
  .env.example           环境变量模板
frontend/                Vue 3 医生工作台与构建配置
  src/AppV2.vue          主工作台（五步录入、报告、患者中心）
  src/components/        登录、OCR、患者中心、报告组件
  package.json           前端依赖清单与脚本
scripts/                 本机/局域网启动、可选公网隧道脚本
docs/                    开发与部署说明
```

### 数据与模型（不随仓库分发）

`backend/models/`（BGE-M3 模型，约 4.6 GB）、`backend/vector_db/`（Chroma 索引）、`backend/chunks/`、`backend/text/`、指南 PDF 等体积较大或涉及资料授权，**不提交到 Git**，需要在本机准备。无需模型/向量库也可启动并完成表单录入、规则评估和患者端；只有指南问答需要它们。

## 环境要求

- Python 3.10+（推荐 3.12）
- Node.js 20.19+ / 22.12+（Vite 8 要求）
- Windows 10/11 或 Linux/macOS（启动脚本主要面向 Windows 演示环境）
- 可选：可访问的公网 HTTPS 地址用于患者端网页推送

## 快速开始

```powershell
# 1. 获取代码
git clone https://github.com/dm0356/PCI-Med-HS.git
cd PCI-Med-HS

# 2. 后端环境
cd backend
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY 与 DASHSCOPE_API_KEY（不填仍可做规则评估）
cd ..

# 3. 构建前端
cd frontend
npm ci
npm run build
cd ..

# 4. 启动（任选其一）
#    a) 本机单端口：scripts\serve_local.bat，然后打开 http://127.0.0.1:8000/
#    b) 局域网：scripts\serve_lan.bat（会先构建前端，并监听 0.0.0.0:8000）
#    c) 手动：
cd backend
.\venv\Scripts\python.exe -m uvicorn api:app --host 0.0.0.0 --port 8000
```

- 医生工作台：<http://127.0.0.1:8000/>
- 患者端：<http://127.0.0.1:8000/portal/>
- 健康检查：<http://127.0.0.1:8000/api/health>，正常返回 `{"ok":true,"web":true}`。

> 首次启动前若 `frontend/dist` 不存在，请先在 `frontend` 执行 `npm ci && npm run build`；FastAPI 会把构建后的静态资源与 API 放在同一个 8000 端口。

### 环境变量

`backend/.env`（从 `backend/.env.example` 复制，已被 `.gitignore` 忽略）：

| 变量 | 是否必需 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 指南问答需要 | DeepSeek API 密钥，用于 `/api/chat`；缺省时其他功能仍可用 |
| `DASHSCOPE_API_KEY` | OCR 需要 | 阿里云百炼密钥，用于 `/api/ocr` 的 `qwen3-vl-plus` |
| `PCI_USERS_DB` | 可选 | SQLite 路径，默认 `backend/users.db`；测试时指向独立临时库 |
| `PCI_PUSH_EMAIL` | 可选 | 网页推送 VAPID 联系邮箱；不配置时患者端仅显示日历提醒 |
| `TUNNEL_USER` / `TUNNEL_PASSWORD` | 可选 | `scripts/auth_proxy.py` 公网隧道 Basic Auth 凭据 |

前后端依赖清单分别为 [backend/requirements.txt](backend/requirements.txt) 与 [frontend/package.json](frontend/package.json)。API 密钥只能通过环境变量配置，不得写入代码或提交到仓库。

### 重建本地指南知识与向量库（可选）

仓库不包含指南原文、模型权重与向量索引。需要从零构建时，在 `backend` 目录：

```powershell
.\venv\Scripts\python.exe -m pip install pymupdf modelscope
# 将已获授权的指南 PDF 放到 一级指南/ 与 二级指南/ 目录
.\venv\Scripts\python.exe pdf_to_chunks.py      # 提取文本、500 字符切块、100 字符重叠
.\venv\Scripts\python.exe vectorize_chunks.py   # 首次会自动从 ModelScope 下载 BAAI/bge-m3 并写入 Chroma
.\venv\Scripts\python.exe add_tier.py           # 写入来源分层元数据
```

问答检索取最相近 4 个片段（`rag.py` 的 `K=4`）；首次提问需要加载约 2 GB 的本地模型，耗时较长，之后单次检索通常在 0.1–1 秒量级（视机器而定）。

## 使用说明

### 医生端

1. 打开医生工作台，注册/登录医生账号。
2. 录入患者基本信息、合并症与既往史、辅助检查、用药、症状与用药行为（五步）。可选：上传最多 5 张化验单/心电图报告，系统逐张识别后在弹窗中核对字段、处理多图冲突，再确认回填。
3. 在提交核对页选择「输出精简版报告」或「输出详细版报告」。系统按规则生成分级报告；页面同时提供风险概览、异常指标、用药调整、随访安排等。
4. 勾选归档后，患者中心按医生账号保存每次评估快照；时间轴可查看指标趋势与用药变化（最多展示最近 8 次）。
5. 在患者中心选择患者 →「患者用药与复诊」→ 填写复诊时间、当前用药和注意事项 → 确认并发布。页面会显示**患者账号和登录码（仅本次显示）**，请单独交给患者；登录码遗失时可重置（旧登录码与旧会话失效）。

### 患者端

1. 打开 `/portal/`，输入医生提供的患者账号和登录码。
2. 查看管理医生、下次复诊时间（北京时间）、当前用药和注意事项；可下载 `.ics` 添加到系统日历（提前 1 天和 1 小时提醒）。
3. 如服务端配置了推送联系邮箱且使用稳定 HTTPS 地址，可开启网页提醒；复诊确认后可停止本轮提醒。
4. 患者登录会话有效期 24 小时；同一账号新登录会替换旧会话。患者只能看到医生已发布的最新计划。

### 指南问答

在「AI 用药问答」页面向系统提问（例如「PCI 术后双联抗血小板治疗的疗程如何确定？」）。系统先在本地检索 Top-4 指南片段，再流式返回带 `[n]` 引用编号与来源分层的回答；不同来源存在分歧时会并列展示，证据不足时提示咨询上级医师。问答结果需医生自行核对指南原文与患者情况后使用。

## 测试

在 `backend` 目录使用独立临时数据库运行（避免写入本机 `users.db`）：

```powershell
$env:PCI_USERS_DB = "C:\Temp\pci_test.db"
.\venv\Scripts\python.exe -m unittest test_api test_normalize test_report test_records test_ocr_critical test_followup
```

当前包含 51 个后端测试（OCR 字段映射、危急值、规则边界、医生隔离、归档、患者门户与推送等）。前端合并测试：

```powershell
cd frontend
npm run test:merge
```

测试不调用真实患者数据，也不验证真实手机推送送达或模型在真实图片上的准确率；模型/检索相关测试使用模拟条目或本地知识库样例。

## 安全、隐私与限制

- 公开仓库不包含 `.env`、API 密钥、真实病历、患者截图、浏览器缓存或本地数据库；请始终只提交代码与合成演示数据。
- 医生密码采用 PBKDF2-HMAC-SHA256 + 随机盐，会话令牌仅以 SHA-256 摘要存库；医生之间、患者之间的数据按账号/计划隔离。
- 指南检索与向量化在本地完成；`/api/ocr` 会把用户上传的图片发送至配置的阿里云百炼接口，`/api/chat` 会把提问与召回片段发送至 DeepSeek 接口，使用前应去除身份信息并获得授权。
- 本系统不是医疗器械或临床诊断系统；规则与模型输出仅供有执业资质的医生参考，最终诊疗决策由医生作出。用于真实患者前需完成伦理/隐私审查、机构部署和临床验证。
- 当前 AI 能力是受控的工作流编排（OCR → 确定性映射、检索 → 受约束生成），模型没有自主处方、规划或工具执行权限；尚未接入 MCP/Function Calling，后续可在保证可审计和人工复核的前提下扩展只读工具调用。
- 未验证长期公网可用性；临时公网隧道仅用于受控演示，应使用带认证的隧道或正式反向代理，并遵守数据安全要求。

## 团队信息

- 参赛队：呜呼呼
- 所属院校：西安交通大学
- 团队成员：王丝雨、高琳芳、郭浩阳
- 指导教师：范力宏、何颖

## 文档

> **前期阶段存档**：根目录下 `前期-*` 文件为 2026 年 10–12 月方案、界面与演示材料的存档，仅用于记录迭代过程；最终方案与介绍以本 README 和国赛提交的《作品介绍文档》《技术文档》为准。

- [本轮修改说明（精简报告 / 登录 / 字段修正）](docs/本轮修改说明.md)
- [页面改版说明（AppV2）](docs/页面改版.md)
- [局域网访问](docs/局域网访问.md)
- [危急值前端接入](docs/危急值前端接入.md)
- [OCR → 危急值映射](docs/OCR危急值映射.md)
- [多图识别](docs/多图识别接入.md)
- [心电图接入](docs/心电图接入.md)
- [演示病例-张建国（虚拟）](docs/演示病例-张建国.md)

> 当前 `frontend/src/main.ts` 挂载的是新版 `AppV2.vue`；旧 `App.vue` 保留供参考。
