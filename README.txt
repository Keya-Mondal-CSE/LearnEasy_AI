LEARNEASY AI - FULL PROJECT SOURCE

This is the full application source code for an AI-Based Course Content
Simplification Agent. It includes a landing page, workspace, PDF text
extraction, AI simplification, summaries, exam notes, question generation,
PDF chat, English/Bengali selection, and SQLite history.

IMPORTANT STATUS
- The complete application source is included.
- IBM Granite features require your own IBM watsonx.ai account, API key,
  project ID, and regional endpoint. Those credentials are NOT included.
- AI actions will show a setup error until you configure the .env file.
- This is a student project starter; test it with your IBM account before
  claiming that the live AI integration has been verified.
- Scanned/image-only PDFs are not supported because OCR is not included.
- Text extraction is limited to the first 60,000 characters in the session.

WINDOWS 10 SETUP
1. Extract the ZIP.
2. Open the extracted LearnEasy_AI_Full_Project folder in VS Code.
3. In VS Code choose Terminal > New Terminal.
4. Create a virtual environment:
   python -m venv .venv
5. Activate it in PowerShell:
   .\.venv\Scripts\Activate.ps1
   If PowerShell blocks it, run:
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   Then activate again.
6. Install packages:
   python -m pip install -r requirements.txt
7. Copy .env.example and name the copy .env.
8. Add your IBM credentials to .env (instructions below).
9. Start:
   python app.py
10. Open http://127.0.0.1:5000 in Chrome.

IBM WATSONX.AI CONFIGURATION
1. Sign in to IBM Cloud and open watsonx.ai.
2. Create or select a watsonx.ai project.
3. Open Developer access and copy the Project ID, API endpoint URL,
   and create/copy an IBM Cloud API key.
4. Paste them into .env:
   IBM_API_KEY=your_api_key
   IBM_PROJECT_ID=your_project_id
   IBM_WATSONX_URL=https://your-region.ml.cloud.ibm.com
5. Confirm that the selected IBM Granite model is available to your
   project and region. Change IBM_MODEL_ID if your account lists a
   different supported Granite model.
6. Restart the Flask server after changing .env.

DEFAULT MODEL
ibm/granite-3-8b-instruct

If IBM reports that the model is unavailable, check the current model ID
available in your watsonx.ai project and update IBM_MODEL_ID.

PAGES
/           Home page
/dashboard  Upload PDF and use AI study tools
/history    Recent AI results
/health     Basic application health check

FEATURES
- Upload PDF and extract selectable text using PyMuPDF.
- Simplify content for Beginner, Intermediate, Advanced levels.
- Generate summaries and concise exam notes.
- Generate 10 practice questions with answers.
- Ask questions about the uploaded PDF.
- Select English or Bengali output.
- Store recent AI outputs in SQLite.

TROUBLESHOOTING
- If 'python' is not recognized, try 'py' in place of 'python'.
- If Flask is missing, activate .venv and run pip install -r requirements.txt.
- If port 5000 is busy, close the other Flask app or change app.run port.
- If IBM authentication fails, check API key and internet connection.
- If model inference fails, check project access, region endpoint, model ID,
  and IBM account quota/plan.
- Keep the terminal open while the local server is running.
- Stop the server with Ctrl+C.

SECURITY
Never commit .env, API keys, or uploaded student PDFs to a public repository.
The Flask debug server is for local development only, not production hosting.
