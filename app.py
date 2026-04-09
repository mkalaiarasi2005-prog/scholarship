from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
import random
import os
import smtplib
from email.mime.text import MIMEText

app = Flask(__name__)
app.secret_key = 'supersecretkey'

def init_db():
    conn = sqlite3.connect('scholarship.db')
    c = conn.cursor()
    # Create tables
    c.execute('''CREATE TABLE IF NOT EXISTS students
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, dob TEXT, email TEXT, password TEXT, phone TEXT, income TEXT, marks TEXT, certificate_no TEXT, income_cert_no TEXT, cert_end_date TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS scholarships
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, income_limit TEXT, min_marks TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, role TEXT)''')
    
    # Migration: add new columns if they don't exist (for existing DBs)
    existing_cols = [col[1] for col in c.execute('PRAGMA table_info(students)').fetchall()]
    for col_name in ['certificate_no', 'income_cert_no', 'cert_end_date']:
        if col_name not in existing_cols:
            c.execute(f'ALTER TABLE students ADD COLUMN {col_name} TEXT DEFAULT ""')
    conn.commit()
    
    # Seed default users
    try:
        c.execute("INSERT INTO users (username, password, role) VALUES ('admin', 'admin123', 'admin')")
        c.execute("INSERT INTO users (username, password, role) VALUES ('student', 'student123', 'student')")
        conn.commit()
    except sqlite3.IntegrityError:
        pass # Users already exist
    
    conn.close()

# Initialize DB on start
init_db()

@app.route('/')
def index():
    return render_template('index.html')


