import re



def normalize_text(text: str) -> str:
    text = text.upper()
    text = re.sub(r"(₹|INR|RS\.?)", "", text)
    text = text.replace(",", "")
    text = text.replace("\r", "\n")
    text = re.sub(r"[^\x00-\x7F]+", " ", text)
    text = re.sub(r"\n+", "\n", text)
    return text.strip()

def is_address_number(num_str, text):
    """
    Blocks PIN codes, area codes, and address numbers.
    """
    # Common Indian PIN code pattern
    if re.fullmatch(r"\d{6}", num_str):
        return True

    # If number is near address keywords, block it
    address_keywords = ["PIN", "CODE", "HARYANA", "KARNATAKA", "TAMIL", "NADU", "DELHI", "MUMBAI", "BENGALURU", "BANGALORE"]
    for word in address_keywords:
        if word in text:
            return True

    return False



def extract_invoice_fields(text: str) -> dict:
    text = normalize_text(text)
    print("\n================ DEBUG TEXT START ================\n")
    print(text)
    print("\n================ DEBUG TEXT END ================\n")

    data = {
        "Invoice Number": None,
        "Invoice Date": None,
        "GST Number": None,
        "Taxable Amount": None,
        "Sub Total": None,
        "CGST Amount": 0.0,
        "SGST Amount": 0.0,
        "IGST Amount": 0.0,
        "Final Amount": None,
        "Is GST Invoice": False,
        "Confidence": {},
    }

    lines = text.split("\n")
    final = None  # single source of truth

    # =========================================================
    # GST NUMBER
    # =========================================================
    gst = re.search(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b", text)
    if gst:
        data["GST Number"] = gst.group()
        data["Is GST Invoice"] = True
        data["Confidence"]["GST Number"] = 0.95

    # =========================================================
    # INVOICE NUMBER
    # =========================================================
    inv = re.search(r"(INVOICE|INV)\s*NO\.?\s*[:\-]?\s*([A-Z0-9\-\/]{6,})", text)
    if inv:
        data["Invoice Number"] = inv.group(2)
        data["Confidence"]["Invoice Number"] = 0.95
    else:
        loose_inv = re.search(r"\b([A-Z]{2,5}-[A-Z0-9\-\/]{4,})\b", text)
        if loose_inv:
            data["Invoice Number"] = loose_inv.group(1)
            data["Confidence"]["Invoice Number"] = 0.8

    # =========================================================
    # INVOICE DATE – SAFE, NO GARBAGE
    # =========================================================
    date_patterns = [
        r"\b\d{1,2}[./\-]\d{1,2}[./\-]\d{2,4}\b",
        r"\b\d{1,2}\s+[A-Z]{3,9}\s+\d{2,4}\b",
        r"\b\d{1,2}-[A-Z]{3}-\d{2,4}\b",
        r"\b[A-Z]{3,9}\s+\d{1,2},?\s+\d{2,4}\b",
    ]

    found_date = None
    for i, line in enumerate(lines):
        if "TOTAL" in line or "%" in line:
            continue
        for pat in date_patterns:
            m = re.search(pat, line)
            if m:
                found_date = m.group()
                break
        if found_date:
            break

        if ("DATED" in line or "DT." in line) and i + 1 < len(lines):
            for pat in date_patterns:
                m = re.search(pat, lines[i + 1])
                if m:
                    found_date = m.group()
                    break
        if found_date:
            break

    if found_date:
        data["Invoice Date"] = found_date
        data["Confidence"]["Invoice Date"] = 0.95

    # =========================================================
    # TAXABLE / SUBTOTAL – KEYWORD
    # =========================================================
    subtotal = re.search(
        r"(SUBTOTAL|SUB TOTAL|TAXABLE VALUE|TAXABLE AMOUNT|BASIC AMOUNT)[^\d]{0,40}(\d+(\.\d{1,2})?)",
        text,
    )
    if subtotal:
        val = float(subtotal.group(2))
        data["Taxable Amount"] = val
        data["Sub Total"] = val
        data["Confidence"]["Taxable Amount"] = 0.95

    # =========================================================
    # TAXABLE – LINE ITEM (SaaS / KREDENT / TABLE)
    # =========================================================
    if not data["Taxable Amount"]:
        li = re.search(r"\b\d+\s+.+?\s+(\d+(\.\d{1,2})?)\s+\d{6}\b", text)
        if li:
            val = float(li.group(1))
            data["Taxable Amount"] = val
            data["Sub Total"] = val
            data["Confidence"]["Taxable Amount"] = 0.9

    # =========================================================
    # =========================================================
    # TAXABLE – OCR MERGED FIX (338.14998439)
    # =========================================================
    if not data["Taxable Amount"]:
        merged = re.search(r"\b(\d+\.\d{2})(\d{6})\b", text)
        if merged:
            val = float(merged.group(1))
            data["Taxable Amount"] = val
            data["Sub Total"] = val
            data["Confidence"]["Taxable Amount"] = 0.95

    # =========================================================
    # FINAL GUARANTEED TAXABLE FIX (INDUSTRIAL / ELECTRICAL INVOICES)
    # CRITICAL: DO NOT MOVE, DO NOT MODIFY
    # Only triggers if Taxable Amount is still missing
    # =========================================================
    if data["Taxable Amount"] is None:
        industrial_candidates = []

        for line in lines:
            # Stop at GRAND TOTAL – never read footer
            if "GRAND TOTAL" in line:
                break

            # Skip tax, total, percentage lines
            if any(k in line for k in ["CGST", "SGST", "IGST", "TOTAL", "%"]):
                continue

            # Capture large numbers (real business values)
            nums = re.findall(r"\b\d{4,}\.\d{1,2}\b|\b\d{4,}\b", line)
            for n in nums:
                try:
                    val = float(n)
                    industrial_candidates.append(val)
                except:
                    pass

        if industrial_candidates:
            # Business rule: taxable is always the largest amount before tax
            taxable_val = max(industrial_candidates)

            # Hard safety: must be realistic business amount
            if taxable_val > 1000:
                data["Taxable Amount"] = taxable_val
                data["Sub Total"] = taxable_val
                data["Confidence"]["Taxable Amount"] = 0.95

    # =========================================================
    # FINAL GUARANTEED TAXABLE FIX (DO NOT MOVE – DO NOT MODIFY)
    # =========================================================
    if data["Taxable Amount"] is None:
        strong_candidates = []

        for line in lines:
            if any(x in line for x in ["CGST", "SGST", "IGST", "TOTAL", "GRAND", "%"]):
                continue

            nums = re.findall(r"(\d{4,}\.\d{1,2})", line)
            for n in nums:
                strong_candidates.append(float(n))

        if strong_candidates:
            taxable_val = max(strong_candidates)

            if taxable_val > 1000:
                data["Taxable Amount"] = taxable_val
                data["Sub Total"] = taxable_val
                data["Confidence"]["Taxable Amount"] = 0.95
    # =========================================================
    # FINAL INDUSTRIAL / ELECTRICAL TAXABLE FIX (NON-DESTRUCTIVE)
    # Handles cases like:
    # 8000.00
    # 720.00
    # 720.00
    # 9440GRAND TOTAL
    # =========================================================
    if data["Taxable Amount"] is None:
        industrial_values = []

        for line in lines:
            # Stop scanning once GRAND TOTAL appears
            if "GRAND TOTAL" in line:
                break

            # Skip tax percentage lines
            if any(x in line for x in ["CGST", "SGST", "IGST", "%"]):
                continue

            # Capture all big decimal numbers
            nums = re.findall(r"\b\d{4,}\.\d{1,2}\b", line)
            for n in nums:
                try:
                    industrial_values.append(float(n))
                except:
                    pass

        if industrial_values:
            taxable_val = max(industrial_values)

            # Safety guard: taxable should be smaller than final amount (if final exists)
            if not data["Final Amount"] or taxable_val < data["Final Amount"]:
                data["Taxable Amount"] = taxable_val
                data["Sub Total"] = taxable_val
                data["Confidence"]["Taxable Amount"] = 0.95

    # GST SPLIT – WITH %
    # =========================================================
    percent_tax = re.findall(r"\b(CGST|SGST|IGST)\b\s*@?\s*\d+(\.\d+)?%\s+(\d+(\.\d{1,2})?)", text)
    for tax, _, amt, _ in percent_tax:
        data[f"{tax} Amount"] = float(amt)
        data["Confidence"][f"{tax} Amount"] = 0.95

    # =========================================================
    # GST SPLIT – AMOUNT ONLY
    # =========================================================
    simple_tax = re.findall(r"\b(CGST|SGST|IGST)\b(?![^\n]*%)\s*[^\d]{0,10}(\d+(\.\d{1,2})?)", text)
    for tax, amt, _ in simple_tax:
        key = f"{tax} Amount"
        if data[key] == 0:
            data[key] = float(amt)
            data["Confidence"][key] = 0.9


    # =========================================================
    # SAFETY: PREVENT TAX % FROM BECOMING TAXABLE (WITHOUT KILLING REAL VALUES)
    # =========================================================
    if data["Taxable Amount"] is not None:
        # Only block if it's clearly a tax RATE, not a real amount
        if data["Taxable Amount"] <= 100 and re.search(r"\b(CGST|SGST|IGST)\b", text):
            data["Taxable Amount"] = None
            data["Sub Total"] = None
            data["Confidence"].pop("Taxable Amount", None)

    # =========================================================
    # FINAL AMOUNT – OCR MERGED NUMBER + GRAND TOTAL FIX
    # Handles: 955328GRAND TOTAL
    # =========================================================
    if not data["Final Amount"]:
        merged_total = re.search(
            r"\b(\d{3,}\.\d{1,2}|\d{3,})\s*GRAND\s*TOTAL\b",
            text
        )
        if merged_total:
            data["Final Amount"] = float(merged_total.group(1))
            data["Confidence"]["Final Amount"] = 0.95

    # =========================================================
    # ADD-ON: FINAL AMOUNT OCR MERGE FIX
    # Handles: 955328GRAND TOTAL
    # =========================================================
    if data["Final Amount"] is None:
        merged_total = re.search(
            r"\b(\d{3,}\.\d{1,2}|\d{3,})\s*GRAND\s*TOTAL\b",
            text
        )
        if merged_total:
            data["Final Amount"] = float(merged_total.group(1))
            data["Confidence"]["Final Amount"] = 0.95

    # FINAL AMOUNT – STRICT TOTAL LINES
    # =========================================================
    for line in lines:
        if re.search(r"\b(GRAND TOTAL|TOTAL AMOUNT|TOTAL INVOICE VALUE|AMOUNT PAYABLE|NET PAYABLE|BALANCE AMOUNT|TOTAL)\b", line):
            nums = re.findall(r"\b\d+\.\d{1,2}\b|\b\d+\b", line)
            if nums:
                final = nums[-1]
                break

    # =========================================================
    # MMT / TRAVEL FIX – GRAND TOTAL ON NEXT LINE (SAFE)
    # =========================================================
    if not final:
        for i, line in enumerate(lines):
            if "GRAND TOTAL" in line:
                nums = re.findall(r"\b\d+\.\d{1,2}\b|\b\d+\b", line)
                if nums:
                    final = nums[-1]
                    break
                elif i + 1 < len(lines):
                    next_nums = re.findall(r"\b\d+\.\d{1,2}\b|\b\d+\b", lines[i + 1])
                    if next_nums:
                        final = next_nums[-1]
                        break

    # =========================================================
    # FALLBACK – LAST LARGE NUMBER (NO PIN CODES)
    # =========================================================
    if not final:
        candidates = re.findall(r"\b\d{3,}\.\d{1,2}\b|\b\d{3,}\b", text)

        clean_candidates = []
        for c in candidates:
            if not is_address_number(c, text):
                clean_candidates.append(c)

        if clean_candidates:
            final = clean_candidates[-1]

    # =========================================================
    # ASSIGN FINAL SAFELY
    # =========================================================
    if final:
        try:
            data["Final Amount"] = float(final)
            data["Confidence"]["Final Amount"] = 0.95
        except:
            pass

    # =========================================================
    # OCR CONCAT GUARD (87338.14 KILLER)
    # =========================================================
    if data["Final Amount"] and data["Taxable Amount"]:
        if data["Final Amount"] > data["Taxable Amount"] * 5:
            for line in lines:
                if "TOTAL" in line:
                    nums = re.findall(r"\b\d+\.\d{1,2}\b|\b\d+\b", line)
                    if nums:
                        data["Final Amount"] = float(nums[-1])
                        break

    # =========================================================
    # COMPUTED FALLBACK (ACT / UTILITY)
    # =========================================================
    if (not data["Final Amount"] or data["Final Amount"] == 0) and data["Taxable Amount"]:
        computed = data["Taxable Amount"] + data["CGST Amount"] + data["SGST Amount"] + data["IGST Amount"]
        if computed > data["Taxable Amount"]:
            data["Final Amount"] = round(computed, 2)
            data["Confidence"]["Final Amount"] = 0.95

    # =========================================================
    # GST FLAG
    # =========================================================
    data["Is GST Invoice"] = bool(
        data["GST Number"] or data["CGST Amount"] or data["SGST Amount"] or data["IGST Amount"]
    )

    # =========================================================
    # OVERALL CONFIDENCE
    # =========================================================
    if data["Confidence"]:
        data["Overall Confidence"] = round(sum(data["Confidence"].values()) / len(data["Confidence"]) * 100, 2)
    else:
        data["Overall Confidence"] = 0

    return data
