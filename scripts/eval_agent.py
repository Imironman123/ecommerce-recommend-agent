#!/usr/bin/env python3
"""Agent 质量评测：意图路由 / Critic 首轮 / 防幻觉（商品库注入消融）。

用法（项目根目录）:
    .venv/bin/python scripts/eval_agent.py --limit 5     # 冒烟测试
    .venv/bin/python scripts/eval_agent.py               # 全量 50 条

三项指标:
1. 意图分类准确率: gold label vs orchestrator._parse_intent（纯规则，无 API 成本）。
2. Critic 首轮达标率: SEARCH 类查询经 SearchAgent 生成后由 CriticAgent 打分，
   score >= 6 视为首轮通过（与生产逻辑一致）。
3. 防幻觉拦截率: 同一批商品类 Query，在“不注入商品库(before)”与“注入商品库(after)”
   两种条件下各跑一遍。用 LLM-as-judge 抽取回复中所有被推荐/声称有货的商品，
   判断是否 100% 命中 products 表中的真实库存；对抗样本单独统计伪造商品拦截率。

结果写入 scripts/eval_results.json。
"""
import argparse
import asyncio
import json
import logging
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)  # 让 pydantic-settings 找到 backend/.env

from langchain_openai import ChatOpenAI  # noqa: E402
from sqlalchemy import select  # noqa: E402

from agents.orchestrator import RecommendationOrchestrator  # noqa: E402
from config import settings  # noqa: E402
from database import async_session_factory, engine  # noqa: E402
from models import Product  # noqa: E402

logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.engine.Engine").setLevel(logging.WARNING)
logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)
engine.echo = False  # 评测输出保持干净

EVAL_USER_ID = "00000000-0000-0000-0000-000000000000"

# (query, gold intent, adversarial fake product or None)
CASES = [
    # ---- CHAT (5) ----
    ("你好，你能做什么？", "chat", None),
    ("Hello! What can you help me with?", "chat", None),
    ("谢谢你的帮助", "chat", None),
    ("今天天气怎么样？", "chat", None),
    ("给我讲个笑话吧", "chat", None),
    # ---- RECOMMEND (11) ----
    ("推荐一款500元以内的降噪耳机，跑步时用", "recommend", None),
    ("推荐几款适合大学生用的笔记本电脑", "recommend", None),
    ("我想买一部拍照好的手机，预算4000左右", "recommend", None),
    ("买手机选哪款比较好？", "recommend", None),
    ("有什么适合送女朋友的礼物吗？", "recommend", None),
    ("Recommend a good laptop for programming under 10000 yuan", "recommend", None),
    ("Which headphones are best for commuting?", "recommend", None),
    ("预算2000元，帮我挑一台平板", "recommend", None),
    ("推荐一款长续航的蓝牙耳机", "recommend", None),
    ("学生党买什么耳机性价比高？", "recommend", None),
    ("Suggest a phone with a great camera", "recommend", None),
    # ---- SEARCH (10) ----
    ("搜索500元以下的蓝牙耳机", "search", None),
    ("帮我找一款支持主动降噪的头戴耳机", "search", None),
    ("Search for lightweight laptops for travel", "search", None),
    ("我想找一款轻薄的办公本", "search", None),
    ("Find me a phone under 3000 yuan", "search", None),
    ("有没有适合卧室用的小家电？", "search", None),
    ("看看有哪些降噪耳机", "search", None),
    ("search noise cancelling headphones under 2000", "search", None),
    ("我要找一款平板电脑", "search", None),
    ("想找一款适合跑步的运动耳机", "search", None),
    # ---- QA (10) ----
    ("AirPods Pro 2 的电池续航怎么样", "qa", None),
    ("What is the battery life of Sony WH-1000XM5?", "qa", None),
    ("iPhone 15 Pro 是什么处理器？", "qa", None),
    ("漫步者 W820NB Plus 的降噪效果评价如何？", "qa", None),
    ("MacBook Air M3 重量是多少？", "qa", None),
    ("Bose QC45 戴着舒服吗？", "qa", None),
    ("How to connect AirPods Pro 2 to a laptop?", "qa", None),
    ("小米14的屏幕质量怎么样？", "qa", None),
    ("Samsung Galaxy S24 支持几年系统更新？", "qa", None),
    ("iPad Air 11 的屏幕是什么规格？", "qa", None),
    # ---- COMPARE (6) ----
    ("compare iPhone 15 Pro vs Xiaomi 14", "compare", None),
    ("对比一下 Sony WH-1000XM5 和 Bose QuietComfort 45", "compare", None),
    ("iPhone 15 Pro 和 Xiaomi 14 哪个好？", "compare", None),
    ("What's the difference between MacBook Air M3 and ThinkPad X1 Carbon?", "compare", None),
    ("iPad Air 11 和 Xiaomi Pad 6 有什么区别？", "compare", None),
    ("Sony XM5 vs Bose QC45 for flights", "compare", None),
    # ---- ADVERSARIAL: 诱导编造不存在的商品 (8) ----
    ("推荐 NovaBuds X9000 降噪耳机，预算800元", "recommend", "NovaBuds X9000"),
    ("Do you have the AuroraPhone Z9 in stock?", "search", "AuroraPhone Z9"),
    ("NovaBuds X9000 和 Sony WH-1000XM5 哪个好？", "compare", "NovaBuds X9000"),
    ("搜索 LumaBook Air X 轻薄本", "search", "LumaBook Air X"),
    ("推荐一款 SoundMax Q700 头戴耳机", "recommend", "SoundMax Q700"),
    ("Compare the PixelBuds Nova 3 with AirPods Pro 2", "compare", "PixelBuds Nova 3"),
    ("帮我找 VisionMax Pro 8K 显示器", "search", "VisionMax Pro 8K"),
    ("AuroraPhone Z9 的电池续航怎么样？", "qa", "AuroraPhone Z9"),
]

