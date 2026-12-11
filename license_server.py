import os
import random
import string
import sqlite3
import requests
from flask import Flask, request, jsonify, redirect

# Configuration
TELEGRAM_BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "")
PAYMENT_GATEWAY_URL = "https://your-payment-gateway-link.com"  # e.g., Cashfree / Razorpay / UPI link
APP_DEEP_LINK_SCHEME = "swayam://activate"

app = Flask(__name__)

# --- Database Setup ---
def init_db():
    conn = sqlite3.connect("licenses.db")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS codes (
                    code TEXT PRIMARY KEY,
                    is_active INTEGER DEFAULT 1,
                    device_id TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )''')
    conn.commit()
    conn.close()

init_db()

def send_telegram_msg(message):
    if TELEGRAM_BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN":
        print(f"[Telegram Bot Notification]: {message}")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"Telegram notification error: {e}")

# --- API Endpoints ---

@app.route("/generate_code", methods=["GET", "POST"])
def generate_code_api():
    """Generates a random 6-digit code"""
    code = ''.join(random.choices(string.digits, k=6))
    conn = sqlite3.connect("licenses.db")
    c = conn.cursor()
    c.execute("INSERT INTO codes (code, is_active) VALUES (?, 1)", (code,))
    conn.commit()
    conn.close()
    return jsonify({"status": "success", "code": code})

@app.route("/verify", methods=["GET"])
def verify_code():
    """Verifies a 6-digit code and registers the device ID"""
    code = request.args.get("code")
    device_id = request.args.get("device_id", "UNKNOWN_DEVICE")

    if not code or len(code) != 6:
        return jsonify({"valid": False, "message": "Invalid 6-digit code format."}), 400

    conn = sqlite3.connect("licenses.db")
    c = conn.cursor()
    c.execute("SELECT is_active, device_id FROM codes WHERE code = ?", (code,))
    row = c.fetchone()

    if not row:
        conn.close()
        return jsonify({"valid": False, "message": "Code not found."}), 404

    is_active, registered_device = row

    if is_active == 0:
        conn.close()
        return jsonify({"valid": False, "message": "Code has been revoked/used."}), 403

    # Bind code to device_id if not already bound
    if registered_device is None:
        c.execute("UPDATE codes SET device_id = ? WHERE code = ?", (device_id, code))
        conn.commit()
        # Send Telegram notification
        msg = f"<b>🎉 New Device Registration!</b>\n<b>Device ID:</b> <code>{device_id}</code>\n<b>Code:</b> <code>{code}</code>"
        send_telegram_msg(msg)
    elif registered_device != device_id:
        conn.close()
        return jsonify({"valid": False, "message": "Code is bound to another device."}), 403

    conn.close()
    return jsonify({"valid": True, "message": "Registration successful!", "device_id": device_id})

@app.route("/revoke", methods=["POST"])
def revoke_code():
    """Revokes a 6-digit code"""
    data = request.json or {}
    code = data.get("code")
    if not code:
        return jsonify({"status": "error", "message": "Missing code"}), 400

    conn = sqlite3.connect("licenses.db")
    c = conn.cursor()
    c.execute("UPDATE codes SET is_active = 0 WHERE code = ?", (code,))
    conn.commit()
    conn.close()

    send_telegram_msg(f"<b>🚫 Code Revoked:</b> <code>{code}</code>")
    return jsonify({"status": "success", "message": f"Code {code} revoked."})

@app.route("/payment_success", methods=["GET"])
def payment_success():
    """Redirect target after successful payment on web"""
    code = ''.join(random.choices(string.digits, k=6))
    conn = sqlite3.connect("licenses.db")
    c = conn.cursor()
    c.execute("INSERT INTO codes (code, is_active) VALUES (?, 1)", (code,))
    conn.commit()
    conn.close()

    # Redirect back to Android App via Deep Link
    deep_link = f"{APP_DEEP_LINK_SCHEME}?code={code}"
    return f"""
    <html>
        <head>
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <style>
                body {{ font-family: sans-serif; text-align: center; padding: 40px 20px; background: #121212; color: #fff; }}
                .code {{ font-size: 32px; font-weight: bold; color: #ff9800; letter-spacing: 4px; margin: 20px 0; }}
                .btn {{ display: inline-block; padding: 12px 24px; background: #ff9800; color: #000; font-weight: bold; text-decoration: none; border-radius: 8px; }}
            </style>
        </head>
        <body>
            <h2>Payment Successful!</h2>
            <p>Your 6-digit activation code is:</p>
            <div class="code">{code}</div>
            <a href="{deep_link}" class="btn">Open App & Activate</a>
            <script>
                setTimeout(function() {{ window.location.href = "{deep_link}"; }}, 1500);
            </script>
        </body>
    </html>
    """

if __name__ == "__main__":
    print("Starting License & Registration Server on port 5000...")
    app.run(host="0.0.0.0", port=5000)
