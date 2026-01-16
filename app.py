

from flask import Flask, render_template, request, redirect, url_for, session, flash
from MultipleFiles import Appointment, Report_mode, user_login, Showappointment # Added Showappointment
import re
from datetime import datetime
import os
import matplotlib.pyplot as plt
import base64
from io import BytesIO
import uuid
import base64
import os
import os
from pymongo import MongoClient

# MongoDB connection using environment variable
uri = os.getenv("MONGO_URI")
client = MongoClient(uri)
db = client["Health_status_shower"]



app = Flask(__name__)
app.secret_key = 'your_secret_key_here' # Change this to a strong, random key

# Configure upload folder for reports
UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# --- Helper Functions (adapted from original files) ---

# MongoDB connection (can be centralized or kept in each module)
# For simplicity, let's assume each module handles its own connection as per original code.

# --- Routes ---

@app.route('/')
def index():
    if 'customer' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip()

        if not re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', email):
            flash("❌ Invalid email format.", 'error')
            return render_template('login.html')

        customer_collection = db["Customer"]
        customer = customer_collection.find_one({"email": email})

        if customer:
            session['customer'] = {
                'Patient_id': customer['Patient_id'],
                'Name': customer['Name'],
                'email': customer['email']
            }
            flash(f"✅ Welcome back, {customer['Name']} (ID: {customer['Patient_id']})", 'success')
            return redirect(url_for('dashboard'))
        else:
            flash("❌ No user found with this email. Please register.", 'error')
            return redirect(url_for('register_user', email=email))

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register_user():
    email_prefill = request.args.get('email', '')
    if request.method == 'POST':
        try:
            # Adapt user_login.new_user to accept form data
            name = request.form['name'].strip()
            email = request.form['email'].strip()
            contact_number = request.form['contact_number'].strip()
            gender = request.form['gender'].strip().upper()
            age = int(request.form['age'].strip())
            pincode = int(request.form['pincode'].strip())

            # Call the new_user function from user_login.py
            # We need to modify new_user to accept parameters instead of input()
            # For now, let's simulate its behavior or create a wrapper.
            # This is a significant change to user_login.py
            new_customer_data = user_login.create_new_user_web(
                name, email, contact_number, gender, age, pincode
            )

            session['customer'] = {
                'Patient_id': new_customer_data['Patient_id'],
                'Name': new_customer_data['Name'],
                'email': new_customer_data['email']
            }
            flash("✅ User record saved/updated successfully. Welcome!", 'success')
            return redirect(url_for('dashboard'))
        except ValueError as e:
            flash(f"❌ Error: {e}", 'error')
        except Exception as e:
            flash(f"❌ An unexpected error occurred during registration: {e}", 'error')

    return render_template('register.html', email_prefill=email_prefill)


@app.route('/dashboard')
def dashboard():
    if 'customer' not in session:
        flash("Please log in to access the dashboard.", 'warning')
        return redirect(url_for('login'))
    customer_name = session['customer']['Name']
    return render_template('dashboard.html', customer_name=customer_name)

@app.route('/report_mode', methods=['GET', 'POST'])
def report_mode():
    if 'customer' not in session:
        flash("Please log in to access report mode.", 'warning')
        return redirect(url_for('login'))

    if request.method == 'POST':
        if 'report_file' not in request.files:
            flash('No file part', 'error')
            return redirect(request.url)
        file = request.files['report_file']
        if file.filename == '':
            flash('No selected file', 'error')
            return redirect(request.url)
        if file and file.filename.endswith('.pdf'):
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
            file.save(filepath)

            try:
                report_text = Report_mode.extract_text_from_pdf(filepath)
                extracted_values = Report_mode.extract_medical_values(report_text)
                status_dict = Report_mode.check_health_simple(extracted_values)

                # Generate plots and encode them for HTML
                bar_chart_img = Report_mode.generate_bar_chart(extracted_values, status_dict)
                pie_chart_img = Report_mode.generate_pie_chart(status_dict)

                # ✅ Generate ring charts and pass them to the template
                ring_charts = Report_mode.generate_ring_charts(extracted_values, status_dict)

                return render_template(
                    'report_results.html',
                    extracted_values=extracted_values,
                    status_dict=status_dict,
                    bar_chart=bar_chart_img,
                    pie_chart=pie_chart_img,
                    ring_charts=ring_charts  # Pass PNG filenames
                )

            except Exception as e:
                flash(f"Error processing report: {e}", 'error')
                return redirect(url_for('report_mode'))
        else:
            flash('Invalid file type. Please upload a PDF.', 'error')
            return redirect(request.url)
    return render_template('report_upload.html')
# @app.route('/ring_results')
# def ring_results():
#     ring_charts = session.get('ring_chart_paths')
#     if not ring_charts:
#         flash("No ring chart data found. Please run a report first.", "warning")
#         return redirect(url_for('report_mode'))
#     return render_template('ring_results.html', ring_charts=ring_charts)


