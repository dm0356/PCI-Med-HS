# pci-med

PCI术后长期用药管理 AI RAG 系统

## 快速开始

- 本机开发：后端 `uvicorn api:app --reload`（8000），前端 `npm run dev`（5173），打开 http://127.0.0.1:5173
- 局域网/其他电脑访问：双击 `scripts\serve_lan.bat`，或看 [docs/局域网访问.md](docs/局域网访问.md)
- **不同 Wi-Fi / 异地电脑**：双击 `scripts\serve_tunnel_auth.bat`，会生成带用户名密码的公网 HTTPS 地址（Cloudflare/Pinggy 出站隧道，无需开端口）
- 防火墙改不了 / 没有管理员权限：双击 `scripts\serve_tunnel.bat`（Pinggy 出站隧道，公网地址，注意数据安全）
- 前端构建后，FastAPI 会直接托管 `frontend/dist`，只开 8000 一个端口

## 文档

- [页面改版说明（AppV2）](docs/页面改版.md)
- [局域网访问](docs/局域网访问.md)
- [危急值前端接入](docs/危急值前端接入.md)
- [OCR → 危急值映射](docs/OCR危急值映射.md)
- [多图识别](docs/多图识别接入.md)
- [心电图接入](docs/心电图接入.md)

> 当前 `frontend/src/main.ts` 挂载的是新版 `AppV2.vue`；旧 `App.vue` 保留，回退方法见《页面改版说明》第 1 节。
