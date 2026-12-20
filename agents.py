"""Supervisor, ürün ve raf ajanları."""

from __future__ import annotations

from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver

from config import AGENT_MODEL, OLLAMA_HOST
from tools import (
    describe_need,
    locate_product,
    remember_product,
    search_products,
    shopping_list,
    similar_products,
)

agent_model = ChatOllama(
    model=AGENT_MODEL,
    base_url=OLLAMA_HOST,
    temperature=0,
    reasoning=False,
    num_predict=1200,
)

supervisor_model = ChatOllama(
    model=AGENT_MODEL,
    base_url=OLLAMA_HOST,
    temperature=0,
    reasoning=False,
    num_predict=400,
)

product_agent = create_agent(
    model=agent_model,
    tools=[search_products, describe_need],
    system_prompt=(
        "/no_think\n"
        "Ürün sorusunda search_products çağır. Ölçü, oda ve bütçeyi araca ayrı yaz. "
        "Sonucu Türkçe aktar. Koridor yazma. Katalogda yoksa bulunamadı de."
    ),
)

floor_agent = create_agent(
    model=agent_model,
    tools=[locate_product, similar_products, remember_product, shopping_list],
    system_prompt=(
        "/no_think\n"
        "Yer için locate_product çağır. Stok yoksa similar_products çağır. "
        "Liste için remember_product veya shopping_list çağır. "
        "Koridor, raf ve kutuyu araçtan aynen yaz."
    ),
)


def message_text(message) -> str:
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                parts.append(str(block.get("text", "")))
        return "\n".join(part for part in parts if part)
    return str(content)


def with_no_think(question: str) -> str:
    text = question.strip()
    if text.startswith("/no_think"):
        return text
    return "/no_think\n" + text


def invoke_agent(agent, question: str) -> str:
    result = agent.invoke(
        {"messages": [("user", with_no_think(question))]},
        config={"recursion_limit": 8},
    )
    return visible_answer(result["messages"])


_LAST_PRODUCT = ""


def reset_memory() -> None:
    global _LAST_PRODUCT
    _LAST_PRODUCT = ""


def remember_product_id(text: str) -> None:
    global _LAST_PRODUCT
    import re
    found = re.findall(r"ED-\d+", text, flags=re.IGNORECASE)
    if found:
        _LAST_PRODUCT = found[-1].upper()


def with_memory(question: str) -> str:
    text = question.strip()
    if _LAST_PRODUCT and "ed-" not in text.casefold() and _refers_to_previous(text):
        text = f"{text} Ürün kodu: {_LAST_PRODUCT}."
    return with_no_think(text)


def _refers_to_previous(question: str) -> bool:
    from catalog import fold
    text = fold(question)
    return any(word in text for word in ("bu urun", "az once", "fiyat", "onun", "ayni", "listeye"))


def catalog_answer(question: str) -> str:
    import re
    from catalog import find_products, fold, shelf_location, show_list, suggest_similar

    text = fold(question)
    if "liste" in text and "ekle" not in text:
        return show_list()["message"]

    ids = re.findall(r"ED-\d+", question, flags=re.IGNORECASE)
    wants_alt = any(word in text for word in ("yerine", "alternatif", "oner"))
    if ids:
        located = shelf_location(ids[0])
        message = located["message"]
        if located.get("status") == "OUT_OF_STOCK" or wants_alt:
            similar = suggest_similar(ids[0])
            message = message + " " + similar["message"]
        return message

    width = None
    width_match = re.search(r"(\d+)\s*cm", text)
    if width_match:
        width = width_match.group(1)
    cleaned = re.sub(r"\d+\s*cm", " ", question, flags=re.IGNORECASE)
    for word in ("öner", "oner", "altı", "alti", "arıyorum", "istiyorum"):
        cleaned = cleaned.replace(word, " ")
    found = find_products(
        query=cleaned,
        max_width_cm=width or "",
        needs_lid="evet" if "kapakli" in text else "",
        room="mutfak" if "mutfak" in text else "",
    )
    if found["status"] != "OK":
        return "Katalogda yok. Yer kodu üretilmedi."
    cards = found["products"]
    if "kutu" in text:
        boxed = [card for card in cards if "kutu" in card["name"].casefold()]
        if boxed:
            cards = boxed
    lines = []
    for card in cards[:3]:
        lines.append(
            f"{card['id']} {card['name']} ({card['color']}), {card['price']}. {card['location']}"
        )
    return " ".join(lines)


