import os
import sqlite3
import hashlib
import pickle
import subprocess
import requests
from flask import Flask, request

app = Flask(__name__)

# Secreto escrito en el código (llave de ejemplo oficial de AWS, no es real)
AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET_ACCESS_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
DB_PASSWORD = "admin123"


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
    # Inyección de comandos
    host = request.args.get("host")
    return subprocess.check_output("ping -c 1 " + host, shell=True)


@app.route("/calc")
def calc():
    # Uso de eval con entrada del usuario
    expr = request.args.get("expr")
    return str(eval(expr))


@app.route("/load", methods=["POST"])
def load():
    # Deserialización insegura
    return str(pickle.loads(request.data))


@app.route("/fetch")
def fetch():
    # Petición sin timeout y sin validar la URL (SSRF)
    url = request.args.get("url")
    return requests.get(url, verify=False).text


def hash_password(password):
    # Hash débil
    return hashlib.md5(password.encode()).hexdigest()


if __name__ == "__main__":
    # Modo debug expuesto
    app.run(host="0.0.0.0", debug=True)