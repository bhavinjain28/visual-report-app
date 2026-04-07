import streamlit as st
import tempfile
import os

from processor import extract
from analyzer import analyze
from gemini_gen import generate_visuals
from database import init_db, save_report, get_all_reports, get_report
from report_builder import build_pdf

st.set_page_config(page_title="Visual Report Generator", layout="wide")

init_db()

st.title("📊 AI Visual Report Generator")

uploaded_file = st.file_uploader("Upload a file", type=["pdf", "txt", "csv", "jpg", "png"])

if uploaded_file:
    ext = uploaded_file.name.split('.')[-1]

    with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as tmp:
        tmp.write(uploaded_file.read())
        tmp_path = tmp.name

    st.info("Processing file...")

    extracted = extract(tmp_path)

    if extracted.get('error'):
        st.error(extracted['error'])
    else:
        analysis = analyze(extracted, uploaded_file.name)

        if 'error' in analysis:
            st.error(analysis['error'])
        else:
            report_id = save_report(
                filename=uploaded_file.name,
                file_type=ext,
                file_size=os.path.getsize(tmp_path),
                analysis=analysis,
                extraction_method=extracted.get('method', 'unknown')
            )

            st.success("Report Generated!")

            st.subheader("📊 Analysis")
            st.json(analysis)

            if st.button("Generate Visuals"):
                images = generate_visuals(get_report(report_id))
                for img in images:
                    st.image(img)

            if st.button("Download PDF"):
                pdf_bytes = build_pdf(get_report(report_id))
                st.download_button(
                    label="Download Report",
                    data=pdf_bytes,
                    file_name=f"report_{report_id}.pdf",
                    mime="application/pdf"
                )


