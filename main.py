from ocr import extract_text_from_pdf
from ai_extractor import extract_invoice_fields
from validators import validate_invoice
from excel_writer import write_to_excel


def process_invoice(pdf_path, output_path):
    text = extract_text_from_pdf(pdf_path)

    if not text or len(text.strip()) < 50:
        raise ValueError("OCR failed or insufficient text extracted")

    data = extract_invoice_fields(text)

    status = validate_invoice(data)

    write_to_excel(data, status, output_path)

    return data, status
