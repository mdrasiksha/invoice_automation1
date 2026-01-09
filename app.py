import os
import streamlit as st
from main import process_invoice

os.makedirs("samples", exist_ok=True)
os.makedirs("output", exist_ok=True)

st.title("GST Invoice OCR – Basic Version")

uploaded_file = st.file_uploader("Upload GST Invoice PDF (Digital)", type=["pdf"])

if uploaded_file:
    pdf_path = os.path.join("samples", uploaded_file.name)

    with open(pdf_path, "wb") as f:
        f.write(uploaded_file.getbuffer())

    base_name = os.path.splitext(uploaded_file.name)[0]
    output_file = os.path.join("output", base_name + ".xlsx")

    try:
        data, status = process_invoice(pdf_path, output_file)

        st.success(f"Processed successfully : {status}")

        with open(output_file, "rb") as f:
            st.download_button(
                label="Download Excel",
                data=f,
                file_name=base_name + ".xlsx",
            )

    except Exception as e:
        st.error("Failed to process invoice. Please upload a clear digital GST invoice.")
        st.exception(e)
