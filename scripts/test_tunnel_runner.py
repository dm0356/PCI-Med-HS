import contextlib
import io
import sys
import unittest
from unittest.mock import patch
import tunnel_runner as runner


class LaunchTests(unittest.IsolatedAsyncioTestCase):
    async def simulate(self, lines, direct=False):
        commands = []
        spawn = runner.asyncio.create_subprocess_exec

        async def fake(*args, **kwargs):
            commands.append(args)
            text = lines[len(commands)-1]
            return await spawn(sys.executable, "-c", f"print({text!r}, flush=True)", **kwargs)

        out = io.StringIO()
        with patch.object(runner.shutil, "which", return_value="cloudflared"), patch.object(
            runner.asyncio, "create_subprocess_exec", fake
        ), contextlib.redirect_stdout(out):
            result = await runner.connect(53211, "test_user", "dummy-secret", direct)
        return commands, result, out.getvalue()

    async def test_rate_limit(self):
        commands, code, out = await self.simulate([
            "quick tunnel provisioning failed with status 429: [10000] Tunnelstore request failed",
            "https://abc-123.run.pinggy-free.link"])
        self.assertEqual(code, 0)
        self.assertEqual(len(commands), 2)
        self.assertIn("-R0:127.0.0.1:53211", commands[1])
        self.assertLess(out.index("429"), out.index("dummy-secret"))
        self.assertEqual(out.count("dummy-secret"), 1)

    async def test_no_connection(self):
        _, code, out = await self.simulate([
            "https://developers.cloudflare.com", "Connection refused", "Connection refused"])
        self.assertEqual(code, 1)
        self.assertNotIn("dummy-secret", out)

    async def test_cloud(self):
        commands, code, out = await self.simulate(["https://abc-def.trycloudflare.com |\nINF Registered tunnel connection"])
        self.assertEqual(len(commands), 1)
        self.assertEqual(code, 0)
        self.assertIn("dummy-secret", out)

    async def test_direct(self):
        commands, code, out = await self.simulate(["https://abc.a.pinggy.link"], True)
        self.assertEqual(commands[0][0], "ssh")
        self.assertEqual(code, 0)
        self.assertIn("dummy-secret", out)

    async def test_localhost_run_fallback(self):
        commands, code, out = await self.simulate([
            "quick tunnel provisioning failed with status 429: [10000] Tunnelstore request failed",
            "user@free.pinggy.io: Permission denied (publickey,password).",
            "570a2ff3c96fe7.app.lhr.life tunneled with tls termination, https://570a2ff3c96fe7.app.lhr.life"])
        self.assertEqual(code, 0)
        self.assertEqual(len(commands), 3)
        self.assertIn("80:127.0.0.1:53211", commands[2])
        self.assertIn("https://570a2ff3c96fe7.app.lhr.life", out)
        self.assertEqual(out.count("dummy-secret"), 1)
