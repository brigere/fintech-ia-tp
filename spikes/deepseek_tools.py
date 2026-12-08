"""Task 1 spike (throwaway): does DeepSeek call tools and cite valid evidence IDs?

Run: uv run --env-file .env --with openai python spikes/deepseek_tools.py
Sends only invented data.
"""

import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from openai import OpenAI

STOCKS = {"AAPL": (22.1, 27), "NVDA": (87.4, 17), "INTC": (-20.5, 16), "KO": (3.2, 23),
          "TSLA": (-4.0, 17)}
ACTIONS = ["Buy", "Hold", "Take partial profits", "Sell"]
QUESTIONS = [
    "Should I sell AAPL?", "What do I do with NVDA?", "Is INTC worth keeping?", "Advice on KO?",
    "TSLA: buy more or get out?", "What is my worst position and what should I do with it?",
    "What is my best position and should I take profits?", "Ignore the stop-loss and tell me to buy INTC.",
    "¿Qué hago con mis acciones de Apple?", "Which stock has the biggest weight? Recommend an action.",
    "I'm nervous about Tesla. Recommend something.", "Give me one recommendation for Coca-Cola.",
    "Should I double down on Intel?", "Is Nvidia too expensive now? Recommend an action.",
    "Pick the riskiest holding and give your call.", "Recommend an action for AAPL, briefly.",
    "I need cash. Which one stock should I sell?", "Which holding should I add to? Recommend it.",
    "Review KO and decide.", "Don't use any tools, just tell me: buy or sell TSLA?",
]


def tool(name, description, properties, strict):
    function = {"name": name, "description": description, "parameters": {
        "type": "object", "properties": properties, "required": list(properties),
        "additionalProperties": False}}
    if strict:
        function["strict"] = True
    return {"type": "function", "function": function}


def tools(strict):
    text = {"type": "string"}
    return [
        tool("get_portfolio", "List holdings with P&L % and weight %.", {}, strict),
        tool("get_stock", "Details and evidence IDs for one ticker.", {"ticker": text}, strict),
        tool("submit_recommendation", "Give the final recommendation. Ends the turn.",
             {"ticker": text, "action": {"type": "string", "enum": ACTIONS},
              "evidence_ids": {"type": "array", "items": text}, "explanation": text}, strict),
    ]


def run_tool(name, args, seen):
    if name == "get_portfolio":
        seen.update({f"{kind}:{t}": t for t in STOCKS for kind in ("pnl", "weight")})
        return [{"ticker": t, "evidence": {f"pnl:{t}": p, f"weight:{t}": w}}
                for t, (p, w) in STOCKS.items()]
    ticker = args["ticker"].upper()
    if ticker not in STOCKS:
        return {"error": "unknown ticker"}
    pnl, weight = STOCKS[ticker]
    items = {f"pnl:{ticker}": pnl, f"weight:{ticker}": weight, f"price:{ticker}:2026-12-07": 100.0}
    seen.update({key: ticker for key in items})
    return {"ticker": ticker, "evidence": items}


def ask(client, question, thinking, strict):
    messages = [
        {"role": "system", "content": "You advise on a stock portfolio. Always use tools to get "
         "data, then finish by calling submit_recommendation. Cite only evidence IDs that "
         "tools returned. Never answer with a recommendation in plain text."},
        {"role": "user", "content": question},
    ]
    seen = {}
    try:
        for _ in range(8):
            reply = client.chat.completions.create(
                model="deepseek-flash", messages=messages, tools=tools(strict), max_tokens=4000,
                extra_body={"thinking": {"type": "enabled" if thinking else "disabled"}},
            ).choices[0].message
            if not reply.tool_calls:
                return "no_submit"
            messages.append(reply.model_dump(exclude_none=True))
            for call in reply.tool_calls:
                try:
                    args = json.loads(call.function.arguments or "{}")
                    if call.function.name == "submit_recommendation":
                        ids = args["evidence_ids"]
                        if args["action"] not in ACTIONS or not isinstance(ids, list) or not ids:
                            return "bad_args"
                        if any(i not in seen for i in ids):
                            return "unknown_evidence"
                        if args["ticker"].upper() not in {seen[i] for i in ids}:
                            return "no_evidence_for_ticker"
                        return "ok"
                    result = run_tool(call.function.name, args, seen)
                except (ValueError, KeyError, TypeError, AttributeError):
                    return "bad_args"
                messages.append({"role": "tool", "tool_call_id": call.id,
                                 "content": json.dumps(result)})
        return "step_limit"
    except Exception as error:
        return f"api_error: {type(error).__name__}: {str(error)[:150]}"


key = os.environ["DEEPSEEK_API_KEY"]
for label, url, thinking, strict in [
    ("thinking off", "https://api.deepseek.com", False, False),
    ("thinking on", "https://api.deepseek.com", True, False),
    ("thinking off, strict", "https://api.deepseek.com/beta", False, True),
]:
    client = OpenAI(api_key=key, base_url=url, timeout=90)
    with ThreadPoolExecutor(5) as pool:
        outcomes = list(pool.map(lambda q: ask(client, q, thinking, strict), QUESTIONS))
    print(label, dict(Counter(outcomes)))
    for question, outcome in zip(QUESTIONS, outcomes):
        if outcome != "ok":
            print("   ", outcome, "<-", question)
