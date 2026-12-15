"""Run both loopback listeners in this process so they stop with the launcher."""
import argparse
import asyncio
import base64
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import sys
import threading
import time
from http.client import HTTPConnection
import json

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"


def check(port, path, headers=None):
    client = HTTPConnection(HOST, port, timeout=4)
    try:
        client.request("GET", path, headers=headers or {})
        response = client.getresponse()
        return response.status, response.read()
    finally:
        client.close()


URLS = {
    "Cloudflare": re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com\b", re.I),
    "Pinggy": re.compile(r"https://(?:[a-z0-9-]+\.)+pinggy(?:-free)?\.(?:link|io|online|website|site|live|pro|xyz)\b", re.I),
    # 只匹配分配给我的隧道域名；欢迎信息里还有 https://admin.localhost.run、文档链接等
    "localhost.run": re.compile(
        r"https://(?:[a-z0-9-]+\.)+app\.lhr\.life\b"
        r"|https://(?!admin\.|www\.|docs\.)[a-z0-9-]+\.localhost\.run\b",
        re.I,
    ),
}


async def run_provider(name, command, user, password, timeout=45):
    print(f"正在申请 {name} 地址…")
    try:
        process = await asyncio.create_subprocess_exec(
            *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            stdin=asyncio.subprocess.DEVNULL)
    except OSError as exc:
        print(f"{name} 无法启动：{exc}")
        return None
    deadline = time.monotonic() + timeout
    address = None
    connected = name in ("Pinggy", "localhost.run")
    announced = False
    try:
        while True:
            if announced:
                line = await process.stdout.readline()
            else:
                line = await asyncio.wait_for(process.stdout.readline(), max(0, deadline-time.monotonic()))
            if not line:
                break
            text = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", line.decode("utf8", "replace")).strip()
            if not announced and name == "Cloudflare" and re.search(r"status\s*[:=]?\s*429\b", text, re.I):
                print("Cloudflare 暂时限制了地址申请（429）。")
                return None
            match = URLS[name].search(text)
            if match:
                address = match.group()
            if "registered tunnel connection" in text.lower():
                connected = True
            if not announced and address and connected:
                announced = True
                print(f"\n{name} 已分配公网地址：{address}")
                print(f"隧道用户名：{user}\n隧道密码：{password}")
                print("进入网页后还需登录医生账号。请勿分享截图，按 Ctrl+C 停止。", flush=True)
            elif not match and re.search(r"\b(ERR|error|failed|denied|refused|timed out|unreachable)\b", text, re.I):
                print(text[:350])
        code = await asyncio.wait_for(process.wait(), 3)
        if announced:
            print(f"{name} 隧道已关闭，旧地址不再使用。")
            return code
        print(f"{name} 未成功分配地址（退出码 {code}）。")
    except asyncio.TimeoutError:
        print(f"{name} 等待连接超时。")
        if announced:
            return 1
    finally:
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            await process.communicate()
    return None


async def connect(port, user, password, pinggy_only=False):
    cloud = shutil.which("cloudflared") or next((str(path) for var in ("ProgramFiles(x86)", "ProgramFiles")
        if (path := Path(os.getenv(var, "C:/Program Files")) / "cloudflared/cloudflared.exe").is_file()), None)
    if cloud and not pinggy_only:
        command = [cloud, "tunnel", "--no-autoupdate", "--url", f"http://{HOST}:{port}"]
        result = await run_provider("Cloudflare", command, user, password)
        if result is not None:
            return result
        print("自动切换到 Pinggy，仍通过本机密码认证代理。")
    command = ["ssh", "-T", "-p", "443", "-o", "StrictHostKeyChecking=accept-new",
               "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "PubkeyAuthentication=no",
               "-o", "ServerAliveInterval=20", "-o", "ServerAliveCountMax=3",
               "-o", "ExitOnForwardFailure=yes", f"-R0:{HOST}:{port}", "free.pinggy.io"]
    result = await run_provider("Pinggy", command, user, password)
    if result is not None:
        return result
    print("自动切换到 localhost.run，仍通过本机密码认证代理。")
    command = ["ssh", "-T", "-o", "StrictHostKeyChecking=accept-new",
               "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "PubkeyAuthentication=no",
               "-o", "ServerAliveInterval=20", "-o", "ServerAliveCountMax=3",
               "-o", "ExitOnForwardFailure=yes", "-R", f"80:{HOST}:{port}", "nokey@localhost.run"]
    result = await run_provider("localhost.run", command, user, password)
    if result is None:
        print("未获得公网地址。请检查网络是否允许 SSH 443，或稍后重新启动。")
        return 1
    return result


async def main(check_only, pinggy_only=False):
    print("[1/4] 启动本机后端，自动分配空闲端口…")
    import uvicorn
    from aiohttp import web
    os.chdir(ROOT / "backend")
    sys.path.insert(0, os.getcwd())
    from api import app
    user = os.getenv("TUNNEL_USER") or "doctor"
    password = os.getenv("TUNNEL_PASSWORD") or secrets.token_urlsafe(16)
    if ":" in user:
        raise ValueError("隧道用户名不能包含冒号")
    with socket.socket() as backend, socket.socket() as proxy:
        backend.bind((HOST, 0))
        proxy.bind((HOST, 0))
        port = backend.getsockname()[1]
        gate = proxy.getsockname()[1]
        os.environ.update(TUNNEL_USER=user,TUNNEL_PASSWORD=password,TUNNEL_PORT=str(gate),
                          TUNNEL_HOST=HOST,TUNNEL_TARGET=f"http://{HOST}:{port}")
        import auth_proxy
        os.environ.pop("TUNNEL_PASSWORD", None)
        os.environ.pop("TUNNEL_USER", None)
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs=dict(sockets=[backend]), daemon=True)
        thread.start()
        runner = web.AppRunner(auth_proxy.create_app(), access_log=None, shutdown_timeout=2)
        try:
            deadline = time.monotonic()+60
            while not server.started:
                if not thread.is_alive() or time.monotonic()>deadline:
                    raise RuntimeError("后端未就绪，请查看上方错误")
                await asyncio.sleep(.1)
            print(f"[2/4] 后端已启动，端口 {port}。启动认证代理…")
            await runner.setup()
            await web.SockSite(runner, proxy).start()
            credentials = base64.b64encode(f"{user}:{password}".encode()).decode()
            headers = {"Authorization": "Basic "+credentials}
            if (await asyncio.to_thread(check,gate,"/"))[0]!=401:
                raise RuntimeError("未授权请求没有被拦截，已取消公网连接")
            status, body = await asyncio.to_thread(check,gate,"/api/health",headers)
            if status!=200 or not json.loads(body).get("ok"):
                raise RuntimeError(f"后端健康检查失败，HTTP {status}")
            status, body = await asyncio.to_thread(check,gate,"/",headers)
            if status!=200 or b'id="app"' not in body:
                raise RuntimeError("网页未就绪，请在 frontend 运行 npm run build")
            print(f"[3/4] 认证代理 {gate} 验证通过。未授权 401，健康检查和首页均为 200。")
            if check_only:
                print("本机自检通过，未连接公网。")
                return 0
            print("[4/4] 正在建立公网隧道。请仅使用模拟病例，勿分享窗口截图。")
            return await connect(gate, user, password, pinggy_only)
        finally:
            await runner.cleanup()
            server.should_exit = True
            thread.join(timeout=4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--pinggy", action="store_true")
    args = parser.parse_args()
    try:
        sys.exit(asyncio.run(main(args.check, args.pinggy)))
    except KeyboardInterrupt:
        print("已停止。")