def route_without_model(question: str) -> str:
    from catalog import fold
    text = fold(question)
    wants_place = any(word in text for word in ("nerede", "koridor", "rafta", "stok", "liste"))
    agent = floor_agent if wants_place or "ed-" in text else product_agent
    answer = invoke_agent(agent, question)
    if _looks_unfinished(answer):
        return catalog_answer(question)
    return answer


def answer_question(question: str, thread_id: str) -> tuple[str, list[str]]:
    prepared = with_memory(question)
    calls = []
    answer = ""
    try:
        result = supervisor.invoke(
            {"messages": [("user", prepared)]},
            config={"configurable": {"thread_id": thread_id}, "recursion_limit": 8},
        )
        latest = _latest_turn(result["messages"])
        for message in latest:
            for call in getattr(message, "tool_calls", []) or []:
                if call["name"] in {"ask_product_agent", "ask_floor_agent"}:
                    calls.append(call["name"])
        if calls:
            answer = visible_answer(latest)
    except Exception:
        calls = []
        answer = ""
    if not calls or _looks_unfinished(answer):
        calls = ["kural_yonlendirme"]
        follow = question
        if _LAST_PRODUCT and "ed-" not in question.casefold() and _refers_to_previous(question):
            follow = f"{question} Ürün kodu: {_LAST_PRODUCT}."
        answer = route_without_model(follow)
        if _looks_unfinished(answer):
            answer = catalog_answer(follow)
    remember_product_id(question + " " + answer)
    return answer, calls


def _latest_turn(messages) -> list:
    start = 0
    for index, message in enumerate(messages):
        if getattr(message, "type", "") == "human":
            start = index
    return messages[start:]


def visible_answer(messages) -> str:
    final = ""
    for message in reversed(messages):
        if getattr(message, "type", "") == "ai" and not getattr(message, "tool_calls", None):
            final = message_text(message).strip()
            break
    if final and not _looks_unfinished(final):
        return final
    tool_lines = []
    for message in messages:
        if getattr(message, "type", "") != "tool":
            continue
        tool_lines.append(_tool_text(message_text(message)))
    if tool_lines:
        return "\n".join(line for line in tool_lines if line)
    return final or "Cevap üretilemedi. İsteği ürün kodu veya ölçüyle yeniden yazın."


def _looks_unfinished(text: str) -> bool:
    folded = text.casefold()
    starters = ("okay", "ok,", "let's", "the user", "first,")
    if folded.startswith(starters):
        return True
    if "koridor" in folded or "ed-" in folded or "bulunamad" in folded or "stokta" in folded:
        return False
    return len(text) > 40 and text[-1] not in ".!?"


def _tool_text(raw: str) -> str:
    text = raw.strip()
    if text.startswith("{"):
        try:
            import json
            payload = json.loads(text)
        except json.JSONDecodeError:
            return text
        if isinstance(payload, dict) and payload.get("message"):
            return str(payload["message"])
    return text


@tool
def ask_product_agent(question: str) -> str:
    """İhtiyaca uyan ürünleri, fiyatı ve stok durumunu bulur."""
    return invoke_agent(product_agent, question)


@tool
def ask_floor_agent(question: str) -> str:
    """Ürünün raf yerini, alternatifini ve alışveriş listesini söyler."""
    return invoke_agent(floor_agent, question)


supervisor = create_agent(
    model=supervisor_model,
    tools=[ask_product_agent, ask_floor_agent],
    system_prompt=(
        "/no_think\n"
        "Ürün, fiyat ve öneri için ask_product_agent çağır. "
        "Yer, stok, alternatif ve liste için ask_floor_agent çağır. "
        "Ürün kodunu uzmana aynen yaz. Araç sonucunu kısa Türkçe aktar."
    ),
    checkpointer=InMemorySaver(),
)


if __name__ == "__main__":
    print(invoke_agent(product_agent, "Mutfak için 40 cm altı kapaklı kutu"))
