# pci-med

PCI术后长期用药管理 AI RAG 系统

## 快速开始

- 首次运行：把 `backend\.env.example` 复制为 `backend\.env`，填入 DeepSeek / DashScope 密钥；不填也能启动和做规则分析，但 AI 问答、OCR 不可用
- 本机开发：后端 `uvicorn api:app --reload`（8000），前端 `npm run dev`（5173），打开 http://127.0.0.1:5173
- 局域网/其他电脑访问：双击 `scripts\serve_lan.bat`，或看 [docs/局域网访问.md](docs/局域网访问.md)
- **不同 Wi-Fi / 异地电脑**：双击 `scripts\serve_tunnel_auth.bat`，会生成带用户名密码的公网 HTTPS 地址（Cloudflare/Pinggy/localhost.run 出站隧道，无需开端口）
- 防火墙改不了 / 没有管理员权限：双击 `scripts\serve_tunnel.bat`（Pinggy 出站隧道，公网地址，注意数据安全）
- 前端构建后，FastAPI 会直接托管 `frontend/dist`，只开 8000 一个端口

## 文档

- [本轮修改说明（精简报告 / 登录 / 字段修正）](docs/本轮修改说明.md)
- [页面改版说明（AppV2）](docs/页面改版.md)
- [局域网访问](docs/局域网访问.md)
- [危急值前端接入](docs/危急值前端接入.md)
- [OCR → 危急值映射](docs/OCR危急值映射.md)
- [多图识别](docs/多图识别接入.md)
- [心电图接入](docs/心电图接入.md)

> 当前 `frontend/src/main.ts` 挂载的是新版 `AppV2.vue`；旧 `App.vue` 保留，回退方法见《页面改版说明》第 1 节。

## 患者中心与随访

双击 `scripts\serve_local.bat`，访问 http://127.0.0.1:8000 。此脚本仅监听本机。前端改动后需要在 frontend 中执行 npm run build 并重启后端。

1. 从用药评估进入核对页，确认身份后勾选建立档案。未勾选时仅分析。患者中心的“新建评估”预选归档，可在核对页取消。
2. 已建档者按姓名或编号在患者中心检索，核对身份后点“基于最近记录随访”。该操作将替换当前表单草稿，只带入身份与 PCI 资料。请重新核对手术信息并录入当前年龄、合并症、检查、用药及症状。匿名患者请特别核对编号。
3. 时间轴按服务端归档顺序排列，同日多次评估分别保存。趋势图最多展示截至所选记录的 8 次数据，等距表示访问顺序。药物按名称比对现在剂量与频次，未记录不等于已停用。日期为归档时间，不代表标本采集时间。
4. 归档后自动清除当前浏览器草稿。清空表单或退出不删除已归档记录。服务端数据保存在 PCI_USERS_DB 指定的 SQLite 库（默认 backend/users.db）内的 pci_visits 表，以医生账号隔离。没有自动合并、删除、过期或静态加密。浏览器草稿使用 localStorage。正式接入真实资料前需落实授权、存储保护及数据保留流程。

回归测试应在 backend 目录将 PCI_USERS_DB 指向独立临时库后运行 `venv\Scripts\python.exe -m unittest test_records test_api test_normalize test_report test_ocr_critical`。
