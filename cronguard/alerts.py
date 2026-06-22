"""Alert delivery — Telegram, Slack webhook, or generic HTTP webhook."""

import json
import urllib.request
from typing import Any


def send_alert(alert_cfg: dict[str, Any], job_name: str, failures: list[dict]) -> None:
    """Dispatch an alert to all configured channels."""
    if not alert_cfg or not failures:
        return

    channels = alert_cfg.get("channels", [])
    for channel in channels:
        try:
            _dispatch(channel, job_name, failures)
        except Exception as exc:
            print(f"[cronguard] Alert delivery failed ({channel.get('type')}): {exc}")


def _dispatch(channel: dict, job_name: str, failures: list[dict]) -> None:
    channel_type = channel.get("type")

    if channel_type == "telegram":
        _send_telegram(channel, job_name, failures)
    elif channel_type == "slack":
        _send_slack_webhook(channel, job_name, failures)
    elif channel_type == "webhook":
        _send_generic_webhook(channel, job_name, failures)
    else:
        raise ValueError(f"Unknown alert channel type: {channel_type!r}")


def _send_telegram(channel: dict, job_name: str, failures: list[dict]) -> None:
    token = channel["token"]
    chat_id = channel["chat_id"]
    lines = [f"🚨 *cronguard: {job_name} failed*\n"]
    for f in failures:
        lines.append(f"• `{f['name']}` ({f['type']}): {f['detail']}")
    text = "\n".join(lines)

    data = json.dumps({"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=data,
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(req, timeout=10)


def _send_slack_webhook(channel: dict, job_name: str, failures: list[dict]) -> None:
    url = channel["url"]
    lines = [f":rotating_light: *cronguard: {job_name} failed*"]
    for f in failures:
        lines.append(f"• `{f['name']}` ({f['type']}): {f['detail']}")

    data = json.dumps({"text": "\n".join(lines)}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10)


def _send_generic_webhook(channel: dict, job_name: str, failures: list[dict]) -> None:
    url = channel["url"]
    payload = {"job": job_name, "failures": failures}
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10)
