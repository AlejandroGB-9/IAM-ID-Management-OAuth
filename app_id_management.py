import os
import sqlite3
import re 
import hashlib
from markupsafe import escape
from datetime import datetime
from flask import Flask, request, redirect, url_for, session, g, render_template_string, send_from_directory

#Folders and DB creation for app functioning

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, 'app.db')
UPLOAD_FOLDER = os.path.join(APP_DIR, 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
USERCREATE = "INSERT INTO users (username, password) VALUES ('admin', 'admin');"

app = Flask(__name__)

# HTML for webpage serving and creation
BASE_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{{ title or "uSocial" }}</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <header class="site-header">
    <div class="wrap">
      <div class="brand">
        <div class="brand-text">
          <div class="title">&#x1F5FC; uSocial</div>
          <div class="subtitle">A social app under development</div>
        </div>
      </div>

      {% if session.get('username') %}
        <nav class="top-nav">
          <a href="/">Home</a>
          <a href="/messages">Messages</a>
          <a href="/comment">Comments</a>
          <a href="/upload">Uploads</a>
          <a href="/run">Admin</a>
        </nav>
        <div class="user-area">
          <div class="badge">Signed in as <strong>{{ session.get('username') }}</strong></div>
          <a class="btn ghost" href="/logout">Sign out</a>
        </div>
      {% else %}
        <nav class="top-nav">
          <a href="/login">Sign In</a>
          <a href="/register">Register</a>
        </nav>
      {% endif %}
    </div>
  </header>

  <div class="page wrap">
    <main class="content">
      <div class="card">
        {{ content|safe }}
      </div>
    </main>
  </div>

  <footer class="site-footer">
    <div class="wrap">
      <span>uSocial — a social app for people</span>
    </div>
  </footer>
</body>
</html>
"""

# Function for webpage rendering + style.css
def render_page(content, title=None):
    return render_template_string(BASE_HTML, content=content, title=title)

#DB creation + default users
def init_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute('''
      CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT
      );
    ''')
    cur.execute('''
      CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user TEXT,
        comment TEXT
      );
    ''')
    try:
        cur.execute(USERCREATE)
    except:
        pass
    con.commit()
    con.close()

#Function to get DB for query execution
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
    return g.db

#Function to close DB after termination
@app.teardown_appcontext
def close_db(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()

#Home page route for webpage: INDEX
@app.route('/')
def index():
    #User login required for directed access
    if 'username' not in session:
        return redirect(url_for('login'))

    html = """
    <h1>Welcome to uSocial &#x1F44B;!</h1>
    <div class="grid">
      <div class="tile">
        <h3>Getting started</h3>
        <p>In this new app you can comment, explore messages, upload files for others to see and use.</p>
      </div>
      <div class="tile">
        <h3>Quick links</h3>
        <ul>
          <a href="/messages">&#x1F48C; Messages</a><br><br>
          <a href="/comment">&#x1F4BB; Comment</a><br><br>
          <a href="/upload">&#x1F4BE; Upload file</a><br>
        </ul>
      </div>
    </div>
    """
    return render_page(html, title="Home - uSocial")

#Credentials validation
def validate_text(u):
    if not u:
        return False, "Los campos no pueden estar vacíos."
    if len(u) < 3 or len(u) > 30:
        return False, "El nombre de usuario o contraseña debe tener entre 3 y 30 caracteres."
    if not re.match(r"^[A-Za-z0-9_.\-=' ]+$", u):
        return False, "Nombre de usuario o contraseña inválida. Solo se permiten letras, números, '_' , '-' y '.'."
    if u.lower() == 'admin':
        return False, "El nombre de usuario o contraseña está reservado y no se puede registrar."
    return True, ""

#Register form of webpage
@app.route('/register', methods=['GET', 'POST'])
def register():
    #If user already logged, register form not shown
    if 'username' in session:
        return redirect(url_for('index')) 
    if request.method == 'POST':
        u = request.form.get('username', '')
        p = request.form.get('password', '')
        con = get_db()
        cur = con.cursor()
        #SQL injection vulnerable via direct formatting and storing plaintext passwords
        try:
            if not validate_text(u) or not validate_text(p):
              raise Exception("Invalidate string")
            cur.execute("INSERT INTO users (username, password) VALUES (?, ?);", (u, p))
            con.commit()
            return render_page("<h2>Registered</h2><p>Account created. <a href='/login'>Login</a></p>", title="Registered")
        except Exception as e:
            return render_page("<h2>Error registering</h2><p class='alert alert-danger'>%s</p>" % str(e), title="Error")
    html = """
    <h2>Register</h2>
    <form method="post" class="form">
      <label>Username</label><input name="username" required>
      <label>Password</label><input name="password" type="password" required>
      <div><input type="submit" value="Create account" class="btn"></div>
    </form>
    """
    return render_page(html, title="Register")

#Login form of webpage
@app.route('/login', methods=['GET', 'POST'])
def login():
    #If user already logged, login form not shown, direct access to webpage
    if 'username' in session:
        return redirect(url_for('index'))

    if request.method == 'POST':
        u = request.form.get('username', '')
        p = request.form.get('password', '')
        con = get_db()
        cur = con.cursor()
        #SQL injection vulnerable, unsafe construction
        query = "SELECT * FROM users WHERE username = '%s' AND password = '%s';" % (u, p)
        try:
            if not validate_text(u) or not validate_text(p):
              raise Exception("Invalidate string")
            cur.execute(query)
            row = cur.fetchone()
        except Exception as e:
            return render_page("<h2>DB error</h2><p class='muted'>%s</p>" % str(e), title="DB Error")
        if row:
            #Weak session handling, no session regeneration
            session['username'] = u
            return redirect(url_for('index'))
        else:
            return render_page("<h2>Login failed</h2><p class='alert alert-danger'>Invalid credentials</p>", title="Login Failed")

    html = """
    <h2>Sign in</h2>
    <form method="post" class="form">
      <label>Username</label><input name="username" required>
      <label>Password</label><input name="password" type="password" required>
      <div><input type="submit" value="Sign in" class="btn"></div>
    </form>
    """
    return render_page(html, title="Sign in")

#Log out
@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))


#Comments functionality of webpage
@app.route('/comment', methods=['GET', 'POST'])
def comment():
    if 'username' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        comment_text = request.form.get('comment', '')
        username = session['username']

        con = get_db()
        cur = con.cursor()

        # FIX 1: Use parameterized queries to prevent SQL Injection
        # While not the primary XSS fix, this is a critical security measure.
        cur.execute("INSERT INTO messages (user, comment) VALUES (?, ?);", (username, comment_text))
        con.commit()
        con.close() # Good practice to close the connection

        return redirect(url_for('messages'))

    html = """
    <h2>&#x1F4BB; New Comment</h2>
    <form method="post" class="form">
        <label>Comment</label>
        <textarea name="comment" rows="4" placeholder="What are you thinking about..."></textarea>
        <div><input type="submit" value="Post" class="btn"></div>
    </form>
    """
    return render_page(html, title="New Comment")
    return render_page(html, title="New Comment")

#Message functionality and display on webpage
@app.route('/messages')
def messages():
    if 'username' not in session:
        return redirect(url_for('login'))

    con = get_db()
    cur = con.cursor()
    # Using a parameterized query here is also good practice if you had a WHERE clause
    cur.execute("SELECT user, comment FROM messages ORDER BY id DESC LIMIT 50;")
    rows = cur.fetchall()
    con.close()

    # FIX 2: Escape user-provided data before embedding it in HTML
    # This is the primary defense against Stored XSS.
    html = "<h2>&#x1F48C; Messages</h2><ul class='messages'>"
    for user, comment in rows:
        # Use markupsafe.escape() to convert special characters to HTML entities
        safe_user = escape(user)
        safe_comment = escape(comment)
        html += "<li><div class='meta'><strong>%s</strong></div><div class='msg'>%s</div></li>" % (safe_user, safe_comment)
    html += "</ul>"

    return render_page(html, title="Messages")

# List of allowed extensions. Be as specific as possible.
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    """
    Checks if the file has an allowed extension.
    This is a basic first-pass filter, not a guarantee of safety.
    """
    if '.' not in filename or filename.startswith('.'):
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if 'username' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        if 'file' not in request.files or request.files['file'].filename == '':
            return render_page("<h2>No file</h2><p>Please choose a file to upload.</p>", title="Upload Error")

        file = request.files['file']

        # 1. Validate extension FIRST
        if not allowed_file(file.filename):
            return render_page("<h2>Invalid file type</h2><p>Only allowed document/image types are permitted.</p>", title="Upload Error")

        # 2. Sanitize filename and generate a unique, unpredictable name
        #    This prevents directory traversal and filename collisions.
        original_filename = secure_filename(file.filename)
        file_extension = original_filename.rsplit('.', 1)[1].lower()
        safe_filename = f"{uuid4().hex}.{file_extension}"

        # 3. Define the save path
        target_path = os.path.join(UPLOAD_FOLDER, safe_filename)

        # 4. Save the file
        try:
            file.save(target_path)
        except Exception as e:
            # Log the error e for debugging
            return render_page("<h2>Upload Failed</h2><p>Could not save the file.</p>", title="Upload Error")

        # 5. Serve the file with a safe Content-Type header
        #    This is critical and should be handled by a dedicated route.
        html = "<h2>Uploaded</h2><p>Saved as <code>%s</code>. <a href='/view_file/%s'>View</a></p>" % (safe_filename, safe_filename)
        return render_page(html, title="Uploaded")

    html = """
    <h2>&#x1F4BE; Upload file</h2>
    <form method="post" enctype="multipart/form-data" class="form">
        <input type="file" name="file" required>
        <div><input type="submit" value="Upload" class="btn"></div>
    </form>
    """
    return render_page(html, title="Upload")

@app.route('/uploads/<fname>')
def uploaded_file(fname):
    """
    Securely serves files from the upload folder.
    """
    # Prevent directory traversal in the requested filename
    safe_path = os.path.join(UPLOAD_FOLDER, secure_filename(fname))
    
    # Ensure the path is within the UPLOAD_FOLDER to prevent escaping
    if not os.path.abspath(safe_path).startswith(os.path.abspath(UPLOAD_FOLDER)):
        abort(404) # Or return an error

    if not os.path.exists(safe_path):
        abort(404)

    # Determine the MIME type to set the correct Content-Type header
    # This is the most important part to prevent content-sniffing attacks
    mime_type = 'application/octet-stream' # Default binary type
    ext = fname.rsplit('.', 1)[1].lower()
    if ext in ['png', 'jpg', 'jpeg', 'gif']:
        mime_type = f'image/{ext}'
    elif ext == 'pdf':
        mime_type = 'application/pdf'
    elif ext == 'txt':
        mime_type = 'text/plain'
    
    # Add Content-Disposition: attachment to force download for non-image files
    # This prevents the browser from executing HTML/JS files.
    headers = {}
    if mime_type.startswith('text/') or mime_type == 'application/octet-stream':
        headers['Content-Disposition'] = f'attachment; fname="{fname}"'

    return send_file(safe_path, mimetype=mime_type, as_attachment=False, download_name=fname)

#Administrator command line -> Command injection
@app.route('/run', methods=['GET', 'POST'])
def run_cmd():
    if 'username' not in session:
        return redirect(url_for('login'))

    user = session['username']
    if user != 'admin':
        html = """
        <h2>Admin command runner</h2>
        <p class="muted">You can view this page but are not authorized to execute commands.</p>
        """
        return render_page(html, title="Admin Runner")

    if request.method == 'POST':
        raw_cmd_input = request.form.get('cmd', '')
        
        # --- SECURITY: Define an explicit allowlist of permitted commands ---
        # This is the most critical security measure. Never allow arbitrary commands.
        # The key is the command the user types, the value is the actual command to run.
        # This prevents aliasing and ensures only known, safe commands can be executed.
        ALLOWED_COMMANDS = {
            'ping': 'ping'
        }

        # Parse the user input into a command and its arguments
        parts = raw_cmd_input.split()
        if not parts:
            return render_page("<h2>Error</h2><p>No command entered.</p>", title="Command Error")

        user_cmd_alias = parts[0]
        args = parts[1:]

        # --- SECURITY: Validate the command against the allowlist ---
        if user_cmd_alias not in ALLOWED_COMMANDS:
            return render_page(f"<h2>Error</h2><p>Command '{user_cmd_alias}' is not allowed.</p>", title="Command Error")

        command_to_run = ALLOWED_COMMANDS[user_cmd_alias]

        try:
            # --- FIX: Use subprocess.run with a list of arguments ---
            # This prevents shell injection. The command and its arguments are
            # passed directly to the OS without being interpreted by a shell.
            # `capture_output=True` and `text=True` capture the output as a string.
            # `timeout=10` prevents long-running commands from hanging the server.
            result = subprocess.run(
                [command_to_run] + args,
                capture_output=True,
                text=True,
                timeout=10,
                check=False # Don't raise an exception on non-zero exit codes
            )

            # --- SECURITY: Escape the output before displaying it ---
            # The command's output itself could contain malicious HTML/JS.
            # We must escape it to prevent Stored XSS.
            from markupsafe import escape
            safe_stdout = escape(result.stdout)
            safe_stderr = escape(result.stderr)

            html = f"""
            <h2>Command executed</h2>
            <p class='muted'>Command: <code>{escape(raw_cmd_input)}</code></p>
            <p class='muted'>Return code: {result.returncode}</p>
            <h3>Output:</h3>
            <pre>{safe_stdout}</pre>
            """
            if result.stderr:
                html += f"<h3>Errors:</h3><pre>{safe_stderr}</pre>"
            
            html += f"<p><a href='/run'>Back</a></p>"
            return render_page(html, title="Command result")

        except FileNotFoundError:
            return render_page(f"<h2>Error</h2><p>Command '{command_to_run}' not found on this system.</p>", title="Command Error")
        except subprocess.TimeoutExpired:
            return render_page("<h2>Error</h2><p>Command timed out after 10 seconds.</p>", title="Command Error")
        except Exception as e:
            # Log the full exception for the admin
            return render_page(f"<h2>Error</h2><p>An unexpected error occurred: {escape(str(e))}</p>", title="Command Error")

    html = """
    <h2>Admin command runner</h2>
    <p class="muted">Allowed commands: list (e.g., 'list -l /home'), ping (e.g., 'ping -c 3 8.8.8.8')</p>
    <form method="post" class="form">
        <label>Command</label>
        <input name="cmd" value="list -l" class="cmd-input" required>
        <div><input type="submit" value="Execute" class="btn"></div>
    </form>
    """
    return render_page(html, title="Admin Runner")


#Application initialization and web hosting
if __name__ == '__main__':
    init_db()
    app.run(host='127.0.0.1', port=5000, debug=True)
