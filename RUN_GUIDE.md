# BhashaGuard AI — Beginner Run Guide (Windows)

**Correct the language. Protect the meaning.**

This guide takes you from zero to a running BhashaGuard AI on your Windows
laptop. No prior experience needed — just follow the steps in order. Total
time: about 10–15 minutes, most of it waiting for downloads.

You will install two free tools (Python and Node.js), get a free Groq API
key, then run two files: `setup.bat` (once) and `start.bat` (every time you
want to use the app).

> **Privacy note:** when a Groq API key is configured, document text is sent
> to the Groq API for AI analysis. For this demo, use the supplied synthetic
> sample documents — do not upload confidential documents.

---

## Step 1 — Python 3.10, 3.11, 3.12 or 3.13

**Already have Python 3.10? That works — skip to Step 2.**

1. Otherwise go to https://www.python.org/downloads/ and download **Python 3.12**
   (3.10, 3.11 and 3.13 also work; other versions may fail
   to install the backend packages).
2. Run the installer.
3. ⚠️ On the first installer screen, tick **"Add python.exe to PATH"** at the
   bottom. This is the step everyone forgets — without it, `setup.bat`
   cannot find Python.
4. Click **Install Now** and wait for it to finish.
5. Check it worked: press `Win + R`, type `cmd`, press Enter, then type:

   ```bat
   python --version
   ```

   You should see `Python 3.10.x`, `3.11.x`, `3.12.x` or `3.13.x`. If you see an error or the
   Microsoft Store opens, Python was not added to PATH — reinstall and tick
   the box in step 3, then open a **new** Command Prompt window.

## Step 2 — Install Node.js LTS

1. Go to https://nodejs.org/ and download the **LTS** version for Windows.
2. Run the installer and accept the defaults (keep "Add to PATH" enabled if
   asked).
3. Check it worked in a **new** Command Prompt window:

   ```bat
   node --version
   ```

   You should see something like `v20.x.x` or `v22.x.x`.

## Step 3 — Get a free Groq API key

The AI agents (proofreading, cross-language comparison, meaning
verification) run on Groq. A free key is enough for this demo.

1. Go to https://console.groq.com and sign up / log in.
2. In the left menu, open **API Keys**.
3. Click **Create API Key**, give it a name like `bhashaguard-demo`, and
   click **Submit**.
4. **Copy the key immediately** — it is shown only once. It starts with
   `gsk_`.
5. Keep it private. Never share it, never paste it into chat, email, or
   screenshots, and never upload it to GitHub. In the next steps you will
   paste it into exactly one place: the `backend\.env` file on your own
   computer.

> No key yet? You can still run the app — it will do the deterministic
> checks (formatting, repeated words, amount/date discrepancies, meaning
> protection) and clearly mark AI analysis as unavailable. Add the key later
> and restart to unlock the full AI features.

## Step 4 — Run setup (once)

1. Open the `BhashaGuard-AI` project folder in File Explorer.
2. Double-click **`setup.bat`**.
3. A black window opens and does the following automatically:
   - checks your Python version (must be 3.10, 3.11, 3.12 or 3.13) and Node.js,
   - creates a Python virtual environment in `backend\.venv`,
   - installs the backend packages,
   - creates `backend\.env` from the example file (if it does not exist),
   - installs the frontend packages.
4. The first run downloads packages and can take a few minutes. Wait until
   you see **"Setup complete"**, then press any key to close the window.
5. If it stops with an error message instead, read the message — it tells
   you what to fix (see Troubleshooting below) — then run `setup.bat` again.
   Running it again is safe; it reuses what is already installed.

## Step 5 — Paste your Groq key into backend\.env

1. In the project folder, open the **`backend`** folder.
2. Find the file named **`.env`** and open it with Notepad.
   (If you cannot see it: in File Explorer, click **View → Show → File name
   extensions** and **Hidden items**. The file is created by `setup.bat`, so
   run setup first if it is missing.)
3. You will see lines like:

   ```ini
   GROQ_API_KEY=your_groq_api_key_here
   GROQ_MODEL=llama-3.3-70b-versatile
   ```

4. Replace `your_groq_api_key_here` with the key you copied in Step 3, so it
   looks like `GROQ_API_KEY=gsk_...` (your real key, no quotes, no spaces).
5. Leave the `GROQ_MODEL` line as it is.
6. Save the file (`Ctrl + S`) and close Notepad.

The key belongs **only** in this file. Do not put it anywhere else.

Common mistakes that cause "AI not available":
- Pasting the key into **`.env.example`** instead of **`.env`** (the app never reads `.env.example`).
- Notepad saving the file as **`.env.txt`** - enable File name extensions and check the name is exactly `.env`.
- Editing the `.env` in a **different copy** of the project folder than the one you run `start.bat` from (for example OneDrive copy vs `D:\BhashaGuard-AI`). Edit the copy you actually run.
- Leaving quotes or spaces: write `GROQ_API_KEY=gsk_...` with nothing before/after the key.
- Not saving (`Ctrl + S`) before checking the app.

Check: open http://localhost:8000/api/health - `"env_file_found": true` and
`"ai_available": true` means the key is loaded. If `env_file_found` is
`false`, the backend cannot see `backend\.env` at all. After fixing the
file, close both black windows and run `start.bat` again to be safe.

