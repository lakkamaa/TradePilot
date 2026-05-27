from __future__ import annotations


def exchange_prefix(stock_code: str) -> str:
    return "sh" if stock_code.startswith(("6", "9")) else "sz"


def tencent_symbol(stock_code: str) -> str:
    return f"{exchange_prefix(stock_code)}{stock_code}"


def sina_symbol(stock_code: str) -> str:
    return tencent_symbol(stock_code)


def eastmoney_secid(stock_code: str) -> str:
    market = "1" if stock_code.startswith(("6", "9")) else "0"
    return f"{market}.{stock_code}"


def yahoo_symbol(stock_code: str) -> str:
    if stock_code.startswith(("6", "9", "5")):
        return f"{stock_code}.SS"
    if stock_code.startswith(("4", "8")):
        return f"{stock_code}.BJ"
    return f"{stock_code}.SZ"

