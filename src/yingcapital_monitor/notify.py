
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
