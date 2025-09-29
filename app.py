import json
import re
from io import BytesIO
from typing import Dict, List, Tuple

import requests
from bs4 import BeautifulSoup
from flask import Flask, flash, redirect, render_template, request, send_file, url_for
from fpdf import FPDF

app = Flask(__name__)
app.secret_key = "change-me"


def fetch_page(url: str) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
            " AppleWebKit/537.36 (KHTML, like Gecko)"
            " Chrome/118.0 Safari/537.36"
        )
    }
    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()
    return response.text


def parse_json_ld(soup: BeautifulSoup) -> Dict[str, str]:
    data: Dict[str, str] = {}
    scripts = soup.find_all("script", type="application/ld+json")
    for script in scripts:
        try:
            payload = json.loads(script.string or "{}")
        except json.JSONDecodeError:
            continue

        entries: List[Dict[str, str]]
        if isinstance(payload, list):
            entries = payload
        else:
            entries = [payload]

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            entry_type = entry.get("@type")
            if entry_type in {"Product", "Offer"}:
                data.setdefault("title", entry.get("name", ""))
                data.setdefault("price", entry.get("price", ""))
                data.setdefault("currency", entry.get("priceCurrency", ""))
                if "description" in entry:
                    data.setdefault("description", entry.get("description", ""))
                offers = entry.get("offers")
                if isinstance(offers, dict):
                    data.setdefault("price", offers.get("price", ""))
                    data.setdefault("currency", offers.get("priceCurrency", ""))
                seller = entry.get("seller")
                if isinstance(seller, dict):
                    data.setdefault("seller", seller.get("name", ""))
            if entry_type == "Organization":
                data.setdefault("seller", entry.get("name", ""))
            if entry_type == "Place":
                address = entry.get("address")
                if isinstance(address, dict):
                    locality = address.get("addressLocality", "")
                    country = address.get("addressCountry", "")
                    data.setdefault("location", ", ".join(filter(None, [locality, country])))
    return data


def extract_specs_from_table(table) -> List[Tuple[str, str]]:
    specs: List[Tuple[str, str]] = []
    for row in table.find_all("tr"):
        cells = row.find_all(["th", "td"])
        if len(cells) >= 2:
            key = cells[0].get_text(strip=True)
            value = cells[1].get_text(" ", strip=True)
            if key and value:
                specs.append((key, value))
    return specs


def extract_specs(soup: BeautifulSoup) -> List[Tuple[str, str]]:
    specs: List[Tuple[str, str]] = []

    # Check for definition lists
    for definition_list in soup.find_all("dl"):
        terms = definition_list.find_all("dt")
        descriptions = definition_list.find_all("dd")
        if terms and descriptions and len(terms) == len(descriptions):
            for term, description in zip(terms, descriptions):
                key = term.get_text(strip=True)
                value = description.get_text(" ", strip=True)
                if key and value:
                    specs.append((key, value))

    # Fallback to tables
    for table in soup.find_all("table"):
        specs.extend(extract_specs_from_table(table))

    # Deduplicate while preserving order
    seen = set()
    unique_specs: List[Tuple[str, str]] = []
    for key, value in specs:
        normalized = key.lower()
        if (normalized, value) not in seen:
            seen.add((normalized, value))
            unique_specs.append((key, value))

    return unique_specs[:30]


def parse_page(html: str) -> Dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    data = parse_json_ld(soup)

    if not data.get("title"):
        heading = soup.find(["h1", "h2"], class_=re.compile(r"title", re.I))
        if not heading:
            heading = soup.find(["h1", "h2"])
        if heading:
            data["title"] = heading.get_text(strip=True)

    if not data.get("price"):
        price_element = soup.find(class_=re.compile("price", re.I))
        if price_element:
            data["price"] = price_element.get_text(" ", strip=True)

    if not data.get("location"):
        location_element = soup.find(class_=re.compile("location", re.I))
        if location_element:
            data["location"] = location_element.get_text(" ", strip=True)

    if not data.get("seller"):
        seller_element = soup.find(class_=re.compile("seller|dealer|company", re.I))
        if seller_element:
            data["seller"] = seller_element.get_text(" ", strip=True)

    if not data.get("description"):
        description_element = soup.find("div", class_=re.compile("description", re.I))
        if description_element:
            data["description"] = description_element.get_text(" ", strip=True)

    specs = extract_specs(soup)
    data["specs"] = specs

    return data


def build_pdf(data: Dict[str, str]) -> BytesIO:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 10, data.get("title", "Scheda prodotto"))
    pdf.ln(4)

    pdf.set_font("Helvetica", size=12)
    meta_fields = [
        ("Prezzo", format_price(data)),
        ("Località", data.get("location", "")),
        ("Venditore", data.get("seller", "")),
    ]

    for label, value in meta_fields:
        if value:
            pdf.set_font("Helvetica", "B", 12)
            pdf.cell(40, 8, f"{label}:")
            pdf.set_font("Helvetica", size=12)
            pdf.multi_cell(0, 8, value)

    description = data.get("description")
    if description:
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        pdf.multi_cell(0, 8, "Descrizione")
        pdf.set_font("Helvetica", size=12)
        pdf.multi_cell(0, 8, description)

    specs = data.get("specs") or []
    if specs:
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        pdf.multi_cell(0, 8, "Specifiche tecniche")
        pdf.set_font("Helvetica", size=12)
        for key, value in specs:
            pdf.set_font("Helvetica", "B", 12)
            pdf.cell(60, 8, f"{key}:")
            pdf.set_font("Helvetica", size=12)
            pdf.multi_cell(0, 8, value)

    pdf_bytes = pdf.output(dest="S").encode("latin1")
    buffer = BytesIO(pdf_bytes)
    buffer.seek(0)
    return buffer


def format_price(data: Dict[str, str]) -> str:
    price = data.get("price", "").strip()
    currency = data.get("currency", "").strip()
    if price and currency and currency not in price:
        return f"{price} {currency}"
    return price


@app.route("/", methods=["GET", "POST"])
def index():
    extracted_data = None
    url = ""
    if request.method == "POST":
        url = request.form.get("url", "").strip()
        if not url:
            flash("Inserisci un URL valido.")
        else:
            try:
                html = fetch_page(url)
                extracted_data = parse_page(html)
                if not extracted_data.get("title"):
                    flash("Impossibile leggere il titolo dell'annuncio.")
            except requests.RequestException as exc:
                flash(f"Errore durante il download della pagina: {exc}")
            except Exception as exc:  # pragma: no cover - fallback safety
                flash(f"Si è verificato un errore inatteso: {exc}")

    return render_template("index.html", data=extracted_data, url=url)


@app.route("/download", methods=["POST"])
def download():
    try:
        payload = request.form.get("payload")
        if not payload:
            flash("Dati non disponibili per il download.")
            return redirect(url_for("index"))
        data = json.loads(payload)
    except json.JSONDecodeError:
        flash("Formato dati non valido.")
        return redirect(url_for("index"))

    buffer = build_pdf(data)
    filename = re.sub(r"[^\w\d-]", "_", data.get("title", "scheda_prodotti")) or "scheda_prodotti"
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"{filename}.pdf",
        mimetype="application/pdf",
    )


if __name__ == "__main__":
    app.run(debug=True)