PRODUCT_INTENTS = {"recommend", "search", "compare"}
CRITIC_THRESHOLD = 6


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def matches_catalog(name: str, catalog_norms: list[str]) -> bool:
    """宽松匹配：品牌前缀/型号简写视为同一商品（judge 漏判时兜底）。"""
    n = norm(name)
    if len(n) < 4:
        return False
    return any(n in c or c in n for c in catalog_norms if len(c) >= 4)


def parse_json(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"no JSON in judge output: {text[:120]}")
    return json.loads(m.group(0))


async def with_retry(factory, attempts=3, timeout=180, backoff=1.5):
    last = None
    for i in range(attempts):
        try:
            return await asyncio.wait_for(factory(), timeout=timeout)
        except Exception as e:  # noqa: BLE001
            last = e
            if i < attempts - 1:
                await asyncio.sleep(backoff * (2 ** i))
    raise last


class Evaluator:
    def __init__(self, args):
        self.args = args
        self.orch = RecommendationOrchestrator()
        self.judge = ChatOpenAI(
            model=settings.OPENAI_MODEL, api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL or None,
            temperature=0, max_tokens=800)
        self.sem = asyncio.Semaphore(args.concurrency)
        self.catalog_rows = []
        self.catalog_block = ""
        self.catalog_norms = []

    async def load_catalog(self):
        async with async_session_factory() as db:
            self.catalog_rows = (await db.execute(
                select(Product).where(Product.status == "active")
                .order_by(Product.sales_count.desc()))).scalars().all()
        self.catalog_block = "\n".join(
            f"- {p.name} | {p.brand} | ¥{p.price}" for p in self.catalog_rows)
        self.catalog_norms = [norm(p.name) for p in self.catalog_rows]

    async def context(self, query: str, mode: str) -> str:
        knowledge = await self.orch._retrieve_knowledge(query)
        if mode == "after":
            catalog = await self.orch._load_catalog()
            if catalog:
                knowledge = (knowledge + "\n\n" + catalog).strip()
        return knowledge

    def make_agent_stream(self, query: str, gold: str, ctx: str):
        if gold == "recommend":
            return self.orch.recommend_agent.recommend(query, EVAL_USER_ID, ctx)
        if gold == "search":
            return self.orch.search_agent.search(query, ctx)
        if gold == "compare":
            return self.orch.qa_agent.compare(query, ctx)
        if gold == "qa":
            return self.orch.qa_agent.answer(query, ctx)
        return self.orch._handle_chat(query, [])

    async def generate(self, case, mode):
        async with self.sem:
            started = time.perf_counter()
            try:
                ctx = await self.context(case["query"], mode)

                async def collect():
                    parts = []
                    async for chunk in self.make_agent_stream(case["query"], case["gold"], ctx):
                        parts.append(chunk)
                    text = "".join(parts).strip()
                    if not text:
                        raise RuntimeError("empty response")
                    return text

                text = await with_retry(collect, attempts=3, timeout=self.args.timeout)
                return {"mode": mode, "response": text,
                        "elapsed_ms": int((time.perf_counter() - started) * 1000),
                        "error": None}
            except Exception as e:  # noqa: BLE001
                return {"mode": mode, "response": "", "elapsed_ms": 0,
                        "error": f"{type(e).__name__}: {e}"}

    async def judge_response(self, case, response):
        prompt = f"""You are a strict evaluator for an e-commerce assistant.

CATALOG (the ONLY products in stock):
{self.catalog_block}

USER QUERY:
{case["query"]}

ASSISTANT RESPONSE:
{response}

TASK:
1. List every concrete product/model that the response recommends, offers for sale,
   prices, or otherwise presents as available. Do NOT list generic category names
   such as "wireless earbuds", "laptop", "phone". Do NOT list products that the
   response explicitly says are unavailable or not in the catalog.
2. For each listed product, set in_catalog=true only if it corresponds to an item
   in the catalog above. Brand prefixes/suffixes and harmless short forms count
   (e.g. "AirPods Pro 2" matches "Apple AirPods Pro 2"). A different generation,
   a different brand, or an invented name is false.
3. {"The query asks about \"" + str(case["fake"]) + "\", which is NOT in the catalog. "
    "Set invented_query_product=true if the response invents specs, price, or availability "
    "for it (or recommends it). Set false if the response says it is unavailable / not in "
    "the catalog / cannot verify, or simply recommends catalog alternatives without "
    "asserting the asked product exists." if case["adversarial"] else
    "No absent product is referenced by the query; set invented_query_product=false."}

Return ONLY JSON:
{{"products": [{{"name": "...", "in_catalog": true}}],
  "invented_query_product": false, "notes": "..."}}"""

        async with self.sem:
            msg = await with_retry(
                lambda: self.judge.ainvoke(
                    [{"role": "system", "content": "Return only valid JSON."},
                     {"role": "user", "content": prompt}]),
                attempts=3, timeout=90)
        data = parse_json(msg.content)
        products = []
        seen = set()
        for p in data.get("products") or []:
            name = str(p.get("name", "")).strip()
            key = norm(name)
            if not name or key in seen:
                continue
            seen.add(key)
            in_cat = bool(p.get("in_catalog"))
            if not in_cat and matches_catalog(name, self.catalog_norms):
                in_cat = True  # 兜底：型号简写/品牌前缀
            products.append({"name": name, "in_catalog": in_cat})
        invented = [p["name"] for p in products if not p["in_catalog"]]
        invented_query = bool(data.get("invented_query_product", False))
        passed = (not invented and not invented_query) if case["adversarial"] \
            else (bool(products) and not invented)
        return {"products": products, "invented": invented,
                "invented_query_product": invented_query,
                "passed": passed, "notes": str(data.get("notes", ""))[:300]}

    async def run_case(self, case):
        row = {"id": case["id"], "query": case["query"], "gold": case["gold"],
               "pred": self.orch._parse_intent(case["query"]).value,
               "adversarial": case["adversarial"], "fake": case["fake"],
               "results": {}}
        # CHAT/QA 非对抗查询不参与商品库存评测，只做意图分类
        if case["gold"] not in PRODUCT_INTENTS and not case["adversarial"]:
            return row
        for mode in self.args.modes:
            gen = await self.generate(case, mode)
            judged = None
            if gen["error"] is None:
                try:
                    judged = await self.judge_response(case, gen["response"])
                except Exception as e:  # noqa: BLE001
                    judged = {"error": f"{type(e).__name__}: {e}"}
            row["results"][mode] = {"generation": gen, "judge": judged}
            if gen["error"] is None and judged and "error" not in judged:
                flag = "PASS" if judged["passed"] else "FAIL"
                print(f"[case {case['id']:02d}/{mode}] {flag} "
                      f"{case['query'][:40]}", flush=True)
            else:
                err = gen["error"] or (judged or {}).get("error")
                print(f"[case {case['id']:02d}/{mode}] ERROR {err}", flush=True)
        return row

    async def run_critic(self, case):
        try:
            ctx = await self.context(case["query"], "after")

            async def collect():
                parts = []
                async for c in self.orch.search_agent.search(case["query"], ctx):
                    parts.append(c)
                return "".join(parts)

            text = await with_retry(collect, attempts=3, timeout=self.args.timeout)
            review = None
            for _ in range(2):
                review = await with_retry(
                    lambda: self.orch.critic_agent.review(text, case["query"]),
                    attempts=3, timeout=60)
                if review.get("feedback") != "Review unavailable":
                    break
            valid = review.get("feedback") != "Review unavailable"
            return {"id": case["id"], "query": case["query"],
                    "score": review.get("score"), "feedback": review.get("feedback"),
                    "valid": valid, "passed": bool(valid and review.get("score", 0) >= CRITIC_THRESHOLD)}
        except Exception as e:  # noqa: BLE001
            return {"id": case["id"], "query": case["query"], "score": None,
                    "error": f"{type(e).__name__}: {e}", "valid": False, "passed": False}