from MultipleFiles import Appointment
from datetime import datetime

# --- Appointment Flow Routes ---

@app.route('/appointment_mode')
def appointment_mode():
    if 'customer' not in session:
        flash("Please log in to book an appointment.", 'warning')
        return redirect(url_for('login'))

    # Step 1: Select specialization
    specializations = Appointment.get_specializations_for_web()
    return render_template('appointment_day_selection.html', specializations=specializations)

@app.route('/select_doctor', methods=['POST'])
def select_doctor():
    if 'customer' not in session:
        flash("Please log in first.", 'warning')
        return redirect(url_for('login'))

    spec_idx = int(request.form['spec_choice']) - 1
    specializations = Appointment.get_specializations_for_web()
    if not (0 <= spec_idx < len(specializations)):
        flash("Invalid specialization.", 'error')
        return redirect(url_for('appointment_mode'))

    selected_spec = specializations[spec_idx]
    session['selected_spec'] = selected_spec

    doctors = Appointment.get_doctors_for_web(selected_spec)
    if not doctors:
        flash("No doctors found for this specialization.", 'error')
        return redirect(url_for('appointment_mode'))

    return render_template('appointment_doctor_selection.html',
                           doctors=doctors, selected_spec=selected_spec)

@app.route('/select_date', methods=['POST'])
def select_date():
    if 'customer' not in session:
        flash("Please log in first.", 'warning')
        return redirect(url_for('login'))

    doctor_idx = int(request.form['doctor_choice']) - 1
    selected_spec = session.get('selected_spec')
    doctors = Appointment.get_doctors_for_web(selected_spec)
    if not (0 <= doctor_idx < len(doctors)):
        flash("Invalid doctor choice.", 'error')
        return redirect(url_for('appointment_mode'))

    selected_doc = doctors[doctor_idx]
    session['selected_doctor_id'] = selected_doc['doctor_id']
    session['selected_doctor_name'] = selected_doc['name']
    availability_text = selected_doc.get("availability", "")

    valid_dates = Appointment.get_valid_dates_for_doctor(availability_text)
    if not valid_dates:
        flash("No available dates left this month.", 'error')
        return redirect(url_for('appointment_mode'))

    return render_template('appointment_date_selection.html',
                           doctor_name=selected_doc['name'],
                           valid_dates=valid_dates)

@app.route('/select_slot', methods=['POST'])
def select_slot():
    if 'customer' not in session:
        flash("Please log in first.", 'warning')
        return redirect(url_for('login'))

    chosen_date = request.form['date_choice']
    session['chosen_date'] = chosen_date

    doctor_id = session.get('selected_doctor_id')
    doctor_name = session.get('selected_doctor_name')

    available_slots = Appointment.get_available_slots_web(doctor_id, chosen_date)
    if not available_slots:
        flash("No slots available on this date.", 'error')
        return redirect(url_for('appointment_mode'))

    return render_template('appointment_slot_selection.html',
                           doctor_name=doctor_name,
                           chosen_date=chosen_date,
                           available_slots=available_slots)

@app.route('/confirm_appointment', methods=['POST'])
def confirm_appointment():
    if 'customer' not in session:
        flash("Please log in first.", 'warning')
        return redirect(url_for('login'))

    patient_id = session['customer']['Patient_id']
    doctor_id = session.get('selected_doctor_id')
    doctor_name = session.get('selected_doctor_name')
    chosen_date = session.get('chosen_date')
    selected_slot = request.form['selected_slot']

    try:
        Appointment.book_appointment_web(patient_id, doctor_id, doctor_name, chosen_date, selected_slot)
        flash(f"✅ Appointment booked with Dr. {doctor_name} on {chosen_date} at {selected_slot}", 'success')
    except Exception as e:
        flash(f"❌ Error: {e}", 'error')

    # Clear session state
    session.pop('selected_spec', None)
    session.pop('selected_doctor_id', None)
    session.pop('selected_doctor_name', None)
    session.pop('chosen_date', None)

    return redirect(url_for('dashboard'))

# --- Show Appointments Route ---
@app.route('/show_appointments')
def show_appointments():
    if 'customer' not in session:
        flash("Please log in to view your appointments.", 'warning')
        return redirect(url_for('login'))

    patient_id = session['customer']['Patient_id']
    appointments = Showappointment.get_patient_appointments(patient_id)

    if not appointments:
        flash("You have no upcoming appointments.", 'info')
        return render_template('show_appointments.html', appointments=[])

    return render_template('show_appointments.html', appointments=appointments)


@app.route('/logout')
def logout():
    session.pop('customer', None)
    flash("👋 You have been logged out.", 'info')
    return redirect(url_for('login'))


if __name__ == '__main__':
    app.run(debug=True)


