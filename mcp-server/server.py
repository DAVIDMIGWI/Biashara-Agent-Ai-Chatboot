"""
Savanna Bites Restaurant — Biashara Agent MCP Data Server
=======================================================
A FastMCP server that exposes business data for the Biashara Agent AI agent.
Participants: you do NOT need to edit this file during the workshop.
Just run it, then configure your AI Toolkit agent to use it.

Supports two transport modes:
  stdio: python mcp-server/server.py --stdio   (used by AI Toolkit Agent Builder)
  http:  python mcp-server/server.py            (runs at http://127.0.0.1:8000/mcp)
"""

import argparse
import asyncio
import json
import os
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

# ------------------------------------------------------------------
# Server initialisation
# ------------------------------------------------------------------
mcp = FastMCP("Biashara Agent Data Server")

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


def _load(filename: str) -> dict:
    """Load a JSON data file from the data directory."""
    with open(os.path.join(DATA_DIR, filename), "r", encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------
# Tool 1 — Business FAQs
# ------------------------------------------------------------------
@mcp.tool()
def search_business_faqs(
    query: Annotated[str, Field(description="The customer's question or keywords to search for.")],
) -> str:
    """Search Savanna Bites Restaurant FAQs.

    Use this tool to answer questions about:
    - Delivery areas and fees
    - How to place an order (walk-in, WhatsApp, delivery apps)
    - Payment methods (M-Pesa, cash, card)
    - Opening hours and meal times
    - Catering and event orders
    - Dietary options and allergies
    - Loyalty programme and reservations
    - Complaints and refunds
    - Contact details
    """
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


# ------------------------------------------------------------------
# Tool 2 — Product Catalogue
# ------------------------------------------------------------------
@mcp.tool()
def get_product_catalogue(
    category: Annotated[str, Field(
        description="Filter by category. Options: 'breakfast', 'lunch', 'snacks', 'drinks', or 'all' (default)."
    )] = "all",
) -> str:
    """Get the current menu and prices for Savanna Bites Restaurant.

    Use this tool to answer questions about:
    - What meals and snacks are available
    - Current prices (in KES)
    - Whether an item is in stock
    - Whether an item is seasonal
    - Meal descriptions and ingredients
    """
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


# ------------------------------------------------------------------
# Tool 3 - Daily Specials and Promotions
# ------------------------------------------------------------------
@mcp.tool()
def get_daily_specials(
    query: Annotated[str, Field(
        description="Optional filter keyword, e.g. day name, combo, promotion, delivery, catering."
    )] = "all",
) -> str:
    """Get daily specials, combo deals, and active promotions for Savanna Bites.

    Use this tool to answer questions about:
    - Today's or weekly specials
    - Combo deals and savings
    - Current promotions and their validity windows
    """
    data = _load("daily-specials.json")
    q = query.lower().strip()
    lines = [
        f"Daily Specials - {data['business']}",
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


# ------------------------------------------------------------------
# Entry point
# ------------------------------------------------------------------
def main() -> None:
    """Main entry point for the MCP server."""
    parser = argparse.ArgumentParser(description="Biashara Agent MCP Data Server")
    parser.add_argument(
        "--stdio",
        action="store_true",
        help="Run server in stdio mode (used by AI Toolkit Agent Builder)",
    )
    args = parser.parse_args()

    if args.stdio:
        print("Starting Biashara Agent MCP Data Server (stdio)...")
        print("Tools available: search_business_faqs, get_product_catalogue, get_daily_specials")
        mcp.run()
    else:
        print("Starting Biashara Agent MCP Data Server (HTTP)...")
        print(f"📡 MCP endpoint available at: http://127.0.0.1:8000/mcp")
        print("Tools available: search_business_faqs, get_product_catalogue, get_daily_specials")
        asyncio.run(mcp.run_streamable_http_async())


if __name__ == "__main__":
    main()