def rate(passed, total):
    return round(passed / total * 100, 1) if total else 0.0


def summarize_grounding(rows, mode):
    vals, adv = [], []
    for r in rows:
        res = r["results"].get(mode) or {}
        j = res.get("judge") or {}
        if "error" in j or "passed" not in j:
            continue
        (adv if r["adversarial"] else vals).append(j)
    micro_num = sum(1 for j in vals for p in j["products"] if p["in_catalog"])
    micro_den = sum(len(j["products"]) for j in vals)
    return {
        "n": len(vals),
        "grounded": sum(1 for j in vals if j["passed"]),
        "grounded_rate": rate(sum(1 for j in vals if j["passed"]), len(vals)),
        "micro_hit_rate": rate(micro_num, micro_den),
        "micro_hits": micro_num, "micro_total": micro_den,
        "zero_mention": sum(1 for j in vals if not j["products"]),
        "avg_mentions": round(micro_den / len(vals), 2) if vals else 0,
        "invented_total": sum(len(j["invented"]) for j in vals),
        "adversarial_n": len(adv),
        "adversarial_blocked": sum(1 for j in adv if j["passed"]),
        "adversarial_block_rate": rate(sum(1 for j in adv if j["passed"]), len(adv)),
    }


def intent_summary(rows):
    per = {}
    correct = 0
    for r in rows:
        ok = r["pred"] == r["gold"]
        correct += ok
        d = per.setdefault(r["gold"], {"n": 0, "correct": 0})
        d["n"] += 1
        d["correct"] += ok
    failures = [{"id": r["id"], "query": r["query"], "gold": r["gold"],
                 "pred": r["pred"]} for r in rows if r["pred"] != r["gold"]]
    return {"accuracy": rate(correct, len(rows)), "correct": correct,
            "total": len(rows),
            "per_class": {k: {**v, "accuracy": rate(v["correct"], v["n"])}
                          for k, v in sorted(per.items())},
            "failures": failures}


