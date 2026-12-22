# Deploying Notely

Two parts: **(A)** put the code on GitHub, **(B)** run it online for free on
PythonAnywhere so anyone can open it with a link.

---

## A. Push the project to GitHub

You need [Git](https://git-scm.com/download/win) installed and a GitHub account.

1. On github.com click **New repository**.
   - Name: `personal-notes-app`
   - Public or Private (if private, add your teacher as a collaborator)
   - **Do not** tick "Add a README" (the project already has one)
2. In VS Code, open the project folder (the one with `notes_app` inside) and run
   in the terminal. Replace `YOUR-USERNAME`:

   ```powershell
   git init
   git add .
   git commit -m "Notely: personal notes web app with user accounts"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/personal-notes-app.git
   git push -u origin main
   ```

   The first push opens a browser window to sign in to GitHub.
3. `.gitignore` already keeps `venv/`, `instance/` (your database) and cache files
   out of the repository.
4. On GitHub open the **Actions** tab: the tests run automatically and the
   **tests** badge in the README turns green. Replace `YOUR-GITHUB-USERNAME` in
   the badge link at the top of `README.md`, then commit and push again.
5. Group work: on the repo page go to **Settings → Collaborators** and add your
   project partner, so you can both push commits.

---

## B. Run it online on PythonAnywhere (free)

1. Create a free **Beginner** account at <https://www.pythonanywhere.com>.
   Your app will live at `https://YOUR-USERNAME.pythonanywhere.com`.
2. Open **Consoles → Bash** and run:

   ```bash
   git clone https://github.com/YOUR-GITHUB-USERNAME/personal-notes-app.git
   cd personal-notes-app
   mkvirtualenv --python=python3.10 notely-venv
   pip install -r requirements.txt
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Copy the long random text printed by the last command (your secret key).
3. Go to the **Web** tab → **Add a new web app** → **Manual configuration** →
   **Python 3.10**.
4. On the Web tab fill in:
   - **Source code:** `/home/YOUR-USERNAME/personal-notes-app`
   - **Virtualenv:** `/home/YOUR-USERNAME/.virtualenvs/notely-venv`
   - **Static files:** URL `/static/` → directory
     `/home/YOUR-USERNAME/personal-notes-app/notes_app/static`
   - **Force HTTPS:** turn it on
5. Click the **WSGI configuration file** link, delete everything in it and paste
   (replace `YOUR-USERNAME` and the secret key):

   ```python
   import os
   import sys

   path = "/home/YOUR-USERNAME/personal-notes-app"
   if path not in sys.path:
       sys.path.insert(0, path)

   os.environ["SECRET_KEY"] = "PASTE-YOUR-LONG-RANDOM-SECRET-HERE"
   os.environ["SESSION_COOKIE_SECURE"] = "1"   # cookie only sent over HTTPS
   # optional: use Claude for the writing assistant (otherwise the built-in one is used)
   # os.environ["ANTHROPIC_API_KEY"] = "PASTE-YOUR-KEY-HERE"

   from notes_app import create_app
   application = create_app()
   ```

6. Click **Save**, go back to the Web tab and press the green **Reload** button.
7. Open `https://YOUR-USERNAME.pythonanywhere.com`. The database is created
   automatically on the first visit.

> Keys and secrets go only into this WSGI file on PythonAnywhere, never into the
> code on GitHub. If the AI service can't be reached from the server, the
> assistant automatically falls back to its built-in mode, so nothing breaks.

### Updating the live site later

```bash
cd ~/personal-notes-app
git pull
```

Then press **Reload** on the Web tab.

### Notes

- Never put the real secret key on GitHub. It only lives in the WSGI file on
  PythonAnywhere.
- Free web apps must be kept alive from time to time: PythonAnywhere emails you,
  and you click the extend button on the Web tab.
- If something goes wrong, the **error log** link on the Web tab shows the exact
  Python error.
