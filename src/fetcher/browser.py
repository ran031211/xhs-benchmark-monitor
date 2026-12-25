from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator

PARTNER_HOME_URL = "https://partner.xiaohongshu.com/partner/subAccount-list"
INDUSTRY_DASHBOARD_URL = "https://partner.xiaohongshu.com/partner/industry-dashboard"
JUGUANG_CAMPAIGN_GROUP_URL = (
    "https://ad.xiaohongshu.com/aurora/ad/manage/campaigngroup?vSellerId={vseller_id}"
)


@contextmanager
def open_persistent_context(cfg: Dict[str, Any], *, headless_override: bool | None = None) -> Iterator[Any]:
    """Launch a persistent Chrome context using Playwright.

    Persistent profile keeps the partner platform login session locally inside
    ``./browser_profile`` (excluded by .gitignore) so users do not need to scan
    QR codes on every run.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Run `pip install -r requirements.txt` first, "
            "or run `python run_monitor.py --demo` to test offline without a browser."
        ) from exc

    browser_cfg = cfg.get("browser", {})
    profile_dir = Path(browser_cfg.get("user_data_dir", "./browser_profile")).resolve()
    profile_dir.mkdir(parents=True, exist_ok=True)

    headless = (
        headless_override
        if headless_override is not None
        else bool(browser_cfg.get("headless", False))
    )
    channel = browser_cfg.get("channel", "chrome")
    timeout_ms = int(browser_cfg.get("timeout_ms", 30000))

    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel=channel,
            headless=headless,
            viewport={"width": 1440, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        context.set_default_timeout(timeout_ms)
        try:
            yield context
        finally:
            context.close()


def interactive_login(cfg: Dict[str, Any]) -> None:
    """Open Xiaohongshu Partner Platform for manual login and persist the session."""
    print("[login] 正在打开小红书合作伙伴平台，请在浏览器中完成登录并进入子账户列表页...")
    with open_persistent_context(cfg, headless_override=False) as context:
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(PARTNER_HOME_URL, wait_until="domcontentloaded")
        print("[login] 登录完成后请按 Enter 键关闭浏览器并保存登录态（登录态仅存于本地 browser_profile/）。")
        input()
    print("[login] 登录态已保存到本地。")
