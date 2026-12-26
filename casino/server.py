from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import sqlite3
import os
from datetime import datetime
import random
import requests

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'your-secret-key-change-this')

# Discord OAuth2 Configuration
DISCORD_CLIENT_ID = os.environ.get('DISCORD_CLIENT_ID', 'your-client-id')
DISCORD_CLIENT_SECRET = os.environ.get('DISCORD_CLIENT_SECRET', 'your-client-secret')
DISCORD_REDIRECT_URI = os.environ.get('DISCORD_REDIRECT_URI', 'http://localhost:8000/casino/callback')
DISCORD_API_BASE = 'https://discord.com/api/v10'

# Database path - same as bot
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "economy_system.db")

ROLE_CASINO_PLAYER_ID = 1518445676975067300

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn

def check_casino_access(user_id):
    """Check if user has active casino access"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT expire_time FROM active_effects WHERE user_id=? AND effect_type='casino_access'",
            (user_id,)
        )
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return False, "No casino access"
        
        try:
            expire = datetime.strptime(row['expire_time'], '%Y-%m-%d %H:%M:%S')
            if datetime.now() < expire:
                return True, "Access granted"
            else:
                return False, "Access expired"
        except:
            return False, "Invalid expiry"
    except Exception as e:
        print(f"[Casino] Access check error: {e}")
        return False, "Database error"

def get_user_balance(user_id):
    """Get user balance from database"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
        row = cursor.fetchone()
        conn.close()
        return row['balance'] if row else 1000
    except:
        return 1000

def update_user_balance(user_id, amount, reason="casino"):
    """Update user balance in database"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        cursor.execute("UPDATE users SET balance = MAX(0, balance + ?) WHERE user_id = ?", (amount, user_id))
        
        # Log to history
        if amount != 0:
            now_utc = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
            cursor.execute(
                "INSERT INTO user_balance_history (user_id, change_amount, reason, timestamp) VALUES (?, ?, ?, ?)",
                (user_id, amount, reason, now_utc)
            )
        
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"[Casino] Balance update error: {e}")
        return False

def get_username(user_id):
    """Get username from Discord API"""
    try:
        access_token = session.get('discord_token')
        if not access_token:
            return f"User_{user_id}"
        
        headers = {'Authorization': f'Bearer {access_token}'}
        response = requests.get(f'{DISCORD_API_BASE}/users/@me', headers=headers)
        if response.status_code == 200:
            user_data = response.json()
            return user_data.get('username', f"User_{user_id}")
        return f"User_{user_id}"
    except:
        return f"User_{user_id}"

# Discord OAuth2 Routes
@app.route('/casino/login')
def login():
    return redirect(f'https://discord.com/api/oauth2/authorize?client_id={DISCORD_CLIENT_ID}&redirect_uri={DISCORD_REDIRECT_URI}&response_type=code&scope=identify')

@app.route('/casino/callback')
def callback():
    code = request.args.get('code')
    if not code:
        return "❌ No code provided", 400
    
    # Exchange code for access token
    data = {
        'client_id': DISCORD_CLIENT_ID,
        'client_secret': DISCORD_CLIENT_SECRET,
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': DISCORD_REDIRECT_URI,
        'scope': 'identify'
    }
    headers = {'Content-Type': 'application/x-www-form-urlencoded'}
    response = requests.post('https://discord.com/api/oauth2/token', data=data, headers=headers)
    
    if response.status_code != 200:
        return f"❌ Failed to get access token: {response.text}", 400
    
    token_data = response.json()
    access_token = token_data.get('access_token')
    
    # Get user info
    user_headers = {'Authorization': f'Bearer {access_token}'}
    user_response = requests.get(f'{DISCORD_API_BASE}/users/@me', headers=user_headers)
    
    if user_response.status_code != 200:
        return "❌ Failed to get user info", 400
    
    user_data = user_response.json()
    user_id = int(user_data['id'])
    username = user_data.get('username', 'Unknown')
    
    # Store in session
    session['discord_token'] = access_token
    session['user_id'] = user_id
    session['username'] = username
    
    return redirect(url_for('casino_page'))

@app.route('/casino/logout')
def logout():
    session.clear()
    return redirect(url_for('casino_page'))

@app.route('/casino')
def casino_page():
    # Check if user is logged in
    user_id = session.get('user_id')
    username = session.get('username', 'Guest')
    
    if not user_id:
        # Show login page
        return render_template('login.html')
    
    # Check casino access
    has_access, message = check_casino_access(user_id)
    if not has_access:
        return render_template('no_access.html', message=message, username=username)
    
    # Get user data
    balance = get_user_balance(user_id)
    
    return render_template('index.html', user_id=user_id, balance=balance, username=username)

@app.route('/casino/api/balance')
def api_balance():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"error": "Not logged in"}), 401
    
    # Check access
    has_access, _ = check_casino_access(user_id)
    if not has_access:
        return jsonify({"error": "No casino access"}), 403
    
    balance = get_user_balance(user_id)
    return jsonify({"balance": balance})

@app.route('/casino/api/spin', methods=['POST'])
def api_spin():
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({"error": "Not logged in"}), 401
    
    data = request.get_json()
    bet = data.get('bet')
    
    if not bet:
        return jsonify({"error": "Missing bet parameter"}), 400
    
    try:
        bet = int(bet)
    except:
        return jsonify({"error": "Invalid bet amount"}), 400
    
    if bet <= 0:
        return jsonify({"error": "Bet must be positive"}), 400
    
    # Check access
    has_access, _ = check_casino_access(user_id)
    if not has_access:
        return jsonify({"error": "No casino access"}), 403
    
    # Check balance
    balance = get_user_balance(user_id)
    if balance < bet:
        return jsonify({"error": "Insufficient balance"}), 400
    
    # Deduct bet
    if not update_user_balance(user_id, -bet, "casino bet"):
        return jsonify({"error": "Failed to deduct bet"}), 500
    
    # Generate slot results
    symbols = ['🍒', '💎', '⭐', '7️⃣', '🔔', '🍀']
    result = [random.choice(symbols) for _ in range(3)]
    
    # Calculate winnings
    winnings = 0
    if result[0] == result[1] == result[2]:
        # 3 matching symbols
        winnings = bet * 10
    elif result[0] == result[1] or result[1] == result[2] or result[0] == result[2]:
        # 2 matching symbols
        winnings = bet * 2
    
    # Add winnings
    if winnings > 0:
        update_user_balance(user_id, winnings, "casino win")
    
    new_balance = get_user_balance(user_id)
    
    return jsonify({
        "result": result,
        "winnings": winnings,
        "new_balance": new_balance,
        "won": winnings > 0
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8000))
    app.run(host='0.0.0.0', port=port, debug=False)
