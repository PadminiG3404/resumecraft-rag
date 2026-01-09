"""
Streamlit UI for Resume Builder.
- Upload resume
- Index resume for RAG
- Analyze job description
- Generate role-specific bullets (with optional PDF/DOCX export)
"""
import json
import os
from typing import Optional
import io

import requests
import streamlit as st

API_BASE = os.getenv("RESUME_API_BASE", "http://localhost:8000")

st.set_page_config(page_title="RESUMECRAFT-RAG", page_icon="🧾", layout="wide")

# Initialize session collections
if "uploaded_resumes" not in st.session_state:
    st.session_state.uploaded_resumes = []
if "selected_resumes" not in st.session_state:
    st.session_state.selected_resumes = []


# ---- Helpers ----
def _post(url: str, **kwargs) -> requests.Response:
    """Wrapper for POST with basic error handling."""
    resp = requests.post(url, timeout=120, **kwargs)
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("detail")
        except Exception:
            detail = resp.text
        st.error(f"Error {resp.status_code}: {detail}")
    return resp


def _display_pdf_preview(pdf_bytes: Optional[bytes], filename: str):
    """Display PDF preview with proper streaming and rendering."""
    if not pdf_bytes or (isinstance(pdf_bytes, bytes) and len(pdf_bytes) == 0):
        st.error("PDF is empty or invalid")
        return
    
    try:
        # Display PDF using iframe with efficient streaming
        import base64
        
        # For large PDFs, stream via temporary object instead of data URI
        if isinstance(pdf_bytes, bytes):
            pdf_b64 = base64.b64encode(pdf_bytes).decode('utf-8')
        else:
            st.error("Invalid PDF content")
            return
        
        # Use iframe with optimized settings for streaming
        pdf_html = f"""
        <div style="width: 100%; height: 600px; border: 1px solid #ddd; border-radius: 4px;">
            <iframe 
                src="data:application/pdf;base64,{pdf_b64}" 
                style="width: 100%; height: 100%; border: none; border-radius: 4px;"
                title="{filename}"
            ></iframe>
        </div>
        """
        st.markdown(pdf_html, unsafe_allow_html=True)
        st.caption(f"📄 Viewing: {filename}")
    except Exception as exc:
        st.error(f"PDF preview failed: {exc}")
        st.info("💾 You can still download the PDF using the button above")


def _ensure_ids():
    if not st.session_state.get("resume_id"):
        st.warning("Upload and index a resume first.")
        return False
    if not st.session_state.get("job_id"):
        st.warning("Analyze a job description first.")
        return False
    return True


# ---- Sidebar ----
st.sidebar.header("Settings")
API_BASE = st.sidebar.text_input("API Base URL", API_BASE)
export_format = st.sidebar.selectbox(
    "Export format (optional)", ["none", "pdf", "docx"], index=0
)
template_style = st.sidebar.selectbox(
    "Template style", ["classic", "modern", "minimal"], index=0
)

st.sidebar.markdown("---")
st.sidebar.caption("Set RESUME_API_BASE env var to override default.")


# ---- Main Layout ----
st.title("RESUMECRAFT-RAG")

col1, col2 = st.columns(2)

