from flask import Flask, render_template_string, request, redirect, url_for, session
import sqlite3
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = "supersecretkey"

OWNER_PHONE = "254704811230"

# ---------- DATABASE ----------

def init_db():
    conn = sqlite3.connect('taxi.db')
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS drivers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS rides (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            phone TEXT,
            pickup TEXT,
            destination TEXT,
            fare INTEGER,
            status TEXT,
            driver TEXT,
            created_at TEXT
        )
    ''')

    c.execute("SELECT * FROM drivers WHERE username='driver'")
    if not c.fetchone():
        c.execute("INSERT INTO drivers (username, password) VALUES ('driver', '1234')")

    conn.commit()
    conn.close()

init_db()

# ---------- FARE CALCULATOR ----------

def calculate_fare(pickup, destination):
    base_fare = 200
    distance_estimate = (len(pickup) + len(destination)) % 10 + 2
    return base_fare + distance_estimate * 50

# ---------- WHATSAPP ALERT ----------

def send_whatsapp_alert(name, phone, pickup, destination, fare):
    """
    Opens WhatsApp with a pre-filled message to notify you instantly.
    Works without paid APIs.
    """

    if OWNER_PHONE == "":
        return ""

    message = f"NEW TAXI REQUEST!%0AName: {name}%0APhone: {phone}%0APickup: {pickup}%0ADestination: {destination}%0AFare: KES {fare}"

    whatsapp_url = f"https://wa.me/{OWNER_PHONE}?text={message}"

    return whatsapp_url

# ---------- CUSTOMER PAGE ----------

customer_page = """
<!DOCTYPE html>
<html>
<head>
<title>QuickTaxi</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:Arial;background:#0f172a;padding:20px;color:white}
.box{max-width:500px;margin:auto;background:white;color:black;padding:25px;border-radius:12px}
h1{text-align:center}
input,button{width:100%;padding:14px;margin-top:12px;border-radius:8px;border:1px solid #ddd}
button{background:#111;color:white;font-weight:bold;border:none}
</style>
</head>
<body>
<div class="box">
<h1>🚕 QuickTaxi</h1>
<form method="POST">
<input name="name" placeholder="Your Name" required>
<input name="phone" placeholder="Phone Number" required>
<input name="pickup" placeholder="Pickup Location" required>
<input name="destination" placeholder="Destination" required>
<button>Request Ride</button>
</form>
<p style="text-align:center;margin-top:15px">Fast • Safe • Professional</p>
</div>
</body>
</html>
"""

@app.route('/', methods=['GET','POST'])
def request_ride():
    if request.method == 'POST':
        fare = calculate_fare(request.form['pickup'], request.form['destination'])

        name = request.form['name']
        phone = request.form['phone']
        pickup = request.form['pickup']
        destination = request.form['destination']

        conn = sqlite3.connect('taxi.db')
        c = conn.cursor()

        c.execute("""
        INSERT INTO rides (name, phone, pickup, destination, fare, status, driver, created_at)
        VALUES (?, ?, ?, ?, ?, 'Waiting', 'Unassigned', ?)
        """, (
            name, phone, pickup, destination, fare,
            datetime.now().strftime("%Y-%m-%d %H:%M")
        ))

        conn.commit()
        conn.close()

        whatsapp_link = send_whatsapp_alert(name, phone, pickup, destination, fare)

        alert_button = ""
        if whatsapp_link:
            alert_button = f"""
            <br><br>
            <a href='{whatsapp_link}' target='_blank'>
                <button style='padding:15px;background:green;color:white;border:none;border-radius:8px;'>
                Send WhatsApp Alert
                </button>
            </a>
            """

        return f"""
        <div style='text-align:center;font-family:Arial;'>
        <h2>✅ Ride Confirmed!</h2>
        <h3>Estimated Fare: KES {fare}</h3>
        <p>Driver will call you shortly.</p>
        {alert_button}
        <br><br>
        <a href='/'>Book Another Ride</a>
        </div>
        """

    return render_template_string(customer_page)

# ---------- DRIVER LOGIN ----------

login_page = """
<h2>Driver Login</h2>
<form method='POST'>
<input name='username' placeholder='Username'>
<input name='password' placeholder='Password' type='password'>
<button>Login</button>
</form>
"""

@app.route('/driver-login', methods=['GET','POST'])
def driver_login():
    if request.method == 'POST':
        conn = sqlite3.connect('taxi.db')
        c = conn.cursor()

        c.execute("SELECT * FROM drivers WHERE username=? AND password=?",
                  (request.form['username'], request.form['password']))

        driver = c.fetchone()
        conn.close()

        if driver:
            session['driver'] = request.form['username']
            return redirect('/driver')
        else:
            return "Login Failed"

    return render_template_string(login_page)

# ---------- DRIVER DASHBOARD ----------

@app.route('/driver')
def driver_dashboard():
    if 'driver' not in session:
        return redirect('/driver-login')

    conn = sqlite3.connect('taxi.db')
    c = conn.cursor()

    c.execute("SELECT * FROM rides ORDER BY id DESC")
    rides = c.fetchall()

    conn.close()

    html = """
    <h1>🚖 Welcome {{driver}}</h1>
    <meta http-equiv="refresh" content="8">

    {% for ride in rides %}
    <div style='border:1px solid #ddd;padding:15px;margin:15px;border-radius:10px;'>
        <b>Fare:</b> KES {{ride[5]}} <br>
        <b>Customer:</b> {{ride[1]}} <br>
        <b>Phone:</b> <a href='tel:{{ride[2]}}'>Call Customer</a> <br>
        <b>Pickup:</b> {{ride[3]}} <br>
        <b>Destination:</b> {{ride[4]}} <br>
        <b>Status:</b> {{ride[6]}} <br><br>
        
        {% if ride[6] == 'Waiting' %}
            <a href='/accept/{{ride[0]}}'>✅ Accept</a>
        {% elif ride[6] == 'Accepted' %}
            <a href='/complete/{{ride[0]}}'>🏁 Complete</a>
        {% endif %}
    </div>
    {% endfor %}
    """

    return render_template_string(html, rides=rides, driver=session['driver'])

# ---------- ACCEPT ----------

@app.route('/accept/<int:ride_id>')
def accept_ride(ride_id):
    if 'driver' not in session:
        return redirect('/driver-login')

    conn = sqlite3.connect('taxi.db')
    c = conn.cursor()

    c.execute("UPDATE rides SET status='Accepted', driver=? WHERE id=?",
              (session['driver'], ride_id))

    conn.commit()
    conn.close()

    return redirect('/driver')

# ---------- COMPLETE ----------

@app.route('/complete/<int:ride_id>')
def complete_ride(ride_id):
    if 'driver' not in session:
        return redirect('/driver-login')

    conn = sqlite3.connect('taxi.db')
    c = conn.cursor()

    c.execute("UPDATE rides SET status='Completed' WHERE id=?", (ride_id,))

    conn.commit()
    conn.close()

    return redirect('/driver')

# ---------- ADMIN PANEL ----------

@app.route('/admin')
def admin_panel():
    conn = sqlite3.connect('taxi.db')
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM rides")
    total = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM rides WHERE status='Completed'")
    completed = c.fetchone()[0]

    c.execute("SELECT SUM(fare) FROM rides WHERE status='Completed'")
    revenue = c.fetchone()[0] or 0

    conn.close()

    return f"""
    <h1>📊 Admin Dashboard</h1>
    <h2>Total Trips: {total}</h2>
    <h2>Completed Trips: {completed}</h2>
    <h2>Revenue: KES {revenue}</h2>
    <br>
    <p><b>TIP:</b> Add your phone number inside the code to enable WhatsApp alerts.</p>
    <a href='/driver-login'>Driver Login</a>
    """

# ---------- RUN ----------

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5050)
