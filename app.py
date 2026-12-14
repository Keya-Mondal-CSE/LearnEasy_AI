
import os
import uuid
import json
import sqlite3
from datetime import datetime
from pathlib import Path

import fitz
import requests
from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, jsonify,
    session, redirect, url_for, flash
)
from werkzeug.utils import secure_filename


# ==================================================
# 1. PROJECT CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

# Load .env from the same directory as app.py
ENV_FILE = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)

UPLOAD_DIR = BASE_DIR / "uploads"
INSTANCE_DIR = BASE_DIR / "instance"
DB_PATH = INSTANCE_DIR / "learneasy.db"

UPLOAD_DIR.mkdir(exist_ok=True)
INSTANCE_DIR.mkdir(exist_ok=True)

app = Flask(__name__)

app.secret_key = os.getenv(
    "FLASK_SECRET_KEY",
    "change-this-development-secret"
)

app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024

ALLOWED_EXTENSIONS = {"pdf"}


# ==================================================
# 2. DATABASE
# ==================================================

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                action TEXT NOT NULL,
                title TEXT NOT NULL,
                result TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


init_db()


def save_history(action, title, result):
    with db() as conn:
        conn.execute(
            """
            INSERT INTO history
            (session_id, action, title, result, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                session.get("sid", "guest"),
                action,
                str(title)[:180],
                str(result),
                datetime.now().strftime("%Y-%m-%d %H:%M")
            )
        )


# ==================================================
# 3. SESSION
# ==================================================

@app.before_request
def ensure_session():
    if "sid" not in session:
        session["sid"] = str(uuid.uuid4())


# ==================================================
# 4. PDF PROCESSING
# ==================================================

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() == "pdf"
    )


def extract_pdf_text(pdf_path):

    pages = []

    with fitz.open(pdf_path) as document:
        for page in document:
            pages.append(page.get_text("text"))

    return "\n".join(pages).strip()


def require_document():

    filename = session.get("document_text_file")

    if not filename:
        return None, (
            jsonify({
                "error": "Please upload a PDF first."
            }),
            400
        )

    # Only allow filenames, not arbitrary paths
    if Path(filename).name != filename:
        return None, (
            jsonify({"error": "Invalid document filename."}),
            400
        )

    text_path = UPLOAD_DIR / filename

    if not text_path.is_file():
        return None, (
            jsonify({
                "error": "PDF text not found. Please upload again."
            }),
            400
        )

    text = text_path.read_text(encoding="utf-8")

    if not text.strip():
        return None, (
            jsonify({
                "error": "The uploaded PDF contains no readable text."
            }),
            400
        )

    return text, None


# ==================================================
# 5. IBM CONFIGURATION
# ==================================================

def get_ibm_settings():

    api_key = os.getenv("IBM_API_KEY", "").strip()
    project_id = os.getenv("IBM_PROJECT_ID", "").strip()
    base_url = os.getenv("IBM_WATSONX_URL", "").strip().rstrip("/")
    model_id = os.getenv("IBM_MODEL_ID", "").strip()

    missing = []

    if not api_key:
        missing.append("IBM_API_KEY")

    if not project_id:
        missing.append("IBM_PROJECT_ID")

    if not base_url:
        missing.append("IBM_WATSONX_URL")

    if not model_id:
        missing.append("IBM_MODEL_ID")

    if missing:
        raise RuntimeError(
            "Missing configuration in .env: "
            + ", ".join(missing)
            + ". Expected .env location: "
            + str(ENV_FILE)
        )

    return api_key, project_id, base_url, model_id


# ==================================================
# 6. IBM CLOUD TOKEN
# ==================================================

def get_ibm_token():

    api_key, _, _, _ = get_ibm_settings()

    response = requests.post(
        "https://iam.cloud.ibm.com/identity/token",

        headers={
            "Content-Type": "application/x-www-form-urlencoded"
        },

        data={
            "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
            "apikey": api_key
        },

        timeout=30
    )

    if not response.ok:
        raise RuntimeError(
            "IBM authentication failed: "
            + response.text[:800]
        )

    token_data = response.json()

    access_token = token_data.get("access_token")

    if not access_token:
        raise RuntimeError(
            "IBM did not return an access token."
        )

    return access_token


# ==================================================
# 7. IBM WATSONX GRANITE CHAT
# ==================================================

def granite_chat(user_prompt, system_prompt=None):

    _, project_id, base_url, model_id = get_ibm_settings()

    token = get_ibm_token()

    messages = []

    if system_prompt:
        messages.append({
            "role": "system",
            "content": system_prompt
        })

    messages.append({
        "role": "user",
        "content": user_prompt
    })

    payload = {
        "model_id": model_id,
        "project_id": project_id,
        "messages": messages,
        "max_tokens": 1200,
        "temperature": 0.4
    }

    response = requests.post(

        f"{base_url}/ml/v1/text/chat?version=2024-10-10",

        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        },

        json=payload,

        timeout=120
    )

    if not response.ok:
        raise RuntimeError(
            f"watsonx.ai error ({response.status_code}): "
            + response.text[:1000]
        )

    data = response.json()

    try:
        answer = data["choices"][0]["message"]["content"]

        if isinstance(answer, list):
            answer = "\n".join(
                item.get("text", "")
                for item in answer
                if isinstance(item, dict)
            )

        answer = str(answer).strip()

        if not answer:
            raise RuntimeError("IBM returned an empty answer.")

        return answer

    except (KeyError, IndexError, TypeError):
        raise RuntimeError(
            "Unexpected IBM response: "
            + json.dumps(data)[:1000]
        )


# ==================================================
# 8. ERROR HANDLING
# ==================================================

@app.errorhandler(413)
def file_too_large(error):
    return jsonify({
        "error": "PDF is too large. Maximum file size is 12 MB."
    }), 413


def handle_ai_error(exc):

    return jsonify({
        "error": str(exc)
    }), 500


# ==================================================
# 9. HOME
# ==================================================

@app.route("/")
def home():
    return render_template("index.html")


# ==================================================
# 10. DASHBOARD
# ==================================================

@app.route("/dashboard")
def dashboard():
    return render_template(
        "dashboard.html",
        filename=session.get("document_name")
    )


# ==================================================
# 11. PDF UPLOAD
# ==================================================

@app.route("/upload", methods=["POST"])
def upload():

    file = request.files.get("pdf_file")

    if not file or not file.filename:
        flash("Please select a PDF file.", "error")
        return redirect(url_for("dashboard"))

    if not allowed_file(file.filename):
        flash("Only PDF files are allowed.", "error")
        return redirect(url_for("dashboard"))

    safe_name = secure_filename(file.filename)

    if not safe_name:
        flash("Invalid PDF filename.", "error")
        return redirect(url_for("dashboard"))

    unique_name = f"{uuid.uuid4().hex}_{safe_name}"

    pdf_path = UPLOAD_DIR / unique_name

    file.save(pdf_path)

    try:
        extracted_text = extract_pdf_text(pdf_path)

    except Exception as exc:
        pdf_path.unlink(missing_ok=True)

        flash(
            f"Could not read PDF: {exc}",
            "error"
        )

        return redirect(url_for("dashboard"))

    if not extracted_text:
        pdf_path.unlink(missing_ok=True)

        flash(
            "No selectable text found. Scanned PDFs need OCR.",
            "error"
        )

        return redirect(url_for("dashboard"))

    # Save extracted text
    text_filename = f"{uuid.uuid4().hex}.txt"
    text_path = UPLOAD_DIR / text_filename

    text_path.write_text(
        extracted_text[:60000],
        encoding="utf-8"
    )

    # Remove previous session files
    for old_name in (
        session.get("stored_pdf"),
        session.get("document_text_file")
    ):
        if old_name and Path(old_name).name == old_name:
            (UPLOAD_DIR / old_name).unlink(missing_ok=True)

    session["stored_pdf"] = unique_name
    session["document_text_file"] = text_filename
    session["document_name"] = safe_name

    flash(
        f"{safe_name} uploaded successfully. PDF text extracted.",
        "success"
    )

    return redirect(url_for("dashboard"))


# ==================================================
# 12. AI CONTENT GENERATION
# ==================================================

@app.route("/api/ai", methods=["POST"])
def ai_action():

    data = request.get_json(silent=True) or {}

    action = data.get("action", "")
    level = data.get("level", "Beginner")
    language = data.get("language", "English")

    document, error = require_document()

    if error:
        return error

    excerpt = document[:18000]

    level_instruction = {
        "Beginner": "Use simple words and everyday examples.",
        "Intermediate": "Explain concepts with useful details.",
        "Advanced": "Use accurate technical language and deeper explanations."
    }.get(level, "Use simple language.")

    language_instruction = (
        "Write in Bengali."
        if language == "Bengali"
        else "Write in English."
    )

    prompts = {

        "simplify": (
            "Simplified explanation",
            f"""
            Explain this study material in {level} language.

            {level_instruction}
            {language_instruction}

            Use headings and examples.
            Do not invent information.

            MATERIAL:
            {excerpt}
            """
        ),

        "summary": (
            "Chapter summary",
            f"""
            Create a chapter summary.

            Include:
            - Main topic
            - Important concepts
            - Key definitions
            - Main points
            - Conclusion

            {language_instruction}

            MATERIAL:
            {excerpt}
            """
        ),

        "notes": (
            "Short exam notes",
            f"""
            Create concise exam-oriented notes.

            Include headings, bullet points,
            definitions and important 5-mark points.

            {language_instruction}

            MATERIAL:
            {excerpt}
            """
        ),

        "quiz": (
            "Practice questions and answers",
            f"""
            Create 10 questions from the material.

            Include 5 short-answer questions
            and 5 multiple-choice questions.

            Give correct answers and explanations.
            Do not invent facts.

            {language_instruction}

            MATERIAL:
            {excerpt}
            """
        )
    }

    if action not in prompts:
        return jsonify({
            "error": "Unknown AI action."
        }), 400

    title, prompt = prompts[action]

    try:

        answer = granite_chat(
            prompt,
            "You are LearnEasy AI, a careful educational assistant. "
            "Answer using the supplied study material."
        )

        save_history(
            action,
            session.get("document_name", "Uploaded PDF"),
            answer
        )

        return jsonify({
            "title": title,
            "answer": answer
        })

    except Exception as exc:
        return handle_ai_error(exc)


# ==================================================
# 13. ASK AI CHAT
# ==================================================

@app.route("/api/chat", methods=["POST"])
def chat():

    data = request.get_json(silent=True) or {}

    question = (data.get("question") or "").strip()

    language = data.get("language", "English")
    level = data.get("level", "Beginner")

    if not question:
        return jsonify({
            "error": "Please type a question."
        }), 400

    document, error = require_document()

    if error:
        return error

    prompt = f"""
    Answer the student's question using the uploaded PDF.

    Student level: {level}.

    Answer in {language}.

    Explain difficult ideas in simple language.

    If the PDF does not contain the answer,
    clearly tell the student.

    QUESTION:
    {question}

    STUDY MATERIAL:
    {document[:18000]}
    """

    try:

        answer = granite_chat(
            prompt,
            "You are LearnEasy AI, a helpful educational tutor."
        )

        save_history("chat", question, answer)

        return jsonify({
            "answer": answer
        })

    except Exception as exc:
        return handle_ai_error(exc)


# ==================================================
# 14. LEARNING HISTORY
# ==================================================

@app.route("/history")
def history():

    with db() as conn:
        rows = conn.execute(
            """
            SELECT action, title, result, created_at
            FROM history
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT 50
            """,
            (session.get("sid", "guest"),)
        ).fetchall()

    return render_template(
        "history.html",
        rows=rows
    )


# ==================================================
# 15. CONFIGURATION CHECK
# ==================================================

@app.route("/health")
def health():

    return jsonify({
        "status": "ok",
        "app": "LearnEasy AI",
        "env_file_exists": ENV_FILE.is_file(),
        "api_key_configured": bool(os.getenv("IBM_API_KEY")),
        "project_id_configured": bool(os.getenv("IBM_PROJECT_ID")),
        "watsonx_url_configured": bool(os.getenv("IBM_WATSONX_URL")),
        "model_id_configured": bool(os.getenv("IBM_MODEL_ID"))
    })


# ==================================================
# 16. RUN APPLICATION
# ==================================================

if __name__ == "__main__":

    app.run(
        debug=True,
        host="127.0.0.1",
        port=5000
    )