# Upload Resume
with col1:
    st.subheader("1) Upload Resumes")
    upload_files = st.file_uploader("Upload PDF or DOCX (multiple allowed)", type=["pdf", "docx"], accept_multiple_files=True)
    if st.button("Upload All", use_container_width=True, disabled=not upload_files or len(upload_files) == 0):
        for upload_file in upload_files or []:
            files = {"file": (upload_file.name, upload_file, upload_file.type)}
            resp = _post(f"{API_BASE}/resumes/upload", files=files)
            if resp.ok:
                data = resp.json()
                rid = data["resume_id"]
                st.session_state.resume_id = rid
                if rid not in st.session_state.uploaded_resumes:
                    st.session_state.uploaded_resumes.append(rid)
                st.success(f"Uploaded: {upload_file.name} (ID: {rid})")
            else:
                st.error(f"Failed to upload {upload_file.name}")

    st.markdown("**Library**")
    if st.session_state.uploaded_resumes:
        st.write({"uploaded_resumes": st.session_state.uploaded_resumes})
    else:
        st.caption("No resumes uploaded yet.")

    # Index single resume
    if st.button("Index Selected (single)", use_container_width=True, disabled=not st.session_state.get("resume_id")):
        payload = {"resume_id": st.session_state.get("resume_id"), "force_reindex": False}
        resp = _post(f"{API_BASE}/resumes/index", json=payload)
        if resp.ok:
            data = resp.json()
            st.success(f"Indexed: {data['chunks_indexed']} chunks, {data['embeddings_indexed']} embeddings")

    # Multi-select + batch indexing
    st.markdown("---")
    st.subheader("Multi-Select for JD")
    selected = st.multiselect(
        "Select multiple resumes",
        options=st.session_state.uploaded_resumes,
        default=st.session_state.selected_resumes,
    )
    st.session_state.selected_resumes = selected
    primary = st.selectbox(
        "Primary resume (optional)",
        options=[""] + selected,
        index=0,
        help="Primary resume will be used for run trace; merged output still uses all."
    )
    if st.button("Index Selected for RAG (batch)", use_container_width=True, disabled=len(selected) == 0):
        payload = {"resume_ids": selected, "force_reindex": False}
        resp = _post(f"{API_BASE}/resumes/index-batch", json=payload)
        if resp.ok:
            data = resp.json()
            st.success(f"Batch indexed: {data['total_indexed']} chunks, {data['total_embeddings']} embeddings")

# Job Description
with col2:
    st.subheader("2) Job Description")
    job_text = st.text_area("Paste job description", height=260)
    if st.button("Analyze Job", use_container_width=True, disabled=not job_text.strip()):
        payload = {"job_description": job_text}
        resp = _post(f"{API_BASE}/job-descriptions/analyze", json=payload)
        if resp.ok:
            data = resp.json()
            st.session_state.job_id = data["job_id"]
            st.success(f"Analyzed. Job ID: {data['job_id']}")
            with st.expander("Job analysis preview"):
                st.json(data)

st.markdown("---")

# Personal info and generation
st.subheader("3) Generate")

with st.form("generate_form"):
    col_a, col_b = st.columns(2)
    with col_a:
        mode = st.selectbox("Generation mode", ["prompt_only", "rag_4o", "rag_mini"], index=0)
        model_name = st.text_input("Model override (optional)")
        target = st.radio(
            "What to generate?",
            [
                "Full resume (single)",
                "Role bullets only (single)",
                "Merged resume (multi-resume)",
            ],
            index=0,
        )
    with col_b:
        st.caption("Personal info for export header")
        name = st.text_input("Full name")
        email = st.text_input("Email")
        phone = st.text_input("Phone")
        location = st.text_input("Location")
        linkedin = st.text_input("LinkedIn/Website")

    submitted = st.form_submit_button("Generate", use_container_width=True)

