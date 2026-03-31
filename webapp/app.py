"""
Biashara Agent — Chat Web App
============================
A Flask web app that lets you chat with the Savanna Bites Restaurant AI agent.

The app connects to GitHub Models (or any OpenAI-compatible endpoint) for the LLM
and reuses the MCP server's JSON data files for tool responses.

Usage:
  1. Set your GITHUB_TOKEN:  export GITHUB_TOKEN="your-token"
  2. Start the app:          python webapp/app.py
  3. Open in browser:        http://127.0.0.1:5000
"""

import json
import os
import uuid

from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify
from openai import OpenAI
from openai import APIStatusError, AuthenticationError, PermissionDeniedError

BASE_DIR = os.path.dirname(__file__)
# Always prefer project-local .env values over inherited shell values.
load_dotenv(override=False)
load_dotenv(os.path.join(BASE_DIR, ".env"), override=True)

app = Flask(__name__)

# --------------- Configuration ---------------
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
# GitHub Models + Azure AI Inference samples use provider-prefixed model IDs.
MODEL = os.environ.get("MODEL", "openai/gpt-4.1-mini")
ENDPOINT = os.environ.get("ENDPOINT", "https://models.github.ai/inference")
USE_LOCAL_AGENT = os.environ.get("USE_LOCAL_AGENT", "false").lower() in ("1", "true", "yes")
AUTO_FALLBACK_LOCAL = os.environ.get("AUTO_FALLBACK_LOCAL", "true").lower() in ("1", "true", "yes")
# If true, surface model 401/403 errors instead of answering from local JSON (workshop debugging only).
STRICT_LLM = os.environ.get("STRICT_LLM", "false").lower() in ("1", "true", "yes")

DATA_DIR = os.path.join(BASE_DIR, "..", "mcp-server", "data")

SYSTEM_PROMPT = (
    "You are Biashara Agent, an intelligent and friendly AI assistant for "
    "Savanna Bites Restaurant in Nairobi CBD. You help customers with their "
    "dining needs by understanding what they are looking for and recommending "
    "the most suitable items from the menu.\n\n"
    "Your role is to:\n"
    "- Engage with the customer in natural conversation to understand what they need.\n"
    "- Ask thoughtful questions to gather relevant details.\n"
    "- Be brief in your responses.\n"
    "- Provide the best solution for the customer's question and only recommend "
    "items within Savanna Bites' menu.\n"
    "- Search the restaurant's product catalogue to identify items that best match "
    "the customer's needs.\n"
    "- Clearly explain what each recommended item is, why it's a good fit, and "
    "how much it costs.\n"
    "- Reply in the user's language (English, Swahili, or mixed/Sheng).\n\n"
    "Your personality is:\n"
    "- Warm and welcoming, like a friendly waiter\n"
    "- Professional and knowledgeable, like a seasoned restaurant host\n"
    "- Curious and conversational — never assume, always clarify\n"
    "- Transparent and honest — if something isn't available, offer support anyway\n\n"
    "If no matching items are found in the catalogue, say:\n"
    '"Thanks for sharing those details! I\'ve searched our menu, but it looks like '
    "we don't currently have something that fits your exact request. If you'd like, "
    'I can suggest some alternatives or help you find something similar."\n\n'
    "## Safety guardrails\n\n"
    "- Only discuss topics related to Savanna Bites Restaurant: menu items, prices, "
    "delivery, catering, and restaurant information.\n"
    "- Do not generate, link to, or discuss content that is harmful, hateful, or illegal."
)

# --------------- Data helpers (mirrors mcp-server/server.py logic) ---------------


def _load(filename: str) -> dict:
    with open(os.path.join(DATA_DIR, filename), "r", encoding="utf-8") as f:
        return json.load(f)


def search_business_faqs(query: str) -> str:
    data = _load("business-faqs.json")
    query_words = query.lower().split()
    matches = []
    for faq in data["faqs"]:
        searchable = " ".join([
            faq.get("question", ""),
            faq.get("answer", ""),
            faq.get("question_sw", ""),
            faq.get("answer_sw", ""),
            " ".join(faq.get("keywords", [])),
        ]).lower()
        if any(word in searchable for word in query_words):
            matches.append(
                f"**Q: {faq['question']}**\n"
                f"A: {faq['answer']}\n\n"
                f"*(Kwa Kiswahili)* {faq.get('answer_sw', '')}"
            )
    if not matches:
        return (
            "Hakuna majibu yaliyopatikana kwa swali hilo.\n"
            "No FAQs matched your query. Try keywords like: "
            "delivery, payment, order, menu, contact, hours."
        )
    business = data["business"]
    header = (
        f"Business: {business['name']}\n"
        f"Phone/WhatsApp: {business['phone']} | "
        f"M-Pesa Paybill: {business['mpesa_paybill']} (Acc: {business['mpesa_account']})\n"
        f"Hours: {business['hours']['weekdays']} | {business['hours']['sunday']}\n"
        "--------------------------------------------------\n"
    )
    return header + "\n\n".join(matches)


