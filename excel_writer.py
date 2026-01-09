import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment


def write_to_excel(data, status, output_path):
    rows = []

    for k, v in data.items():
        if k != "Confidence":
            rows.append({"Field": k, "Value": v})

    rows.append({"Field": "Validation Status", "Value": status})
    rows.append({"Field": "Overall Confidence", "Value": data.get("Overall Confidence")})

    df = pd.DataFrame(rows)

    # Write using pandas
    df.to_excel(output_path, index=False)

    # -----------------------------
    # FORCE LEFT ALIGNMENT
    # -----------------------------
    wb = load_workbook(output_path)
    ws = wb.active

    left_align = Alignment(horizontal="left")

    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = left_align

    wb.save(output_path)
