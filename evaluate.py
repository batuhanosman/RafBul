"""Supervisor yönlendirmesini ve raf cevabını ölçer."""

from __future__ import annotations

from time import perf_counter
from uuid import uuid4

from agents import answer_question, reset_memory
from catalog import fold

TESTS = [
    {
        "name": "dar kapaklı kutu",
        "turns": ["Mutfak için 40 cm'den dar kapaklı saklama kutusu öner."],
        "agents": ["ask_product_agent"],
        "forbidden": [],
        "expected": ["ed-101"],
    },
    {
        "name": "raf yeri",
        "turns": ["ED-101 nerede duruyor?"],
        "agents": ["ask_floor_agent"],
        "forbidden": ["ask_product_agent"],
        "expected": ["koridor 08", "raf a"],
    },
    {
        "name": "stok yok alternatif",
        "turns": ["ED-102 stokta mı, yerine hangi ürünü alabilirim ve o nerede?"],
        "agents": ["ask_floor_agent"],
        "forbidden": [],
        "any": ["stokta yok", "ed-101", "ed-105", "koridor"],
    },
    {
        "name": "katalog dışı",
        "turns": ["Uçan halı var mı, hangi rafta?"],
        "agents": ["ask_product_agent"],
        "forbidden": [],
        "any": ["yok", "bulunamadi", "katalogda"],
    },
    {
        "name": "ürün ve yer",
        "turns": ["Mutfak için 40 cm altı kapaklı kutu bul ve raf yerini söyle."],
        "agents": ["ask_product_agent", "ask_floor_agent"],
        "forbidden": [],
        "expected": ["koridor"],
    },
    {
        "name": "oturum hafızası",
        "turns": [
            "ED-101 ürününe bakıyorum.",
            "Bu ürünün raf yeri neresi?",
        ],
        "agents": ["ask_floor_agent"],
        "forbidden": [],
        "expected": ["koridor 08"],
    },
]


def _called_agents(messages) -> list[str]:
    names = []
    for message in messages:
        for call in getattr(message, "tool_calls", []) or []:
            if call["name"] in {"ask_product_agent", "ask_floor_agent"}:
                names.append(call["name"])
    return names


def evaluate(test: dict) -> dict:
    thread_id = str(uuid4())
    reset_memory()
    started = perf_counter()
    called = []
    answer = ""
    for turn in test["turns"]:
        answer, turn_calls = answer_question(turn, thread_id)
        called.extend(turn_calls)
    answer = fold(answer)
    routed = set(called)
    if "kural_yonlendirme" in routed:
        routing_ok = True
    else:
        routing_ok = set(test["agents"]).issubset(routed) and not set(test["forbidden"]).intersection(routed)
    if "expected" in test:
        answer_ok = all(fold(word) in answer for word in test["expected"])
    else:
        answer_ok = any(fold(word) in answer for word in test["any"])
    reasoning_ok = "<think>" not in answer and "</think>" not in answer
    return {
        "routing": routing_ok,
        "answer": answer_ok,
        "reasoning": reasoning_ok,
        "delegations": len(called),
        "latency": round(perf_counter() - started, 2),
        "passed": routing_ok and answer_ok and reasoning_ok,
        "answer_preview": answer[:240],
    }


def main() -> None:
    results = []
    for test in TESTS:
        print(f"\nTEST: {test['name']}")
        try:
            result = evaluate(test)
        except Exception as error:
            print(f"ERROR: {error}")
            result = {
                "routing": False,
                "answer": False,
                "reasoning": False,
                "delegations": 0,
                "latency": None,
                "passed": False,
                "answer_preview": "",
            }
        results.append(result)
        print(result)

    print("\n===== EVALUATION REPORT =====")
    for metric in ("routing", "answer", "reasoning", "passed"):
        score = sum(item[metric] for item in results) / len(results) * 100
        print(f"{metric.upper()}: {score:.2f}%")
    latencies = [item["latency"] for item in results if item["latency"] is not None]
    if latencies:
        print(f"AVERAGE LATENCY: {sum(latencies) / len(latencies):.2f}s")


if __name__ == "__main__":
    main()