## Step 6 — Start the app

1. Double-click **`start.bat`** in the project folder.
2. Two new windows open:
   - **BhashaGuard AI – Backend** (the Python API on port 8000)
   - **BhashaGuard AI – Frontend** (the website on port 5173)
3. Wait a few seconds for both to finish starting. The frontend window shows
   a line like `Local: http://localhost:5173/`.
4. Open your browser and go to **http://localhost:5173**

Keep both black windows open while you use the app. To stop the app, close
both windows (or press `Ctrl + C` in each).

Quick health check (optional): open http://localhost:8000/api/health — you
should see `"status": "ok"` and `"ai_available": true` if your key is set
up correctly (`false` means the app is running without AI — recheck Step 5).

## Step 7 — Try the sample documents

Sample files are in the `sample_documents` folder, and the app also offers
them for download. Try them in this order:

1. **Sample 1 — proofreading.** Upload
   `sample1_english_scholarship_notification.docx` in **single-document**
   mode and start the analysis. Look for the planted errors: "goverment",
   "eligble", "Each applicant have…", the repeated "the the", a double
   comma, and inconsistent font sizes/headings. Accept a few corrections and
   export the corrected DOCX.
2. **Sample 2 — cross-language consistency.** Upload all four
   `sample2_scholarship_*.docx` files **together** in **comparison** mode.
   The system should flag two discrepancies: the Hindi version says
   **₹5,000** instead of ₹50,000, and the Bengali version's deadline is
   **28 March 2027** instead of 25 March 2027.
3. **Sample 3 — meaning protection.** Upload
   `sample3_meaning_protection.docx` in single-document mode. This document
   is mostly correct; the point is that no correction may reverse statements
   like "must not exceed 30 years" or "are not eligible".
4. **Unsafe-correction test.** On the dashboard, try the verification test
   (or see `docs\EXPECTED_RESULTS.md`): original *"The age of the applicant
   must not exceed 30 years…"*, proposed *"The age of the applicant must
   exceed 30 years…"*. The result must be **REJECTED** or **HUMAN REVIEW
   REQUIRED** — never approved.

Full expected results for every sample are in
`sample_documents\expected_results.md`.

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| `... was unexpected at this time` right after the banner | Old setup.bat bug, fixed in current ZIP | Re-download the ZIP, or move the folder to `D:\BhashaGuard-AI` - short paths without spaces, brackets or OneDrive sync avoid many Windows tool issues - then run `setup.bat` again |
| `setup.bat` says Python was not found | Python not installed, or "Add python.exe to PATH" was not ticked | Reinstall Python 3.10 to 3.13 with the PATH box ticked (Step 1), open a new window, run `setup.bat` again |
| `setup.bat` says Python version must be 3.10, 3.11, 3.12 or 3.13 | A different Python version is first on PATH | Install Python 3.10, 3.11, 3.12 or 3.13 from python.org; if several versions exist, the newest installer with PATH ticked usually wins. Check with `python --version` |
| `setup.bat` says Node.js was not found | Node not installed, or terminal opened before installing | Install Node.js LTS (Step 2), then run `setup.bat` again |
| Backend window shows `Address already in use` / port 8000 error | Another copy of the backend (or another app) is using port 8000 | Close the other backend window, or restart the laptop, then run `start.bat` again |
| Frontend window shows port 5173 in use | Another copy of the frontend is running | Close the other frontend window, then run `start.bat` again. (Vite may also offer a different port like 5174 — the window shows the actual URL) |
| Browser shows "This site can't be reached" at localhost:5173 | Frontend window closed or still starting | Check both black windows are open, wait ~10 seconds, refresh. If the frontend window shows an error, run `setup.bat` again |
| App loads but says AI is unavailable / `ai_available: false` | Groq key missing or pasted incorrectly | Recheck `backend\.env` (Step 5): one line `GROQ_API_KEY=gsk_...`, no quotes/spaces. Save, close both windows, run `start.bat` again |
| AI analysis fails or times out | No internet, or Groq free-tier rate limit | Check your connection; wait a minute and retry. Deterministic checks still work without AI |
| `.env` file is not visible in the backend folder | Hidden files/extensions not shown, or setup not run yet | Run `setup.bat` first; then in File Explorer enable **View → Show → Hidden items** and **File name extensions** |
| Windows SmartScreen warns about `setup.bat` / `start.bat` | Batch files downloaded from the internet are flagged | Click **More info → Run anyway** only if you got the project from a source you trust |
| Antivirus/firewall asks about Python or Node | First run of a local server | Allow access on **private** networks so localhost works |

## Everyday use (after first setup)

1. Double-click **`start.bat`**.
2. Open **http://localhost:5173**.
3. When finished, close the two black windows.

You only need `setup.bat` again if you move the project, delete
`backend\.venv` or `frontend\node_modules`, or the packages change.

## New in this version
- Review page shows red/green word differences and exact reasons.
- Open **Evaluation** in the sidebar to see real benchmark results.
- To rerun the benchmark after adding your Groq key:
  `python benchmarks\evaluate.py` from the project folder.
- PDF sample included: `sample_documents\sample4_multilingual_scholarship_notification.pdf`
  (text-based PDF only; scanned PDFs are not supported).
