
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import Settings
from .models import ACTION_LABELS, TradeEvent, decimal_text

logger = logging.getLogger(__name__)


def _format_order_time(milliseconds: int, timezone_name: str) -> str:
    try:
        selected_timezone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        selected_timezone = timezone.utc

    value = datetime.fromtimestamp(milliseconds / 1000, tz=timezone.utc)
    return value.astimezone(selected_timezone).isoformat(timespec="seconds")


def render_event(event: TradeEvent, settings: Settings) -> str:
    action = ACTION_LABELS[event.action]

    if event.action in {"BUY_DIRECTION", "SELL_DIRECTION"}:
        operation_text = f"{action}（开平待确认）"
    elif event.action == "DIRECTION_UNCONFIRMED":
        side_label = "买入" if event.side == "BUY" else "卖出"
        possibilities = "开多或平空" if event.side == "BUY" else "开空或平多"
        operation_text = (
            f"{action}（{side_label}；公开记录无法确认{possibilities}）"
        )
    else:
        direction = "多" if event.action.endswith("LONG") else "空"
        operation_text = f"{action}（{direction}）"

    quote_asset = event.quote_asset or "USDT"
    notional_value = event.executed_qty * event.avg_price
    operation_time = _format_order_time(
        event.operation_time, settings.timezone
    )

    return "\n".join([
        "## 📊 交易操作提醒",
        "",
        f"**交易员：** {settings.trader_name}",
        f"**操作方向：** {operation_text}",
        "",
        "---",
        "",
        "### 💹 成交信息",
        "",
        f"- **交易对：** {event.symbol}",
        f"- **成交价格：** {decimal_text(event.avg_price)} {quote_asset}",
        f"- **成交数量：** {decimal_text(event.executed_qty)}",
        f"- **成交价值：** {decimal_text(notional_value)} {quote_asset}",
        f"- **订单类型：** {event.order_type}",
        "",
        "---",
        "",
        "### 💰 盈亏信息",
        "",
        f"- **已实现盈亏：** {decimal_text(event.total_pnl)} {quote_asset}",
        "",
        "---",
        "",
        "### 🕒 操作信息",
        "",
        f"- **操作时间：** {operation_time}",
        f"- **项目 ID：** {settings.portfolio_id}",
        "",
        "> 数据来源：币安网页公开最新操作记录（只读）",
    ])


class PushPlusNotifier:
    def __init__(self, settings: Settings, *, timeout: float = 20) -> None:
        self.settings = settings
        self.timeout = timeout

    def send_pushplus(self, event: TradeEvent) -> None:
        url = "https://www.pushplus.plus/send"

        payload = {
            "token": self.settings.pushplus_token,
            "title": f"📣 {self.settings.trader_name}｜{ACTION_LABELS[event.action]}提醒",
            "content": render_event(event, self.settings),
            "template": "markdown",
            "channel": "wechat",
        }

        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url=url,
            data=encoded,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout
            ) as response:
                http_status = response.status
                raw_body = response.read().decode("utf-8", errors="replace")

        except urllib.error.HTTPError as exc:
            # 不输出请求头、请求内容或 Token
            try:
                error_body = exc.read().decode("utf-8", errors="replace")
                try:
                    data = json.loads(error_body)
                    detail = (
                        f"PushPlus code={data.get('code')}, "
                        f"msg={data.get('msg', '无说明')}"
                    ) if isinstance(data, dict) else "响应不是 JSON 对象"
                except json.JSONDecodeError:
                    detail = "响应不是有效 JSON"
            except Exception:
                detail = "无法读取错误响应"

            raise RuntimeError(
                f"PushPlus HTTP 错误：HTTP {exc.code}；{detail}"
            ) from None

        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", "未知网络错误")
            raise RuntimeError(
                f"PushPlus 网络连接失败：{type(reason).__name__}"
            ) from None

        except TimeoutError:
            raise RuntimeError("PushPlus 请求超时") from None

        except Exception as exc:
            raise RuntimeError(
                f"PushPlus 请求异常：{type(exc).__name__}"
            ) from None

        try:
            result = json.loads(raw_body)
        except json.JSONDecodeError:
            raise RuntimeError(
                f"PushPlus 返回无效 JSON：HTTP {http_status}"
            ) from None

        if not isinstance(result, dict):
            raise RuntimeError(
                f"PushPlus 返回格式错误：HTTP {http_status}"
            )

        code = result.get("code")
        if str(code) != "200":
            message = str(result.get("msg", "未提供错误说明"))
            raise RuntimeError(
                f"PushPlus 业务发送失败：HTTP {http_status}，"
                f"code={code}，msg={message[:200]}"
            )

        logger.info(
            "[%s] PushPlus 已接受通知请求：event=%s",
            self.settings.trader_name,
            event.event_id,
        )
