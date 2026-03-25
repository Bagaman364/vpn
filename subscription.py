"""
Subscription builder.

Supported stored entries:
  • Subscription URLs  (http:// / https://) — fetched and expanded.
  • Direct proxy links (vless://, trojan://, ss://, vmess://, hysteria2://, etc.)

Output: standard base64-encoded subscription compatible with
Hiddify / Sing-box / v2rayNG / Clash-Meta.
"""

import asyncio
import base64
import logging

import httpx

import database as db

logger = logging.getLogger(__name__)

# Protocols recognised as individual proxy configs
PROXY_SCHEMES = (
    "vless://",
    "trojan://",
    "vmess://",
    "ss://",
    "ssr://",
    "tuic://",
    "hysteria://",
    "hysteria2://",
    "hy2://",
    "wireguard://",
    "wg://",
)


def _is_proxy_url(url: str) -> bool:
    return any(url.startswith(s) for s in PROXY_SCHEMES)


def _decode_subscription_body(text: str) -> list[str]:
    """Try base64 decode first; fall back to plain-text line list."""
    text = text.strip()
    try:
        # Add padding just in case
        decoded = base64.b64decode(text + "==").decode("utf-8", errors="replace")
        lines = [ln.strip() for ln in decoded.splitlines() if ln.strip()]
        # Sanity-check: at least one recognisable proxy line
        if any(_is_proxy_url(ln) for ln in lines):
            return [ln for ln in lines if _is_proxy_url(ln)]
    except Exception:
        pass

    # Plain-text subscription (some providers don't base64-encode)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return [ln for ln in lines if _is_proxy_url(ln)]


async def _fetch_sub_urls(url: str) -> list[str]:
    """Fetch a remote subscription URL and return individual proxy links."""
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return _decode_subscription_body(resp.text)
    except Exception as exc:
        logger.warning("Failed to fetch subscription %s: %s", url, exc)
        return []


async def build_subscription() -> str:
    """
    Aggregate all stored servers into one base64-encoded subscription string.
    Returns the raw base64 string (no newlines).
    """
    servers = db.get_all_servers()
    collected: list[str] = []

    tasks = []
    direct_urls = []

    for row in servers:
        url: str = row["url"]
        if url.startswith(("http://", "https://")):
            tasks.append(_fetch_sub_urls(url))
        elif _is_proxy_url(url):
            direct_urls.append(url)
        else:
            logger.warning("Unrecognised URL scheme, skipping: %s", url[:80])

    # Fetch all remote subscriptions concurrently
    if tasks:
        results = await asyncio.gather(*tasks)
        for result in results:
            collected.extend(result)

    collected.extend(direct_urls)

    payload = "\n".join(collected)
    return base64.b64encode(payload.encode("utf-8")).decode("utf-8")