if submitted:
    # For single-resume flows, ensure IDs
    if target and target.endswith("(single)"):
        if _ensure_ids():
            payload = {
                "resume_id": st.session_state.resume_id,
                "job_description_id": st.session_state.job_id,
                "mode": mode,
            }
            if model_name:
                payload["model"] = model_name
            if export_format != "none":
                payload["export_format"] = export_format
                payload["template_style"] = template_style
                payload["personal_info"] = {
                    "name": name,
                    "email": email,
                    "phone": phone,
                    "location": location,
                    "linkedin": linkedin,
                }
            endpoint = "/generate/full-resume" if target and target.startswith("Full resume") else "/generate/role-bullets"
            resp = _post(f"{API_BASE}{endpoint}", json=payload)
            if resp.ok:
                if export_format != "none":
                    filename = resp.headers.get("Content-Disposition", "attachment; filename=resume.docx")
                    if "filename=" in filename:
                        filename = filename.split("filename=")[-1].strip().strip('"')
                    
                    # Layout: Download button and status
                    col_download, col_status = st.columns([1, 3])
                    with col_download:
                        if isinstance(resp.content, bytes):
                            st.download_button(
                                label="📥 Download", 
                                data=resp.content, 
                                file_name=filename,
                                mime="application/pdf" if export_format == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                use_container_width=True,
                            )
                    
                    with col_status:
                        if export_format == "pdf":
                            st.success("✅ PDF generated successfully - Preview below")
                        else:
                            st.success("✅ DOCX generated successfully")
                    
                    # PDF Preview
                    if export_format == "pdf" and resp.content:
                        st.markdown("---")
                        st.subheader("📄 Live Preview")
                        _display_pdf_preview(resp.content if isinstance(resp.content, bytes) else None, filename)
                    elif export_format == "docx":
                        st.info("💾 Open the downloaded file in Microsoft Word or compatible editor to view")
                else:
                    data = resp.json()
                    if target and target.startswith("Full resume"):
                        st.success("Generated full resume sections")
                        for section in data.get("sections", []):
                            st.markdown(f"**{section.get('section_type', '').title()}**")
                            st.text_area("", value=section.get("content", ""), height=200, key=section.get("section_id"))
                    else:
                        st.session_state.section_id = data.get("section_id")
                        st.success("Generated role bullets")
                        st.text_area("Bullets", value=data.get("content", ""), height=260)
    else:
        # Merged flow requires job analysis and selected resumes
        if not st.session_state.get("job_id"):
            st.warning("Analyze a job description first.")
        elif len(st.session_state.selected_resumes) == 0:
            st.warning("Select at least one resume in the multi-select.")
        else:
            payload = {
                "job_description_id": st.session_state.job_id,
                "resume_ids": st.session_state.selected_resumes,
                "mode": mode,
            }
            if model_name:
                payload["model"] = model_name
            if export_format != "none":
                payload["export_format"] = export_format
                payload["template_style"] = template_style
                payload["personal_info"] = {
                    "name": name,
                    "email": email,
                    "phone": phone,
                    "location": location,
                    "linkedin": linkedin,
                }
            resp = _post(f"{API_BASE}/generate/merged-resume", json=payload)
            if resp.ok:
                if export_format != "none":
                    filename = resp.headers.get("Content-Disposition", "attachment; filename=resume.docx")
                    if "filename=" in filename:
                        filename = filename.split("filename=")[-1].strip().strip('"')
                    
                    # Layout: Download button and status
                    col_download, col_status = st.columns([1, 3])
                    with col_download:
                        if isinstance(resp.content, bytes):
                            st.download_button(
                                label="📥 Download",
                                data=resp.content,
                                file_name=filename,
                                mime="application/pdf" if export_format == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                use_container_width=True,
                            )
                    
                    with col_status:
                        if export_format == "pdf":
                            st.success("✅ PDF generated successfully - Preview below")
                        else:
                            st.success("✅ DOCX generated successfully")
                    
                    # PDF Preview
                    if export_format == "pdf" and resp.content:
                        st.markdown("---")
                        st.subheader("📄 Live Preview")
                        _display_pdf_preview(resp.content if isinstance(resp.content, bytes) else None, filename)
                    elif export_format == "docx":
                        st.info("💾 Open the downloaded file in Microsoft Word or compatible editor to view")
                else:
                    data = resp.json()
                    st.success("Generated merged resume sections")
                    for section in data.get("sections", []):
                        st.markdown(f"**{section.get('section_type', '').title()}**")
                        st.text_area("", value=section.get("content", ""), height=200, key=section.get("section_id"))

st.markdown("---")

st.caption(
    "Tip: If export fails, ensure python-docx and reportlab are installed on the API side and that API_BASE is reachable."
)