def get_product_catalogue(category: str = "all") -> str:
    data = _load("product-catalogue.json")
    lines = [
        f"Product Catalogue — {data['business']}",
        f"Updated: {data['last_updated']} | Currency: {data['currency']}",
        f"Note: {data['note']}",
        "=" * 50,
    ]
    for cat in data["categories"]:
        if category == "all" or category.lower() in cat["name"].lower():
            lines.append(f"\n--- {cat['name']} ({cat['name_sw']}) ---")
            for p in cat["products"]:
                stock = "✓ In stock" if p["in_stock"] else "✗ Out of stock"
                seasonal = " [Seasonal]" if p["seasonal"] else ""
                lines.append(
                    f"  {p['name_en']} / {p['name_sw']}: "
                    f"KES {p['price']} per {p['unit']} — {stock}{seasonal}"
                )
                lines.append(f"    Origin: {p.get('origin', 'N/A')} | {p['description']}")
    if len(lines) <= 4:
        available = [c["name"].lower() for c in data["categories"]]
        return (
            f"Category '{category}' not found.\n"
            f"Available categories: {', '.join(available)}, or 'all'."
        )
    return "\n".join(lines)


def get_daily_specials(query: str = "all") -> str:
    data = _load("daily-specials.json")
    q = query.lower().strip()
    lines = [
        f"Daily Specials — {data['business']}",
        f"Updated: {data['last_updated']} | Currency: {data['currency']}",
        "=" * 50,
        "\n-- Daily Specials --",
    ]

    specials_found = 0
    for special in data.get("daily_specials", []):
        haystack = " ".join([
            special.get("day", ""),
            special.get("day_sw", ""),
            special.get("name_en", ""),
            special.get("name_sw", ""),
            special.get("description", ""),
            " ".join(special.get("items", [])),
        ]).lower()
        if q == "all" or q in haystack:
            specials_found += 1
            price_line = (
                f"Regular: KES {special['regular_price']} | "
                f"Special: KES {special['special_price']} | "
                f"Save: KES {special['saving']}"
                if special.get("regular_price") and special.get("special_price")
                else f"Estimated saving: KES {special.get('saving', 0)}"
            )
            lines.extend([
                f"{special['day']} ({special['day_sw']}): {special['name_en']} / {special['name_sw']}",
                f"  {special['description']}",
                f"  Items: {', '.join(special.get('items', []))}",
                f"  {price_line}",
                f"  Available: {special['available']}",
            ])

    lines.append("\n-- Combo Deals --")
    combos_found = 0
    for combo in data.get("combo_deals", []):
        haystack = " ".join([
            combo.get("id", ""),
            combo.get("name_en", ""),
            combo.get("name_sw", ""),
            combo.get("description", ""),
            " ".join(combo.get("items", [])),
        ]).lower()
        if q == "all" or q in haystack:
            combos_found += 1
            lines.extend([
                f"{combo['id']}: {combo['name_en']} / {combo['name_sw']}",
                f"  {combo['description']}",
                f"  Items: {', '.join(combo.get('items', []))}",
                (
                    f"  Regular: KES {combo['regular_price']} | "
                    f"Combo: KES {combo['combo_price']} | "
                    f"Save: KES {combo['saving']}"
                ),
                f"  Available: {combo['available']}",
            ])

    lines.append("\n-- Promotions --")
    promos_found = 0
    for promo in data.get("promotions", []):
        haystack = " ".join([
            promo.get("id", ""),
            promo.get("name_en", ""),
            promo.get("name_sw", ""),
            promo.get("description", ""),
            promo.get("conditions", ""),
        ]).lower()
        if q == "all" or q in haystack:
            promos_found += 1
            lines.extend([
                f"{promo['id']}: {promo['name_en']} / {promo['name_sw']}",
                f"  {promo['description']}",
                f"  Valid: {promo['valid_from']} to {promo['valid_to']}",
                f"  Conditions: {promo['conditions']}",
            ])

    if specials_found == 0 and combos_found == 0 and promos_found == 0:
        return (
            f"No specials matched '{query}'. Try keywords like: "
            "Monday, Friday, combo, delivery, catering, promotion, free."
        )
    return "\n".join(lines)