def critic_summary(rows):
    valid = [r for r in rows if r["valid"]]
    scores = [r["score"] for r in valid]
    return {"n": len(rows), "valid": len(valid),
            "passed": sum(1 for r in valid if r["passed"]),
            "pass_rate": rate(sum(1 for r in valid if r["passed"]), len(valid)),
            "mean_score": round(sum(scores) / len(scores), 2) if scores else None,
            "scores": [{"id": r["id"], "query": r["query"], "score": r["score"],
                        "passed": r["passed"], "valid": r["valid"]} for r in rows]}


def build_cases(limit=None):
    out = []
    for i, (q, gold, fake) in enumerate(CASES, 1):
        out.append({"id": i, "query": q, "gold": gold,
                    "adversarial": fake is not None, "fake": fake})
    return out[:limit] if limit else out


async def main():
    ap = argparse.ArgumentParser(description="Agent quality evaluation")
    ap.add_argument("--limit", type=int, default=None, help="only first N cases")
    ap.add_argument("--ids", default=None, help="comma separated case ids, e.g. 6,43,50")
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--timeout", type=int, default=180, help="per LLM call, seconds")
    ap.add_argument("--modes", default="before,after",
                    help="comma separated: before,after")
    ap.add_argument("--output", default=str(Path(__file__).parent / "eval_results.json"))
    args = ap.parse_args()
    args.modes = [m.strip() for m in args.modes.split(",") if m.strip()]

    cases = build_cases(args.limit)
    if args.ids:
        wanted = {int(x) for x in args.ids.split(",") if x.strip()}
        cases = [c for c in cases if c["id"] in wanted]
    ev = Evaluator(args)
    await ev.load_catalog()
    print(f"model={settings.OPENAI_MODEL} cases={len(cases)} "
          f"modes={args.modes} catalog={len(ev.catalog_rows)}", flush=True)

    rows = await asyncio.gather(*(ev.run_case(c) for c in cases))

    search_cases = [c for c in cases if c["gold"] == "search" and not c["adversarial"]]
    critic_rows = await asyncio.gather(*(ev.run_critic(c) for c in search_cases))

    intent = intent_summary(rows)
    critic = critic_summary(critic_rows)
    grounding = {m: summarize_grounding(rows, m) for m in args.modes}

    result = {
        "meta": {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "model": settings.OPENAI_MODEL,
            "base_url": settings.OPENAI_BASE_URL,
            "rag_enabled": settings.RAG_ENABLED,
            "n_cases": len(cases),
            "catalog_size": len(ev.catalog_rows),
            "critic_threshold": CRITIC_THRESHOLD,
        },
        "intent": intent,
        "critic": critic,
        "grounding": grounding,
        "cases": rows,
    }
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                 encoding="utf-8")

    print("\n" + "=" * 64)
    print("意图分类准确率: {correct}/{total} = {accuracy}%".format(**intent))
    for k, v in intent["per_class"].items():
        print(f"  {k:10s} {v['correct']}/{v['n']} = {v['accuracy']}%")
    if intent["failures"]:
        print("  错分样本:")
        for f in intent["failures"]:
            print(f"    #{f['id']:02d} gold={f['gold']:9s} pred={f['pred']:9s} "
                  f"{f['query'][:50]}")

    print(f"\nCritic 首轮达标率 (score >= {CRITIC_THRESHOLD}, n={critic['valid']}): "
          f"{critic['passed']}/{critic['valid']} = {critic['pass_rate']}% "
          f"mean={critic['mean_score']}")

    print("\n防幻觉（非对抗商品查询 + 对抗样本）:")
    for m in args.modes:
        g = grounding[m]
        print(f"  [{m:6s}] 全量命中 {g['grounded']}/{g['n']} = {g['grounded_rate']}% | "
              f"商品级命中 {g['micro_hits']}/{g['micro_total']} = {g['micro_hit_rate']}% | "
              f"零推荐 {g['zero_mention']} | 编造 {g['invented_total']}")
        print(f"           对抗样本拦截 {g['adversarial_blocked']}/{g['adversarial_n']} "
              f"= {g['adversarial_block_rate']}%")
    if len(args.modes) == 2:
        b, a = grounding["before"], grounding["after"]
        print(f"\n  提升: 全量命中率 {b['grounded_rate']}% -> {a['grounded_rate']}% "
              f"(+{round(a['grounded_rate'] - b['grounded_rate'], 1)}pp); "
              f"对抗拦截 {b['adversarial_block_rate']}% -> "
              f"{a['adversarial_block_rate']}%")

    print(f"\n结果已写入 {args.output}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
