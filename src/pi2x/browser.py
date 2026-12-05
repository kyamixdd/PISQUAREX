"""Optional headless Playwright browser session for local application testing."""
from __future__ import annotations

import base64
import ipaddress
import re
from urllib.parse import urlsplit


class BrowserError(RuntimeError):
    pass


class BrowserAutomation:
    def __init__(self, workspace):
        self.workspace = workspace
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._diagnostics = {"console_errors": [], "page_errors": [], "network_failures": []}

    def _origin(self, url: str) -> str:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise BrowserError("Browser URLs must use HTTP or HTTPS.")
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"

    def _check_url(self, url: str) -> str:
        origin = self._origin(url)
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        local = hostname == "localhost"
        try:
            local = local or ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            pass
        if not local and (not self.workspace.network_enabled or origin not in self.workspace.allowed_browser_origins):
            self.workspace.permissions.record("browser_origin", origin, "deny", "origin not allowed")
            raise BrowserError("Browser navigation is limited to loopback or explicitly allowed origins.")
        return origin

    def _require_page(self):
        if self._page is None:
            raise BrowserError("Start a browser session before using browser tools.")
        return self._page

    @staticmethod
    def _safe_url(url: str) -> str:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if ":" in host:
            host = f"[{host}]"
        port = f":{parsed.port}" if parsed.port else ""
        return f"{parsed.scheme}://{host}{port}{parsed.path}"[:500]

    @staticmethod
    def _redact(text: str) -> str:
        text = re.sub(r"(?i)(api[_-]?key|token|secret|password)(\s*[:=]\s*)[^\s,;]+", r"\1\2[REDACTED]", text)
        return re.sub(r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|github_pat_[A-Za-z0-9_]{12,})", "[REDACTED_TOKEN]", text)[:2000]

    async def _route(self, route):
        try:
            self._check_url(route.request.url)
        except BrowserError:
            await route.abort()
            return
        await route.continue_()

    def _attach_diagnostics(self, page):
        page.on("console", lambda message: self._diagnostics["console_errors"].append({
            "type": message.type, "text": self._redact(message.text),
        }) if message.type == "error" else None)
        page.on("pageerror", lambda error: self._diagnostics["page_errors"].append(
            self._redact(str(error))
        ))
        page.on("requestfailed", lambda request: self._diagnostics["network_failures"].append({
            "url": self._safe_url(request.url), "error": self._redact(request.failure or "request failed"),
        }))
        page.on("response", lambda response: self._diagnostics["network_failures"].append({
            "url": self._safe_url(response.url), "status": response.status,
        }) if response.status >= 400 else None)

    async def dispatch(self, name: str, args: dict):
        if name == "browser_close":
            await self.close()
            return {"closed": True}
        target = self._safe_url(args.get("url", "")) if args.get("url") else name
        if not self.workspace.permissions.authorize(
            "browser_automation", enabled=self.workspace.browser_enabled,
            consented=self.workspace.browser_consent, target=target,
        ):
            raise BrowserError("Browser automation requires enablement, extended-execution permission, and explicit consent.")
        if name == "browser_start":
            url = args["url"]
            self._check_url(url)
            try:
                from playwright.async_api import async_playwright
            except ImportError as exc:
                raise BrowserError("Playwright is optional; install with `pip install -e '.[browser]'` and install a browser runtime.") from exc
            await self.close()
            self._diagnostics = {"console_errors": [], "page_errors": [], "network_failures": []}
            try:
                self._playwright = await async_playwright().start()
                self._browser = await self._playwright.chromium.launch(headless=bool(args.get("headless", True)))
                self._context = await self._browser.new_context()
                await self._context.route("**/*", self._route)
                self._page = await self._context.new_page()
                self._page.set_default_timeout(15_000)
                self._attach_diagnostics(self._page)
                response = await self._page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            except Exception as exc:
                await self.close()
                raise BrowserError(f"Browser launch/navigation failed: {self._redact(str(exc))}") from exc
            return {"url": self._safe_url(self._page.url), "title": await self._page.title(), "status": response.status if response else None}

        page = self._require_page()
        if name == "browser_navigate":
            self._check_url(args["url"])
            response = await page.goto(args["url"], wait_until="domcontentloaded", timeout=30_000)
            return {"url": self._safe_url(page.url), "title": await page.title(), "status": response.status if response else None}
        if name == "browser_click":
            await page.locator(args["selector"]).click()
            return {"clicked": args["selector"]}
        if name == "browser_fill":
            await page.locator(args["selector"]).fill(args["text"])
            return {"filled": args["selector"], "characters": len(args["text"])}
        if name == "browser_press":
            await page.locator(args["selector"]).press(args["key"])
            return {"pressed": args["key"], "selector": args["selector"]}
        if name == "browser_wait":
            await page.locator(args["selector"]).wait_for(state=args.get("state", "visible"))
            return {"visible": args["selector"], "state": args.get("state", "visible")}
        if name == "browser_viewport":
            width, height = int(args["width"]), int(args["height"])
            if not 240 <= width <= 3840 or not 240 <= height <= 2160:
                raise BrowserError("Viewport dimensions must be between 240x240 and 3840x2160.")
            await page.set_viewport_size({"width": width, "height": height})
            return {"width": width, "height": height}
        if name == "browser_inspect":
            selector = args.get("selector", "body")
            text = await page.locator(selector).inner_text()
            return {"url": self._safe_url(page.url), "title": await page.title(), "selector": selector, "text": self._redact(text)[:12000]}
        if name == "browser_assert_text":
            selector, expected = args["selector"], args["text"]
            actual = await page.locator(selector).inner_text()
            return {"passed": expected in actual, "selector": selector, "expected": expected, "actual": self._redact(actual)[:4000]}
        if name == "browser_diagnostics":
            return {"url": self._safe_url(page.url), **self._diagnostics}
        if name == "browser_screenshot":
            self.workspace._require_write_consent()
            target = self.workspace._path(args.get("path", "artifacts/browser/screen.png"))
            self.workspace._require_allowed_path(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = await page.screenshot(path=str(target), full_page=bool(args.get("full_page", False)))
            return {"path": str(target.relative_to(self.workspace.root)), "_image_data_url": "data:image/png;base64," + base64.b64encode(data).decode("ascii")}
        raise BrowserError(f"Unknown browser action: {name}")

    async def close(self):
        resources = (
            ("context", self._context),
            ("browser", self._browser),
            ("Playwright", self._playwright),
        )
        self._page = self._context = self._browser = self._playwright = None
        failures = []
        for name, resource in resources:
            if resource is None:
                continue
            try:
                close = resource.stop if name == "Playwright" else resource.close
                await close()
            except Exception as exc:  # noqa: BLE001
                failures.append((name, exc))
        if failures:
            names = ", ".join(name for name, _ in failures)
            raise BrowserError(f"Failed to close browser resources: {names}") from failures[0][1]