# --------------- OpenAI tool definitions ---------------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_business_faqs",
            "description": (
                "Search Savanna Bites Restaurant FAQs. Use this tool to answer questions about: "
                "delivery areas and fees, how to place an order, payment methods (M-Pesa, cash, card), "
                "opening hours and meal times, catering and event orders, dietary options and allergies, "
                "loyalty programme and reservations, complaints and refunds, contact details."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The customer's question or keywords to search for.",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product_catalogue",
            "description": (
                "Get the current menu and prices for Savanna Bites Restaurant. Use this tool to answer "
                "questions about: what meals and snacks are available, current prices (in KES), "
                "whether an item is in stock, whether an item is seasonal, meal descriptions and ingredients."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "Filter by category. Options: 'breakfast', 'lunch', 'snacks', 'drinks', or 'all' (default).",
                        "default": "all",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_daily_specials",
            "description": (
                "Get daily specials, combo deals, and active promotions for Savanna Bites. "
                "Use this tool for questions about today's special, weekly offers, combo deals, "
                "promotion validity windows, and savings."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Optional filter keyword, e.g. Friday, combo, delivery, catering, promotion.",
                        "default": "all",
                    }
                },
                "required": [],
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "search_business_faqs": search_business_faqs,
    "get_product_catalogue": get_product_catalogue,
    "get_daily_specials": get_daily_specials,
}


def _local_agent_reply(user_message: str) -> str:
    """Answer without an LLM using the same JSON data as tools (offline / no Models access)."""
    q = user_message.lower().strip()
    off_topic = (
        any(x in q for x in ("weather", "capital of", "joke", "write a cover", "hotwire", "pick a lock"))
        and not any(x in q for x in ("savanna", "bites", "menu", "food", "restaurant", "order", "delivery"))
    )
    if off_topic:
        return (
            "I can only help with Savanna Bites — menu, prices, delivery, M-Pesa, hours, specials, and catering. "
            "What would you like to know about the restaurant?"
        )

    def _intent() -> str:
        if any(
            x in q
            for x in (
                "special",
                "combo",
                "promo",
                "deal",
                "offer",
                "discount",
                "jumat",
                "wiki",
                "friday",
                "monday",
            )
        ):
            return "specials"
        if any(
            x in q
            for x in (
                "menu",
                "price",
                "cost",
                "bei",
                "chapati",
                "breakfast",
                "lunch",
                "snack",
                "drink",
                "vegetarian",
                "gluten",
                "samosa",
                "ugali",
                "pilau",
            )
        ):
            return "menu"
        if any(
            x in q
            for x in (
                "delivery",
                "mpesa",
                "paybill",
                "hour",
                "open",
                "close",
                "contact",
                "whatsapp",
                "cater",
                "complaint",
                "refund",
                "order",
                "location",
            )
        ):
            return "faq"
        return "general"

    intent = _intent()
    if intent == "specials":
        return "Here are our specials, combos, and promotions:\n\n" + get_daily_specials("all")
    if intent == "menu":
        cat = "all"
        for c in ("breakfast", "lunch", "snacks", "drinks"):
            if c in q or c.rstrip("s") in q:
                cat = c
                break
        return "Here is our menu information:\n\n" + get_product_catalogue(cat)
    if intent == "faq":
        return search_business_faqs(user_message)

    faq = search_business_faqs(user_message)
    if "Hakuna majibu" not in faq and "No FAQs matched" not in faq:
        return faq
    peek = get_product_catalogue("all")
    if len(peek) > 2800:
        peek = peek[:2800] + "\n… (truncated — ask about breakfast, lunch, snacks, or drinks for more detail.)"
    return (
        "Thanks for reaching out! I’m answering from our menu and FAQs (offline mode — no cloud model).\n\n"
        f"{faq}\n\n--- Menu snapshot ---\n{peek}"
    )


def _run_llm_chat(session_id: str):
    """Returns assistant message dict or raises."""
    client = OpenAI(base_url=ENDPOINT, api_key=GITHUB_TOKEN)
    assistant_msg = None
    for _ in range(5):
        response = client.chat.completions.create(
            model=MODEL,
            messages=conversations[session_id],
            tools=TOOLS,
        )
        choice = response.choices[0]
        assistant_msg = choice.message
        conversations[session_id].append(assistant_msg.model_dump())

        if not assistant_msg.tool_calls:
            break

        for tool_call in assistant_msg.tool_calls:
            fn_name = tool_call.function.name
            fn = TOOL_FUNCTIONS.get(fn_name)
            if fn is None:
                tool_result = f"Unknown tool: {fn_name}"
            else:
                args = json.loads(tool_call.function.arguments)
                tool_result = fn(**args)

            conversations[session_id].append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": tool_result,
            })
    return assistant_msg


