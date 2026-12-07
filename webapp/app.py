import os
import secrets
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv
from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

CLIENT_ID = os.getenv("YANDEX_CLIENT_ID", "вставьте_client_id")
CLIENT_SECRET = os.getenv("YANDEX_CLIENT_SECRET", "вставьте_client_secret")
REDIRECT_URI = os.getenv("YANDEX_REDIRECT_URI", "")

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")

AUTHORIZE_URL = "https://oauth.yandex.ru/authorize"
TOKEN_URL = "https://oauth.yandex.ru/token"
USERINFO_URL = "https://login.yandex.ru/info?format=json"
AVATAR_URL = "https://avatars.yandex.net/get-yapic/{avatar_id}/islands-200"

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)


def get_current_user():
    user = session.get("user")
    if not user:
        return None

    if "first_name" in user:
        return user

    name = user.get("name") or "Пользователь"
    parts = name.split(" ", 1)
    user = {
        "first_name": parts[0],
        "last_name": parts[1] if len(parts) > 1 else "",
        "avatar_id": user.get("avatar_id"),
        "avatar_url": user.get("avatar_url"),
    }
    session["user"] = user
    return user


@app.route("/")
def index():
    return render_template("index.html", user=get_current_user())


@app.route("/login")
def login():
    if not CLIENT_ID or CLIENT_ID.startswith("вставьте"):
        return (
            "Яндекс OAuth не настроен. Укажи YANDEX_CLIENT_ID и YANDEX_CLIENT_SECRET "
            "в .env или в начале app.py и перезапусти сервер.",
            500,
        )

    redirect_uri = REDIRECT_URI or url_for("callback", _external=True)
    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    session["oauth_redirect_uri"] = redirect_uri

    params = {
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": redirect_uri,
        "state": state,
    }
    return redirect(AUTHORIZE_URL + "?" + urlencode(params))


@app.route("/callback")
def callback():
    code = request.args.get("code")
    state = request.args.get("state")
    redirect_uri = session.pop("oauth_redirect_uri", None) or url_for(
        "callback", _external=True
    )

    if not code or state != session.pop("oauth_state", None):
        return redirect(url_for("index"))

    try:
        token_response = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "redirect_uri": redirect_uri,
            },
            timeout=10,
        )
        token_response.raise_for_status()
        access_token = token_response.json()["access_token"]

        info_response = requests.get(
            USERINFO_URL,
            headers={"Authorization": f"OAuth {access_token}"},
            timeout=10,
        )
        info_response.raise_for_status()
        info = info_response.json()
    except (requests.RequestException, KeyError, ValueError):
        return redirect(url_for("index"))

    avatar_id = info.get("default_avatar_id")
    avatar_url = None
    if avatar_id and not info.get("is_avatar_empty"):
        avatar_url = AVATAR_URL.format(avatar_id=avatar_id)

    session["user"] = {
        "first_name": info.get("first_name") or info.get("display_name") or "Пользователь",
        "last_name": info.get("last_name") or "",
        "avatar_id": avatar_id,
        "avatar_url": avatar_url,
    }
    return redirect(url_for("index"))


@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", use_reloader=False)
