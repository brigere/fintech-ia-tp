# Architecture

A local Streamlit app built with ports and adapters. Source dependencies point inward: `adapters` -> `application` -> `domain`.

## Big picture

Code decides what is allowed, the AI explains within those limits, and code checks the answer before you see it.

```mermaid
flowchart LR
    user([Investor]) -- "holdings and questions" --> app["Stock Advisor<br/>web app"]
    yahoo[("Yahoo Finance<br/>prices and news")] --> app
    app <--> db[("Local database")]
    app --> rules["1. Rules<br/>set the limits"]
    rules --> agent["2. AI agent<br/>weighs news and explains"]
    agent <--> model[("DeepSeek<br/>language model")]
    agent --> check["3. Safety check<br/>rejects what breaks the limits"]
    check -- "recommendation with evidence" --> user
```

## Components

Solid arrows are calls. Dotted arrows mean "implements this port".

```mermaid
flowchart TB
    user([Investor])
    ui["app.py + charts.py<br/>Streamlit UI"]
    boot["bootstrap.py + config.py<br/>choose and wire adapters"]
    user --> ui
    ui -- "build()" --> boot

    subgraph application["application"]
        advisor["Advisor<br/>agent loop"]
        tools["ToolSession<br/>agent tools"]
        sentiment["SentimentService<br/>headline scoring"]
        portfolio["PortfolioService<br/>holdings, P&L, rule results"]
        ports{{"Ports<br/>LLMProvider, MarketData, FundamentalsSource,<br/>NewsSource, Repository, PriceCache,<br/>NewsStore, DecisionLog"}}
        cache["CachedMarketData<br/>decorator"]
    end

    subgraph domain["domain: no I/O, no SDKs"]
        rules["rules.py<br/>baseline action"]
        guard["guardrails.py<br/>checks on model proposals"]
        models["models.py<br/>shared types"]
    end

    subgraph adapters["adapters"]
        llm["llm<br/>OpenAI-compatible, Anthropic, fake"]
        market["market<br/>Yahoo prices and fundamentals"]
        news["news<br/>Yahoo headlines"]
        storage["storage<br/>SQLite, in-memory"]
        demo["demo<br/>invented prices and news"]
    end

    ui --> advisor
    ui --> portfolio
    advisor --> tools
    advisor --> guard
    advisor --> ports
    tools --> portfolio
    tools --> sentiment
    tools --> ports
    sentiment --> ports
    portfolio --> rules
    portfolio --> ports
    cache --> ports

    llm -.-> ports
    market -.-> ports
    news -.-> ports
    storage -.-> ports
    demo -.-> ports
    cache -.-> ports

    llm --> deepseek[("DeepSeek API<br/>or Claude")]
    market --> yahoo[("Yahoo Finance")]
    news --> yahoo
    storage --> db[("stock_advisor.db")]
```

`models.py` is used by every layer, so its arrows are left out.

## One chat question

```mermaid
sequenceDiagram
    actor U as Investor
    participant UI as app.py
    participant A as Advisor
    participant M as Language model
    participant T as ToolSession
    participant G as guardrails
    participant DB as Decision log

    U->>UI: question (after consent)
    UI->>A: ask(question, recent history)
    A->>M: system prompt, question, tool definitions

    loop at most 6 steps
        M-->>A: tool call
        A->>T: get_portfolio / get_stocks
        T-->>A: rule result, percentages, scored headlines, evidence IDs
        A->>M: tool result
    end

    M-->>A: submit_recommendations
    A->>G: check action and evidence IDs
    G-->>A: violations, if any
    A->>DB: log each proposal

    opt something was rejected (one retry only)
        A->>M: reasons for rejection
        M-->>A: new submission
        A->>G: check again
        G-->>A: violations, if any
        A->>DB: log each proposal
    end

    A-->>UI: cards, with the rule result where a proposal failed
    UI-->>U: action, explanation, evidence from stored data
```

If the model answers in plain text instead, the UI labels it as unchecked commentary. If the model cannot be reached, the chat says so and the portfolio tab keeps working.

Headlines are scored by the same model in a separate call, once per headline and model, then read from the cache.

## What the model may change

Rules in `domain/rules.py` run in order and the first match wins. Only then may the model act.

```mermaid
flowchart LR
    start([Holding]) --> bad{"No price, stale,<br/>or move over 25%?"}
    bad -- yes --> none["No recommendation<br/>locked"]
    bad -- no --> stop{"Loss at or past<br/>stop-loss?"}
    stop -- yes --> sell["Sell<br/>locked"]
    stop -- no --> take{"Gain at or past<br/>take-profit?"}
    take -- yes --> partial["Take partial profits"]
    take -- no --> trend{"Uptrend and below<br/>maximum weight?"}
    trend -- yes --> buy["Buy"]
    trend -- no --> hold["Hold"]

    buy -. "negative news" .-> hold
    hold -. "negative news, gaining" .-> partial
    hold -. "negative news, flat or losing" .-> reduce["Reduce"]
```

Dotted arrows are the only changes the model can make, each needing a cited negative headline about that company. A `Hold` it was moved to from `Buy` cannot be moved again.

## Run modes

| `STOCK_ADVISOR_MODE` | Prices and news | Chat | Storage |
|---|---|---|---|
| `live` (default) | Yahoo Finance | Language model | SQLite |
| `demo-agent` | Invented | Language model | In memory |
| `demo` | Invented | Keyword matching, no model | In memory |
