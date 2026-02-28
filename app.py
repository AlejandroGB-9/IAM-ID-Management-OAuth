# Core imports

import os
import sqlite3
import json
import re
import sqlite3
import hashlib
from markupsafe import escape
from datetime import datetime
from flask import Flask, request, redirect, url_for, render_template_string
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from oauthlib.oauth2 import WebApplicationClient
import requests
from dotenv import load_dotenv

# Internal imports
from db import init_db, init_app
from user import User

# Configuration
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", None)
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", None)
GOOGLE_DISCOVERY_URL = ("https://accounts.google.com/.well-known/openid-configuration")

app = Flask(__name__)
app.secret_key = os.environ.get("APP_SECRET_KEY") or os.urandom(50)
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
app.config['DB_PATH'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sqlite_db.db')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

with app.app_context():
    try:
        init_db()
        print("Database initialized successfully!")
    except sqlite3.OperationalError as e:
        print(f"Error initializing database: {e}")

# User session managemenent
login_manager = LoginManager()
login_manager.init_app(app)

# OAuth 2 client setup
client = WebApplicationClient(GOOGLE_CLIENT_ID)

# Flask-Login helper to retrieve a user from our db
@login_manager.user_loader
def load_user(user_id):
    return User.get(user_id)

# HTML for webpage serving and creation
BASE_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{{ title or "AdollaSocial" }}</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <header class="site-header">
    <div class="wrap">
      <div class="brand">
        <div class="brand-text">
          <div class="title">&#x1F5FC; AdollaSocial</div>
          <div class="subtitle">A social app under development</div>
        </div>
      </div>

      {% if current_user.is_authenticated %}
        <nav class="top-nav">
          <a href="/">Home</a>
          <a href="/messages">Messages</a>
          <a href="/comment">Comment</a>
          <a href="/upload">Uploads</a>
          <!-- <a href="/run">Admin</a> -->
        </nav>
        <div class="user-area">
          <div class="badge">Signed in as <strong>{{ current_user.name }}</strong></div>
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
      <span>AdollaSocial — a social app for people</span>
    </div>
  </footer>
</body>
</html>
"""

def get_google_provider_cfg():
    return requests.get(GOOGLE_DISCOVERY_URL).json()

def render_page(content, title=None):
    return render_template_string(BASE_HTML, content=content, title=title)

@app.route('/')
def index():
    if not current_user.is_authenticated:
        return redirect(url_for('login'))

    html = """
    <h1>Welcome to AdollaSocial &#x1F44B;!</h1>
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
    return render_page(html, title="Home - AdollaSocial")

def validate_text(u):
    if not u:
        return False, "Los campos no pueden estar vacíos."
    if len(u) < 3 or len(u) > 30:
        return False, "El nombre de usuario o contraseña debe tener entre 3 y 30 caracteres."
    if not re.match(r"^[A-Za-z0-9_.\-=' ]+$", u):
        return False, "Nombre de usuario o contraseña inválida. Solo se permiten letras, números, '_' , '-' y '.'."
    return True, ""

@app.route('/register', methods=['GET','POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index')) 
    if request.method == 'POST':
        e = request.form.get('email', '')
        u = request.form.get('username', '')
        i = hashlib.sha512(u.encode('utf-8')).hexdigest().encode('utf-8')[:16].decode('utf-8', 'ignore')
        p = request.form.get('password', '')
        passwd = hashlib.sha512((i + p).encode('utf-8')).hexdigest()
        try:
            if not validate_text(u) or not validate_text(p):
              raise Exception("Invalidate string")
            user = User(id_=i, name=u, email=e)
            if not User.get(i):
                User.create(i, u, e, passwd)
                logout_user()
            return render_page("<h2>Registered</h2><p>Account created. <a href='/login'>Login</a></p>", title="Registered")
        except Exception as e:
            return render_page("<h2>Error registering</h2><p class='alert alert-danger'>%s</p>" % str(e), title="Error")
    
    html = """
    <h2>Register</h2>
    <form method="post" class="form">
        <label>Email</label><input name="email" required>
        <label>Username</label><input name="username" required>
        <label>Password</label><input name="password" type="password" required>
        <div><input type="submit" value="Create account" class="btn"></div>
        </br>
        <button class="google-btn" onclick="location.href='/login?google=1'"> <img src="/static/google-icon.svg" alt="Google icon" class="g-icon"> <span>Sign in with Google</span> </button>
    </form>
    """
    return render_page(html, title="Register")

@app.route('/login', methods=['GET','POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.args.get("google") == "1":
        # Find out what URL to hit for Google login
        google_provider_cfg = get_google_provider_cfg()
        authorization_endpoint = google_provider_cfg["authorization_endpoint"]
        # Use library to construct the request for Google login and provide scopes that let you retrieve user's profile from Google
        request_uri = client.prepare_request_uri(
            authorization_endpoint,
            redirect_uri=request.base_url + "/callback",
            scope=["openid", "email", "profile"],
        )
        return redirect(request_uri)

    if request.method == 'POST':
        login_type = request.form.get("login_type")
        if login_type == "password":
            u = request.form.get('username', '')
            i = hashlib.sha512(u.encode('utf-8')).hexdigest().encode('utf-8')[:16].decode('utf-8', 'ignore')
            p = request.form.get('password', '')
            passwd = hashlib.sha512((i + p).encode('utf-8')).hexdigest()
            print("Creds are:" + "\nID: " + i + "\nUser: " + u + "\nPassword: " + passwd)
            try:
                user, verify = User.get_user(u)
                if not user:
                    return render_page("<h2>Login failed</h2><p class='alert alert-danger'></p>", title="Login Failed")
                if verify != passwd or user.id != i:
                    return render_page("<h2>Login failed</h2><p class='alert alert-danger'></p>", title="Login Failed")
                login_user(user)
                return redirect(url_for("index"))
            except Exception as e:
                return render_page("<h2>Login failed</h2><p class='alert alert-danger'></p>", title="Login Failed")

        elif login_type == "google":
            # Find out what URL to hit for Google login
            google_provider_cfg = get_google_provider_cfg()
            authorization_endpoint = google_provider_cfg["authorization_endpoint"]
            # Use library to construct the request for Google login and provide scopes that let retrieve user's profile from Google
            request_uri = client.prepare_request_uri(
                authorization_endpoint,
                redirect_uri=request.base_url + "/callback",
                scope=["openid", "email", "profile"],
            )
            return redirect(request_uri)

    html = """
    <h2>Sign in</h2>
    <form method="post" class="form">
        <input type="hidden" name="login_type" value="password">
        <label>Username</label><input name="username" required>
        <label>Password</label><input name="password" type="password" required>
        <input type="submit" value="Sign in" class="btn">
    </form>
    </br>
    <form method="post">
        <input type="hidden" name="login_type" value="google">
        <button class="google-btn">
            <img src="/static/google-icon.svg" class="g-icon">
            <span>Sign in with Google</span>
        </button>
    </form>
    """
    return render_page(html, title="Sign in")

@app.route("/login/callback")
def callback():
    #Get authorization code Google sent back to you
    code = request.args.get("code")
    
    #Find out what URL to hit to get tokens that allow you to ask for things on behalf of a user
    google_provider_cfg = get_google_provider_cfg()
    token_endpoint = google_provider_cfg["token_endpoint"]
    
    #Prepare and send a request to get tokens
    token_url, headers, body = client.prepare_token_request(
        token_endpoint,
        authorization_response=request.url,
        redirect_url=request.base_url,
        code=code
    )
    token_response = requests.post(
        token_url,
        headers=headers,
        data=body,
        auth=(GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET),
    )

    #Parse the tokens
    client.parse_request_body_response(json.dumps(token_response.json()))
    userinfo_endpoint = google_provider_cfg["userinfo_endpoint"]
    uri, headers, body = client.add_token(userinfo_endpoint)
    userinfo_response = requests.get(uri, headers=headers, data=body)
    if userinfo_response.json().get("email_verified"):
        unique_id = userinfo_response.json()["sub"]
        users_email = userinfo_response.json()["email"]
        users_name = userinfo_response.json()["given_name"]
    else:
        return render_page("<h2>Login failed</h2><p class='alert alert-danger'></p>", title="Login Failed"), 400

    #Create a user in your db with the information provided by Google
    i = hashlib.sha512(users_name.encode('utf-8')).hexdigest().encode('utf-8')[:16].decode('utf-8', 'ignore')
    passwd = hashlib.sha512((i + "Google").encode('utf-8')).hexdigest()

    user = User(
        id_=unique_id, name=users_name, email=users_email
    )

    #If not exists add it to the database.
    if not User.get(unique_id):
        User.create(unique_id, users_name, users_email, passwd)

    #Begin user session by logging the user in
    login_user(user)

    return redirect(url_for("index"))

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

@app.route('/comment', methods=['GET', 'POST'])
@login_required
def comment():
    if not current_user.is_authenticated:
        return redirect(url_for('login'))

    if request.method == 'POST':
        comment_text = request.form.get('comment', '')
        User.comment(current_user.name, comment_text)

        return redirect(url_for('comment'))

    html = """
    <h2>&#x1F4BB; New Comment</h2>
    <form method="post" class="form">
        <label>Comment</label>
        <textarea name="comment" rows="4" placeholder="What are you thinking about..."></textarea>
        <div><input type="submit" value="Post" class="btn"></div>
    </form>
    """
    return render_page(html, title="New Comment")

@app.route('/messages')
@login_required
def messages():
    if not current_user.is_authenticated:
        return redirect(url_for('login'))

    rows = User.retrieve_comments()

    html = "<h2>&#x1F48C; Messages</h2><ul class='messages'>"
    for user, comment in rows:
        safe_user = escape(user)
        safe_comment = escape(comment)
        html += "<li><div class='meta'><strong>%s</strong></div><div class='msg'>%s</div></li>" % (safe_user, safe_comment)
    html += "</ul>"

    return render_page(html, title="Messages")

ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    if '.' not in filename or filename.startswith('.'):
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    if not current_user.is_authenticated:
        return redirect(url_for('login'))

    if request.method == 'POST':
        if 'file' not in request.files or request.files['file'].filename == '':
            return render_page("<h2>No file</h2><p>Please choose a file to upload.</p>", title="Upload Error")

        file = request.files['file']

        if not allowed_file(file.filename):
            return render_page("<h2>Invalid file type</h2><p>Only allowed document/image types are permitted.</p>", title="Upload Error")

        original_filename = secure_filename(file.filename)
        file_extension = original_filename.rsplit('.', 1)[1].lower()
        safe_filename = f"{uuid4().hex}.{file_extension}"

        target_path = os.path.join(UPLOAD_FOLDER, safe_filename)

        try:
            file.save(target_path)
        except Exception as e:
            return render_page("<h2>Upload Failed</h2><p>Could not save the file.</p>", title="Upload Error")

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
@login_required
def uploaded_file(fname):

    if not current_user.is_authenticated:
        return redirect(url_for('login'))

    safe_path = os.path.join(UPLOAD_FOLDER, secure_filename(fname))
    
    if not os.path.abspath(safe_path).startswith(os.path.abspath(UPLOAD_FOLDER)):
        abort(404)

    if not os.path.exists(safe_path):
        abort(404)

    mime_type = 'application/octet-stream'
    ext = fname.rsplit('.', 1)[1].lower()
    if ext in ['png', 'jpg', 'jpeg', 'gif']:
        mime_type = f'image/{ext}'
    elif ext == 'pdf':
        mime_type = 'application/pdf'
    elif ext == 'txt':
        mime_type = 'text/plain'
    
    headers = {}
    if mime_type.startswith('text/') or mime_type == 'application/octet-stream':
        headers['Content-Disposition'] = f'attachment; fname="{fname}"'

    return send_file(safe_path, mimetype=mime_type, as_attachment=False, download_name=fname)

if __name__ == "__main__":
    app.run(ssl_context="adhoc", debug=True)

