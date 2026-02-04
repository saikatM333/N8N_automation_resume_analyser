
import streamlit as st
import google.generativeai as genai
import json
import requests
from PyPDF2 import PdfReader

# =============================
# CONFIG
# =============================
GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
N8N_WEBHOOK_URL = st.secrets["N8N_WEBHOOK_URL"]

genai.configure(api_key=GEMINI_API_KEY)

MODEL_ID = "gemini-3-flash-preview"
model = genai.GenerativeModel(MODEL_ID)

# =============================
# GEMINI PROMPT (AI DOES ALL SCORING)
# =============================
GEMINI_PROMPT = """
You are an expert AI resume evaluator acting like a senior technical recruiter.

TASK:
1. Read the resume content.
2. Compare it against the provided job requirements.
3. Perform semantic skill matching (not keyword matching).
4. Evaluate experience relevance and depth.
5. Decide if the candidate should be shortlisted.
6. Assign a realistic final score (0–100).

RULES:
- Use reasoning, not fixed formulas.
- Consider transferable skills.
- Penalize missing critical skills.
- Experience relevance matters more than raw years.
- Return ONLY valid JSON.
- No explanations outside JSON.

OUTPUT FORMAT (STRICT JSON):

{
  "candidate_summary": "",
  "email": "",
  "extracted_skills": [],
  "matched_skills": [],
  "missing_skills": [],
  "experience_years": 0,
  "experience_evaluation": "",
  "final_resume_score": 0,
  "status": "Shortlisted | Rejected",
  "confidence_level": "High | Medium | Low"
}
"""

# =============================
# HELPERS
# =============================
def read_pdf(file):
    reader = PdfReader(file)
    return "".join(page.extract_text() or "" for page in reader.pages)


def analyze_resume_with_gemini(file, job_skills, min_experience):
    resume_text = read_pdf(file)

    evaluation_context = f"""
JOB REQUIREMENTS:
Required Skills: {", ".join(job_skills)}
Minimum Experience: {min_experience} years

RESUME CONTENT:
{resume_text}
"""

    response = model.generate_content(
        [GEMINI_PROMPT, evaluation_context]
    )

    cleaned = (
        response.text
        .replace("```json", "")
        .replace("```", "")
        .strip()
    )

    return json.loads(cleaned)

# =============================
# STREAMLIT UI
# =============================
st.set_page_config(
    page_title="Resume Analyzer",
    page_icon="📄",
    layout="centered"
)

st.title("📄 Resume Analyzer (Gemini AI)")
st.caption("AI-powered resume evaluation with human-like reasoning")

st.divider()

# =============================
# INPUTS
# =============================
st.subheader("📥 Upload Resume")
uploaded_file = st.file_uploader(
    "Upload Resume (PDF only)",
    type=["pdf"]
)

st.subheader("🧠 Job Requirements")

skills = st.multiselect(
    "Required Skills",
    [
        "Python",
        "Machine Learning",
        "Deep Learning",
        "NLP",
        "SQL",
        "Data Analysis",
        "FastAPI",
        "Docker"
    ]
)

experience = st.selectbox(
    "Minimum Experience (Years)",
    [0, 1, 2, 3, 5, 7]
)

st.divider()

# =============================
# ANALYZE BUTTON
# =============================
if st.button("🔍 Analyze Resume", use_container_width=True):
    if not uploaded_file or not skills:
        st.warning("⚠️ Upload a resume and select job skills.")
        st.stop()

    with st.spinner("Gemini AI is evaluating the resume..."):
        result = analyze_resume_with_gemini(
            uploaded_file,
            skills,
            experience
        )

    st.session_state["result"] = result

# =============================
# RESULTS
# =============================
if "result" in st.session_state:
    res = st.session_state["result"]

    st.subheader("📊 Evaluation Result")

    col1, col2, col3 = st.columns(3)
    col1.metric("Final Score", f"{res['final_resume_score']}%")
    col2.metric("Status", res["status"])
    col3.metric("Confidence", res["confidence_level"])

    st.progress(int(res["final_resume_score"]))

    st.subheader("🧠 Skill Match")
    st.write("**Matched:**", ", ".join(res["matched_skills"]) or "None")
    st.write("**Missing:**", ", ".join(res["missing_skills"]) or "None")

    st.subheader("📄 Candidate Summary")
    st.info(res["candidate_summary"])

    st.subheader("🧑‍💼 Experience Evaluation")
    st.write(res["experience_evaluation"])
    st.write(f"**Estimated Experience:** {res['experience_years']} years")

    st.subheader("📧 Extracted Email")
    st.code(res["email"] or "Not found")

    st.divider()

    # =============================
    # MANUAL N8N TRIGGER
    # =============================
    st.subheader("🤖 Automation (User Triggered)")

    if st.button("📨 Send Result to HR (Trigger n8n)", use_container_width=True):
        payload = {
            "email": res["email"],
            "final_score": res["final_resume_score"],
            "status": res["status"],
            "analysis": res,
            'summery': res["candidate_summary"],
            'experience' : res["experience_evaluation"]
        }

        try:
            r = requests.post(N8N_WEBHOOK_URL, json=payload, timeout=10)
            if r.status_code == 200:
                st.success("✅ n8n workflow triggered successfully!")
                response_data = r.json()
                st.subheader("📬 n8n Response")
                st.json(response_data)
            else:
                st.error(f"❌ n8n error: {r.status_code}")
        except Exception as e:
            st.error(f"❌ Failed to reach n8n: {str(e)}")

    with st.expander("📄 Full JSON Output"):
        st.json(res)
