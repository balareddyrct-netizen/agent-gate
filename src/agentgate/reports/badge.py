"""Zero-dependency dynamic SVG trust badge generator for GitHub READMEs."""

from __future__ import annotations

import html


def render_status_badge_svg(
    label: str = "AgentGate",
    message: str = "READY",
    *,
    color: str = "#111111",
    label_bg: str = "#111111",
) -> str:
    """Render a crisp, XSS-safe shields-style SVG badge."""
    safe_label = html.escape(label.strip() or "AgentGate")
    safe_msg = html.escape(message.strip() or "READY")
    label_w = max(56, len(label.strip()) * 7 + 16)
    msg_w = max(52, len(message.strip()) * 7 + 16)
    total_w = label_w + msg_w
    label_x = label_w // 2
    msg_x = label_w + (msg_w // 2)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="20" '
        f'role="img" aria-label="{safe_label}: {safe_msg}">'
        f"<title>{safe_label}: {safe_msg}</title>"
        f'<clipPath id="r"><rect width="{total_w}" height="20" rx="3" fill="#fff"/></clipPath>'
        f'<g clip-path="url(#r)">'
        f'<rect width="{label_w}" height="20" fill="{html.escape(label_bg)}"/>'
        f'<rect x="{label_w}" width="{msg_w}" height="20" fill="{html.escape(color)}"/>'
        f"</g>"
        f'<g fill="#fff" text-anchor="middle" '
        f'font-family="ui-monospace,SFMono-Regular,Menlo,monospace" '
        f'font-size="11" font-weight="700">'
        f'<text x="{label_x}" y="14">{safe_label}</text>'
        f'<text x="{msg_x}" y="14">{safe_msg}</text>'
        f"</g></svg>"
    )