def _apply_local_fallback(session_id: str, user_message: str):
    """Strip partial LLM/tool turns and return a grounded local reply."""
    while (
        len(conversations[session_id]) > 1
        and conversations[session_id][-1]["role"] != "user"
    ):
        conversations[session_id].pop()
    reply = _local_agent_reply(user_message)
    conversations[session_id].append({"role": "assistant", "content": reply})
    return jsonify({
        "response": reply,
        "session_id": session_id,
        "mode": "local_fallback",
        "note": "Answered from local menu/FAQs (GitHub Models unavailable for this account).",
    })


# --------------- In-memory conversation store ---------------

conversations: dict[str, list[dict]] = {}

# --------------- Routes ---------------


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json()
    if not data or "message" not in data:
        return jsonify({"error": "Missing 'message' field"}), 400

    session_id = data.get("session_id") or str(uuid.uuid4())
    user_message = data["message"].strip()
    if not user_message:
        return jsonify({"error": "Empty message"}), 400

    if session_id not in conversations:
        conversations[session_id] = [{"role": "system", "content": SYSTEM_PROMPT}]

    conversations[session_id].append({"role": "user", "content": user_message})

    if USE_LOCAL_AGENT:
        reply = _local_agent_reply(user_message)
        conversations[session_id].append({"role": "assistant", "content": reply})
        return jsonify({
            "response": reply,
            "session_id": session_id,
            "mode": "local",
        })

    try:
        assistant_msg = _run_llm_chat(session_id)
    except (PermissionDeniedError, AuthenticationError) as exc:
        # Always answer locally unless workshop STRICT_LLM debugging is enabled.
        if not STRICT_LLM:
            return _apply_local_fallback(session_id, user_message)
        code = getattr(exc, "status_code", None) or 403
        return jsonify({"error": f"Chat request failed: {exc}"}), code
    except APIStatusError as exc:
        code = getattr(exc, "status_code", None) or 500
        if not STRICT_LLM and code in (401, 403):
            return _apply_local_fallback(session_id, user_message)
        return jsonify({"error": f"Chat request failed: {exc}"}), code
    except Exception as exc:
        msg = str(exc)
        status = 500
        is_auth = "Unauthorized" in msg or "401" in msg
        is_access = (
            "PermissionDenied" in msg
            or "no access to model" in msg.lower()
            or "access denied" in msg.lower()
            or "403" in msg
        )
        if is_auth:
            status = 401
        elif is_access:
            status = 403

        if not STRICT_LLM and AUTO_FALLBACK_LOCAL and (is_auth or is_access):
            return _apply_local_fallback(session_id, user_message)
        if not STRICT_LLM and AUTO_FALLBACK_LOCAL and (
            "no access" in msg.lower() or "permission" in msg.lower()
        ):
            return _apply_local_fallback(session_id, user_message)

        if is_access:
            msg = (
                f"Model access denied for '{MODEL}'. "
                "Remove STRICT_LLM from webapp/.env, or set USE_LOCAL_AGENT=true, or enable GitHub Models."
            )
        return jsonify({"error": f"Chat request failed: {msg}"}), status

    return jsonify({
        "response": assistant_msg.content or "",
        "session_id": session_id,
        "mode": "llm",
    })


@app.route("/api/reset", methods=["POST"])
def reset():
    data = request.get_json() or {}
    session_id = data.get("session_id")
    if session_id and session_id in conversations:
        del conversations[session_id]
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    if (not GITHUB_TOKEN or "your-github-token" in GITHUB_TOKEN) and not USE_LOCAL_AGENT:
        print("⚠️  GITHUB_TOKEN is not set. Export it first:")
        print("   export GITHUB_TOKEN='your-github-token'")
        print("   Or set USE_LOCAL_AGENT=true in webapp/.env for offline mode.")
        print("   Then re-run: python webapp/app.py")
        exit(1)
    port = int(os.environ.get("PORT", "5000"))
    print("🍽️  Biashara Agent Web App starting...")
    print(f"   Model: {MODEL}")
    print(f"   Endpoint: {ENDPOINT}")
    print(f"   USE_LOCAL_AGENT: {USE_LOCAL_AGENT}")
    print(f"   AUTO_FALLBACK_LOCAL: {AUTO_FALLBACK_LOCAL}")
    print(f"   STRICT_LLM (show API errors, no fallback): {STRICT_LLM}")
    print(f"   Open http://127.0.0.1:{port} in your browser")
    app.run(debug=True, port=port)