# Student Registration
@app.route('/register', methods=['POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        dob = request.form['dob']
        email = request.form['email']
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        phone = request.form['phone']
        income = request.form['income']
        marks = request.form['marks']
        certificate_no = request.form.get('certificate_no', '').strip()
        income_cert_no = request.form.get('income_cert_no', '').strip()
        cert_end_date = request.form.get('cert_end_date', '').strip()

        # Validate passwords match (only if password field is present)
        if password and password != confirm_password:
            flash("Passwords do not match!", "error")
            return redirect(url_for('index', _anchor='register'))

        # Server-side: validate income certificate end date
        if cert_end_date:
            from datetime import date
            try:
                exp_date = date.fromisoformat(cert_end_date)
                if exp_date < date.today():
                    flash("Income Certificate has expired! Please renew it before registering.", "error")
                    return redirect(url_for('index', _anchor='register'))
            except ValueError:
                flash("Invalid certificate end date format.", "error")
                return redirect(url_for('index', _anchor='register'))

        # Generate OTP
        otp = str(random.randint(100000, 999999))
        session['reg_data'] = {
            'name': name, 'dob': dob, 'email': email, 'password': password,
            'phone': phone, 'income': income, 'marks': marks,
            'certificate_no': certificate_no,
            'income_cert_no': income_cert_no,
            'cert_end_date': cert_end_date
        }
        session['reg_otp'] = otp
        
        # Email configuration (Requires env variables set)
        sender_email = os.environ.get('APP_EMAIL')
        sender_password = os.environ.get('APP_EMAIL_PASSWORD')
        
        email_sent = False
        if sender_email and sender_password:
            try:
                msg = MIMEText(f"Your Scholarship System OTP is: {otp}")
                msg['Subject'] = "Scholarship Registration OTP"
                msg['From'] = sender_email
                msg['To'] = email
                
                # Using Gmail SMTP by default
                server = smtplib.SMTP_SSL('smtp.gmail.com', 465)
                server.login(sender_email, sender_password)
                server.send_message(msg)
                server.quit()
                
                email_sent = True
                flash(f"OTP sent to {email} via Email.", "success")
            except Exception as e:
                flash(f"Email could not be sent ({e}). Mock OTP for testing: {otp}", "error")
        else:
            # Fallback if no Email credentials are set
            flash(f"Email sending not configured. Mock OTP for testing: {otp}", "success")
            
        return redirect(url_for('index', _anchor='verify_otp'))

# Verify OTP
@app.route('/verify_otp', methods=['POST'])
def verify_otp():
    if request.method == 'POST':
        entered_otp = request.form['otp']
        if 'reg_otp' in session and 'reg_data' in session:
            if entered_otp == session['reg_otp']:
                # Save to db
                data = session['reg_data']
                try:
                    conn = sqlite3.connect('scholarship.db')
                    c = conn.cursor()
                    c.execute("INSERT INTO students (name, dob, email, password, phone, income, marks, certificate_no, income_cert_no, cert_end_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (data['name'], data['dob'], data['email'], data['password'], data['phone'], data['income'], data['marks'], data.get('certificate_no', ''), data.get('income_cert_no', ''), data.get('cert_end_date', '')))
                    conn.commit()
                    conn.close()
                    flash("Student Registered Successfully! You can now login.", "success")
                    session.pop('reg_otp', None)
                    session.pop('reg_data', None)
                    return redirect(url_for('index', _anchor='login'))
                except Exception as e:
                    flash(f"Error registering student: {e}", "error")
                    return redirect(url_for('index', _anchor='register'))
            else:
                flash("Invalid OTP! Please try again.", "error")
                return redirect(url_for('index', _anchor='verify_otp'))
        else:
            flash("Session expired. Please register again.", "error")
            return redirect(url_for('index', _anchor='register'))


# Admin Scholarship Add
@app.route('/admin', methods=['POST'])
def admin():
    if request.method == 'POST':
        name = request.form['sname']
        income_limit = request.form['income']
        min_marks = request.form['marks']

        try:
            conn = sqlite3.connect('scholarship.db')
            c = conn.cursor()
            c.execute("INSERT INTO scholarships (name, income_limit, min_marks) VALUES (?, ?, ?)",
                      (name, income_limit, min_marks))
            conn.commit()
            conn.close()
            flash("Scholarship Added Successfully!", "success")
        except Exception as e:
            flash(f"Error adding scholarship: {e}", "error")

        return redirect(url_for('index'))


# Login Page
@app.route('/login', methods=['POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']

        conn = sqlite3.connect('scholarship.db')
        c = conn.cursor()
        
        # Check if it's a default user (admin/student)
        c.execute("SELECT * FROM users WHERE username=? AND password=? AND role=?", (username, password, role))
        user = c.fetchone()
        
        # If not found and role is student, try email-based login
        if not user and role == 'student':
            c.execute("SELECT * FROM students WHERE email=? AND password=?", (username, password))
            student = c.fetchone()
            if student:
                # Store student info in session
                session['student_id'] = student[0]
                session['student_name'] = student[1]
                session['role'] = 'student'
                conn.close()
                flash(f"Welcome {student[1]}!", "success")
                return redirect(url_for('student_dashboard'))
        
        conn.close()

        if user:
            session['role'] = role
            session['username'] = username
            flash(f"Logged in successfully as {role}!", "success")
            if role == 'admin':
                return redirect(url_for('index', _anchor='admin'))
            elif role == 'student':
                return redirect(url_for('index', _anchor='student_dashboard'))
        else:
            flash("Invalid credentials or role!", "error")
            return redirect(url_for('index', _anchor='login'))

        return redirect(url_for('index'))


# Student Dashboard
@app.route('/student/dashboard')
def student_dashboard():
    if 'student_id' not in session:
        flash("Please login first!", "error")
        return redirect(url_for('index', _anchor='login'))
    
    student_id = session['student_id']
    
    conn = sqlite3.connect('scholarship.db')
    c = conn.cursor()
    
    # Get student details
    c.execute("SELECT * FROM students WHERE id=?", (student_id,))
    student = c.fetchone()
    
    # Get all scholarships
    c.execute("SELECT * FROM scholarships")
    scholarships = c.fetchall()
    
    conn.close()
    
    if not student:
        flash("Student not found!", "error")
        return redirect(url_for('index'))
    
    # Student data: (id, name, dob, email, password, phone, income, marks)
    student_data = {
        'id': student[0],
        'name': student[1],
        'dob': student[2],
        'email': student[3],
        'phone': student[5],
        'income': int(student[6]),
        'marks': int(student[7])
    }
    
    # Check eligibility for each scholarship
    eligible_scholarships = []
    ineligible_scholarships = []
    
    for scholarship in scholarships:
        # Scholarship data: (id, name, income_limit, min_marks)
        scholarship_data = {
            'id': scholarship[0],
            'name': scholarship[1],
            'income_limit': int(scholarship[2]),
            'min_marks': int(scholarship[3])
        }
        
        # Check eligibility: income <= limit AND marks >= minimum
        if student_data['income'] <= scholarship_data['income_limit'] and student_data['marks'] >= scholarship_data['min_marks']:
            eligible_scholarships.append(scholarship_data)
        else:
            reasons = []
            if student_data['income'] > scholarship_data['income_limit']:
                reasons.append(f"Income {student_data['income']} exceeds limit {scholarship_data['income_limit']}")
            if student_data['marks'] < scholarship_data['min_marks']:
                reasons.append(f"Marks {student_data['marks']} below minimum {scholarship_data['min_marks']}")
            scholarship_data['reasons'] = reasons
            ineligible_scholarships.append(scholarship_data)
    
    return render_template('student_dashboard.html', 
                         student=student_data, 
                         eligible=eligible_scholarships, 
                         ineligible=ineligible_scholarships)


# Logout
@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully!", "success")
    return redirect(url_for('index'))


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
