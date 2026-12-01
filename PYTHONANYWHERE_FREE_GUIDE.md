# IIMT Free PythonAnywhere Deployment (Trial / Light Use)

## Important constraints

PythonAnywhere free accounts currently offer one web app and one worker, 512 MiB private storage, limited daily CPU, and **monthly web-app expiry/renewal**. Its free HTTPS address is `https://YOURUSERNAME.pythonanywhere.com`. This is not an SLA-backed 24/7 company service. The SQLite file is stored privately on PythonAnywhere's persistent filesystem, not GitHub. Check provider terms for your business usage before relying on this plan. External internet access from free accounts is restricted.

## Step 1 — Prepare the repository

Upload the contents of this folder to your existing GitHub repo, excluding databases and secrets. Ensure `app.py` and `requirements.txt` are at the repository root. Keep repository private if possible. **Do not** upload `data/`, backups, secret files, `.env`, employee records, or your live SQLite file. Review the entire GitHub history for anything already exposed.

## Step 2 — Set up a free account and download code

Sign up at https://www.pythonanywhere.com, then open **Consoles → Bash**. For a *public repo* (replace with your real GitHub repository URL):

```bash
cd ~
git clone https://github.com/YOUR_GITHUB_USERNAME/YOUR_REPOSITORY.git IIMT
cd ~/IIMT
python3 -m venv ~/.virtualenvs/iimt
source ~/.virtualenvs/iimt/bin/activate
pip install -r requirements.txt
mkdir -p ~/IIMT-private-data
```

If your repository is private, follow PythonAnywhere's SSH-key instructions for GitHub, or upload your source ZIP in **Files** instead. Never paste a GitHub access token into your repository or public terminal screenshots.

## Step 3 — Create the website

In the **Web** tab, select **Add a new web app → Manual configuration** with a compatible Python version. Set the **Virtualenv** path to `/home/YOURUSERNAME/.virtualenvs/iimt`. Set working/source directory to `/home/YOURUSERNAME/IIMT` if offered. Open the WSGI configuration file linked in the Web tab. Replace its contents with `pythonanywhere_wsgi.py`, replacing **all** occurrences of `YOURUSERNAME` (case-sensitive) with your actual PythonAnywhere username. Save it. You do **not** run `start.bat`, `start_public.bat`, or Gunicorn from the console.

The WSGI configuration sets:

* `IIMT_ACCESS_MODE=cloud` (turns off office-only IP restriction)
* `IIMT_PUBLIC_HOSTNAME=YOURUSERNAME.pythonanywhere.com` (restricts allowed hostname)
* `IIMT_DATA_DIR=/home/YOURUSERNAME/IIMT-private-data` (holds SQLite and session secret privately outside GitHub repo)

Configure Static files in the Web tab: URL `/static/`, directory `/home/YOURUSERNAME/IIMT/static`.

## Step 4 — Create administrator privately

Back in **Consoles → Bash**, run:

```bash
cd ~/IIMT
source ~/.virtualenvs/iimt/bin/activate
export IIMT_ACCESS_MODE=cloud
export IIMT_PUBLIC_HOSTNAME=YOURUSERNAME.pythonanywhere.com
export IIMT_DATA_DIR=/home/YOURUSERNAME/IIMT-private-data
python manage_admin.py create
```

Replace `YOURUSERNAME`. Provide a unique username and strong password in the **private** shell. The cloud version intentionally blocks public `/setup`. Do not change that protection to bypass administrator setup.

## Step 5 — Start and test

Click **Reload** in PythonAnywhere Web tab. Open `https://YOURUSERNAME.pythonanywhere.com` and sign in. If it fails, open **Web → Error log** and check the traceback. Test with sample assets first, including assignment, return, reassignment, and Excel export/import. Check HTTPS and Secure cookies in the browser. Maintain an offline encrypted backup of `~/IIMT-private-data/iimt.sqlite3` (use the app's SQLite backup workflow instead of copying a live WAL database). **Free accounts require monthly renewal**; watch your expiry date.

## Updating code

From Bash: `cd ~/IIMT && git pull`, and then reload the web app from the Web tab. Back up the database and review database migrations before code upgrades. Never run two versions against the same SQLite file.

## Security caveats

The application has not undergone a full security review. This free service lacks built-in company SSO / MFA. Do not publish confidential production inventory and employee records until authentication hardening, logging, rate limits, independent backups, and the provider's acceptable-use/plan rules have been reviewed. Treat it as a test or very small non-sensitive deployment first.
