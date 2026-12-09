import hashlib
import ipaddress
import json
import os
import re
import socket
import sqlite3
import subprocess
from urllib.parse import urlparse, urlunparse

import requests
from flask import Flask, request

app = Flask(__name__)

# Secreto escrito en el código (llave de ejemplo oficial de AWS, no es real)
AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET_ACCESS_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
DB_PASSWORD = "admin123"

_PBKDF2_ROUNDS = 600_000
_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)"
    r"(?:\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*$"
)


def _is_blocked_ip(ip):
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        not ip.is_global
        or ip.is_multicast
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_unspecified
    )


def _resolved_addresses(hostname):
    try:
        return [ipaddress.ip_address(hostname)]
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return None
    addresses = []
    for info in infos:
        try:
            addresses.append(ipaddress.ip_address(info[4][0]))
        except ValueError:
            return None
    return addresses or None


def _valid_ping_host(host):
    if not isinstance(host, str) or any(ch in host for ch in "\r\n\t"):
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return _HOSTNAME_RE.fullmatch(host) is not None


def _safe_http_url(raw):
    if not isinstance(raw, str) or any(ch in raw for ch in "\r\n\t\\"):
        return None
    try:
        parsed = urlparse(raw.strip())
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None
    if "%" in parsed.netloc:
        return None
    hostname = parsed.hostname
    addresses = _resolved_addresses(hostname)
    if not addresses or any(_is_blocked_ip(ip) for ip in addresses):
        return None
    if ":" in hostname:
        host_for_netloc = f"[{hostname}]"
    else:
        host_for_netloc = hostname
    netloc = f"{host_for_netloc}:{port}" if port else host_for_netloc
    return urlunparse(
        (parsed.scheme, netloc, parsed.path or "/", parsed.params, parsed.query, "")
    )


def server_settings():
    host = os.environ.get("FLASK_HOST", "127.0.0.1") or "127.0.0.1"
    debug = os.environ.get("FLASK_DEBUG", "").lower() in {"1", "true", "yes"}
    return host, debug


@app.route("/user")
def get_user():
    user_id = request.args.get("id")
    if not user_id:
        return "Missing id", 400
    conn = sqlite3.connect("users.db")
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        return str(cursor.fetchall())
    finally:
        conn.close()


@app.route("/ping")
def ping():
    host = request.args.get("host")
    if not _valid_ping_host(host):
        return "Invalid host", 400
    try:
        return subprocess.check_output(
            ["ping", "-c", "1", "-W", "2", "--", host],
            shell=False,
            timeout=5,
        )
    except subprocess.TimeoutExpired:
        return "Ping timed out", 504
    except subprocess.CalledProcessError as exc:
        return exc.output or b"Ping failed", 502


@app.route("/calc")
def calc():
    # Uso de eval con entrada del usuario
    expr = request.args.get("expr")
    return str(eval(expr))


@app.route("/load", methods=["POST"])
def load():
    try:
        return str(json.loads(request.data))
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
        return "Invalid JSON", 400


@app.route("/fetch")
def fetch():
    safe_url = _safe_http_url(request.args.get("url"))
    if safe_url is None:
        return "Invalid url", 400
    try:
        response = requests.get(
            safe_url,
            timeout=5,
            verify=True,
            allow_redirects=False,
        )
    except requests.RequestException:
        return "Fetch failed", 502
    return response.text


def hash_password(password):
    if not isinstance(password, str):
        raise TypeError("password must be a string")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ROUNDS,
    )
    return f"pbkdf2_sha256${_PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


if __name__ == "__main__":
    host, debug = server_settings()
    app.run(host=host, debug=debug)
