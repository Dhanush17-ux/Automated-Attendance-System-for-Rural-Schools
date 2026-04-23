import streamlit as st
import sqlite3
import cv2
import face_recognition
import numpy as np
import pandas as pd
import plotly.express as px
from datetime import date
import time
import pyrebase

# ====================== PAGE CONFIG & CSS ======================
st.set_page_config(page_title="Smart Rural Attendance", page_icon="🏫", layout="wide")

def local_css():
    st.markdown("""
    <style>
    /* Main Background - Soft Grey */
    .stApp { background-color: #F4F5F7; }
    
    /* Headers - Dark Charcoal */
    h1 { color: #2D3748 !important; text-align: center; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; font-weight: 800;}
    h2, h3 { color: #4A5568 !important; font-weight: 600;}
    
    /* Upgraded Buttons - Slate Grey with Hover */
    .stButton>button { 
        background-color: #4A5568; 
        color: white; 
        border-radius: 8px; 
        font-weight: bold; 
        width: 100%; 
        transition: all 0.3s ease;
        border: none;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    .stButton>button:hover {
        background-color: #2D3748;
        transform: translateY(-2px);
        box-shadow: 0 6px 8px rgba(0,0,0,0.15);
    }
    
    /* Danger Button Override - Muted Red */
    button[kind="secondary"], button[type="secondary"] { background-color: #E53E3E !important; color: white !important; }
    button[kind="secondary"]:hover, button[type="secondary"]:hover { background-color: #C53030 !important; }
    
    /* Clean Sidebar - Slightly darker grey */
    [data-testid="stSidebar"] { background-color: #E2E8F0; border-right: 1px solid #CBD5E0;}
    
    /* Danger Zone Card - Soft red background with grey border */
    .danger-zone { 
        border: 1px solid #FC8181; 
        padding: 20px; 
        border-radius: 12px; 
        background-color: #FFF5F5; 
        box-shadow: 0 4px 6px rgba(0,0,0,0.05);
    }
    </style>
    """, unsafe_allow_html=True)

local_css()

# ====================== DATABASE SETUP (SQLite Offline-First) ======================
DB_FILE = "rural_attendance.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # Students Table
    c.execute('''CREATE TABLE IF NOT EXISTS students
                 (id TEXT PRIMARY KEY, class_name TEXT, name TEXT, roll_no TEXT)''')
    # Attendance Table
    c.execute('''CREATE TABLE IF NOT EXISTS attendance
                 (date TEXT, student_id TEXT, status TEXT, 
                 PRIMARY KEY(date, student_id))''')
    # Face Encodings Table
    c.execute('''CREATE TABLE IF NOT EXISTS face_encodings
                 (student_id TEXT PRIMARY KEY, encoding BLOB)''')
                 
    # Teachers Table for Registration
    c.execute('''CREATE TABLE IF NOT EXISTS teachers
                 (email TEXT PRIMARY KEY, password TEXT)''')
    # Automatically insert a default admin so you always have access
    c.execute("INSERT OR IGNORE INTO teachers (email, password) VALUES ('admin', 'admin')")
    
    conn.commit()
    conn.close()

init_db()

def get_db_connection():
    return sqlite3.connect(DB_FILE)

# ====================== SESSION STATE ======================
if 'logged_in' not in st.session_state: st.session_state.logged_in = False
if 'present_students' not in st.session_state: st.session_state.present_students = set()
if 'run_scanning' not in st.session_state: st.session_state.run_scanning = False
if 'enroll_camera' not in st.session_state: st.session_state.enroll_camera = False

# ====================== MAIN UI ======================
st.title("🏫 Smart Rural Attendance System")
st.divider()

# --- LOGIN & REGISTRATION ---
if not st.session_state.logged_in:
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("<h3 style='text-align: center; color: #4A5568;'>👨‍🏫 Teacher Portal</h3>", unsafe_allow_html=True)
        
        # Create tabs for Login and Register
        tab_login, tab_register = st.tabs(["🔐 Login", "📝 Register New Account"])
        
        with tab_login:
            with st.form("login_form"):
                email = st.text_input("📧 Email")
                password = st.text_input("🔒 Password", type="password")
                if st.form_submit_button("Secure Login"):
                    # Check local SQLite database first (100% Offline)
                    conn = get_db_connection()
                    c = conn.cursor()
                    c.execute("SELECT * FROM teachers WHERE email=? AND password=?", (email, password))
                    teacher = c.fetchone()
                    conn.close()
                    
                    if teacher:
                        st.session_state.logged_in = True
                        st.rerun()
                    else:
                        # Fallback to Firebase if local fails
                        try:
                            firebaseConfig = st.secrets["firebase"]
                            firebase = pyrebase.initialize_app(firebaseConfig)
                            auth = firebase.auth()
                            user = auth.sign_in_with_email_and_password(email, password)
                            st.session_state.logged_in = True
                            st.rerun()
                        except Exception as e:
                            st.error("Invalid credentials. Please check your email and password.")

        with tab_register:
            with st.form("register_form"):
                st.info("Registration requires an authorization code from the school administrator.")
                new_email = st.text_input("📧 New Email")
                new_password = st.text_input("🔒 New Password", type="password")
                confirm_password = st.text_input("🔒 Confirm Password", type="password")
                
                # --- Security Passcode Field ---
                auth_code = st.text_input("🔑 Admin Authorization Code", type="password")
                
                if st.form_submit_button("Register Account"):
                    
                    # The secret code judges need to type to register a new teacher!
                    SECRET_ADMIN_CODE = "SIH2026" 
                    
                    if auth_code != SECRET_ADMIN_CODE:
                        st.error("🚫 Invalid Authorization Code! Registration blocked.")
                    elif new_password != confirm_password:
                        st.error("Passwords do not match!")
                    elif len(new_password) < 4:
                        st.error("Password must be at least 4 characters long.")
                    elif new_email and new_password:
                        conn = get_db_connection()
                        c = conn.cursor()
                        try:
                            # 100% Offline Database Save
                            c.execute("INSERT INTO teachers (email, password) VALUES (?, ?)", (new_email, new_password))
                            conn.commit()
                            st.success("🎉 Account created successfully! Go to the Login tab to sign in.")
                            st.balloons()
                        except sqlite3.IntegrityError:
                            st.error("⚠️ An account with this email already exists.")
                        finally:
                            conn.close()
                    else:
                        st.error("Please fill in all fields.")
else:
    with st.sidebar:
        # Dynamic Time-Based Greeting
        current_hour = time.localtime().tm_hour
        if current_hour < 12: greeting = "🌅 Good Morning"
        elif current_hour < 17: greeting = "☀️ Good Afternoon"
        else: greeting = "🌙 Good Evening"
        
        st.markdown(f"### {greeting}, Teacher!")
        st.caption("Ready to make a difference today? ✨")
        st.divider()
        
        page = st.radio("📌 Navigation", ["Mark Attendance", "Enroll Student", "Analytics Dashboard", "Manage Database"])
        
        st.divider()
        if st.button("🔄 Clear Current Attendance"):
            st.session_state.present_students = set()
            st.success("Attendance list cleared!")
            
        if st.button("🚪 Logout", type="secondary"):
            st.session_state.logged_in = False
            st.session_state.present_students = set()
            st.session_state.run_scanning = False
            st.session_state.enroll_camera = False
            st.rerun()

    # --- PAGE 1: MARK ATTENDANCE (Live Automated Scanner) ---
    if page == "Mark Attendance":
        st.header("📸 Live Automated Scanner")

        col_c, col_d = st.columns(2)
        with col_c:
            conn = get_db_connection()
            classes = pd.read_sql_query("SELECT DISTINCT class_name FROM students", conn)
            class_list = classes['class_name'].tolist() if not classes.empty else ["No Classes Found"]
            selected_class = st.selectbox("📚 Select Class", class_list)
            conn.close()
        with col_d:
            attendance_date = st.date_input("📅 Date", value=date.today())

        # Start/Stop Buttons for the Camera Loop
        col_start, col_stop = st.columns(2)
        if col_start.button("▶️ Start Scanner"):
            st.session_state.run_scanning = True
            st.rerun()
        if col_stop.button("⏹️ Stop Camera"):
            st.session_state.run_scanning = False
            st.rerun()

        st.divider()
        
        # Placeholders to update the UI dynamically
        status_text = st.empty()
        stframe = st.empty()
        
        # Display the list of detected students
        status_text.write(f"**Currently Detected Students:** {', '.join(st.session_state.present_students) if st.session_state.present_students else 'None yet'}")

        # The Live Camera Loop
        if st.session_state.run_scanning:
            conn = get_db_connection()
            c = conn.cursor()
            c.execute("""SELECT s.name, f.encoding FROM face_encodings f 
                         JOIN students s ON f.student_id = s.id 
                         WHERE s.class_name = ?""", (selected_class,))
            rows = c.fetchall()
            conn.close()
            
            known_names = []
            known_encodings = []
            for name, enc_blob in rows:
                known_names.append(name)
                known_encodings.append(np.frombuffer(enc_blob, dtype=np.float64))

            cap = cv2.VideoCapture(0)
            frame_count = 0
            last_known_faces = [] 
            
            while st.session_state.run_scanning:
                ret, frame = cap.read()
                if not ret: 
                    st.error("Camera disconnected or unavailable.")
                    break
                
                frame_count += 1
                
                # OPTIMIZATION: Only run heavy math every 5 frames
                if frame_count % 5 == 0:
                    small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
                    rgb_small_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
                    
                    face_locations = face_recognition.face_locations(rgb_small_frame)
                    face_encodings = face_recognition.face_encodings(rgb_small_frame, face_locations)
                    
                    last_known_faces = [] 
                    
                    for (top, right, bottom, left), face_encoding in zip(face_locations, face_encodings):
                        name = "Unknown"
                        if known_encodings:
                            # OPTIMAL TOLERANCE: Set to 0.45 for the 80% sweet spot
                            matches = face_recognition.compare_faces(known_encodings, face_encoding, tolerance=0.45)
                            if True in matches:
                                first_match_index = matches.index(True)
                                name = known_names[first_match_index]
                                st.session_state.present_students.add(name)
                        
                        last_known_faces.append((top * 4, right * 4, bottom * 4, left * 4, name))
                        
                    status_text.write(f"**Currently Detected Students:** {', '.join(st.session_state.present_students) if st.session_state.present_students else 'None yet'}")
                
                for top, right, bottom, left, name in last_known_faces:
                    color = (0, 255, 0) if name != "Unknown" else (0, 0, 255)
                    cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
                    cv2.putText(frame, name, (left, top-10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
                
                stframe.image(frame, channels="BGR")
            
            cap.release()

        st.divider()
        if st.button("💾 Finalize & Submit"):
            conn = get_db_connection()
            c = conn.cursor()
            
            c.execute("SELECT id, name FROM students WHERE class_name=?", (selected_class,))
            class_students = c.fetchall()
            
            present_count = 0
            absent_count = 0
            
            for sid, name in class_students:
                status = "Present" if name in st.session_state.present_students else "Absent"
                if status == "Present": present_count += 1
                else: absent_count += 1
                
                c.execute("INSERT OR REPLACE INTO attendance (date, student_id, status) VALUES (?, ?, ?)", 
                          (str(attendance_date), sid, status))
                    
            conn.commit()
            conn.close()
            
            st.success(f"Attendance saved! Present: {present_count} | Absent: {absent_count}")
            st.balloons()

    # --- PAGE 2: ENROLL STUDENT ---
    elif page == "Enroll Student":
        st.header("🧑‍🎓 New Student Enrollment")
        
        col1, col2 = st.columns(2)
        with col1:
            new_name = st.text_input("Student Name")
            new_roll = st.text_input("Roll Number")
        with col2:
            new_class = st.text_input("Class (e.g., 10A)")
            
        st.markdown("### 📷 Capture Biometrics")
        st.info("Take a clear, front-facing picture of the student with good lighting.")
        
        # --- Camera Start/Stop Controls ---
        col_cam_start, col_cam_stop = st.columns(2)
        if col_cam_start.button("▶️ Start Camera", key="start_enroll_cam"):
            st.session_state.enroll_camera = True
            st.rerun()
        if col_cam_stop.button("⏹️ Stop Camera", key="stop_enroll_cam"):
            st.session_state.enroll_camera = False
            st.rerun()
            
        # Only show the camera and registration button IF the camera is started
        if st.session_state.enroll_camera:
            img_file_buffer = st.camera_input("Take a picture")
            
            if st.button("➕ Register Profile & Face"):
                if new_name and new_roll and new_class and img_file_buffer:
                    with st.spinner("Processing facial mapping..."):
                        bytes_data = img_file_buffer.getvalue()
                        cv2_img = cv2.imdecode(np.frombuffer(bytes_data, np.uint8), cv2.IMREAD_COLOR)
                        rgb_img = cv2.cvtColor(cv2_img, cv2.COLOR_BGR2RGB)
                        
                        # Clean encoding to ensure clean data matches test baseline
                        encodings = face_recognition.face_encodings(rgb_img)
                        
                        if encodings:
                            encoding = encodings[0]
                            student_id = f"STU_{int(time.time())}"
                            
                            conn = get_db_connection()
                            c = conn.cursor()
                            c.execute("INSERT INTO students (id, class_name, name, roll_no) VALUES (?, ?, ?, ?)",
                                      (student_id, new_class, new_name, new_roll))
                            c.execute("INSERT INTO face_encodings (student_id, encoding) VALUES (?, ?)",
                                      (student_id, encoding.tobytes()))
                            conn.commit()
                            conn.close()
                            
                            st.success(f"Profile and biometrics for {new_name} saved successfully!")
                            st.snow() # Creates a lively falling animation!
                            
                            # Automatically shut off the camera after a successful save
                            time.sleep(2)
                            st.session_state.enroll_camera = False
                            st.rerun()
                        else:
                            st.error("No face detected in the image. Please try again with better lighting.")
                else:
                    st.error("Please fill all fields and capture an image.")

    # --- PAGE 3: ANALYTICS DASHBOARD ---
    elif page == "Analytics Dashboard":
        st.header("📊 Attendance Analytics Dashboard")
        conn = get_db_connection()
        
        # --- KPI METRIC CARDS ---
        try:
            total_students = pd.read_sql_query("SELECT COUNT(*) FROM students", conn).iloc[0,0]
            today_attendance = pd.read_sql_query(f"SELECT COUNT(*) FROM attendance WHERE date='{date.today()}' AND status='Present'", conn).iloc[0,0]
        except:
            total_students, today_attendance = 0, 0
            
        col1, col2, col3 = st.columns(3)
        col1.metric(label="👥 Total Enrolled", value=total_students)
        col2.metric(label="✅ Present Today", value=today_attendance)
        col3.metric(label="🟢 System Status", value="Online")
        
        st.divider()
        
        # --- DATA & CHARTS ---
        df = pd.read_sql_query("""
            SELECT a.date, s.name, s.class_name, a.status 
            FROM attendance a 
            JOIN students s ON a.student_id = s.id
        """, conn)
        
        if not df.empty:
            attendance_rates = df.groupby(['name', 'class_name'])['status'].apply(lambda x: (x == 'Present').mean() * 100).reset_index()
            attendance_rates.columns = ['Name', 'Class', 'Attendance %']
            high_risk = attendance_rates[attendance_rates['Attendance %'] < 75.0]
            
            col_chart, col_risk = st.columns([3, 2]) 
            
            with col_chart:
                st.subheader("🍩 Overall Attendance")
                
                # Create a clean pie/donut chart of Present vs Absent
                status_counts = df['status'].value_counts().reset_index()
                status_counts.columns = ['Status', 'Count']
                
                fig = px.pie(status_counts, names='Status', values='Count', 
                             color='Status',
                             color_discrete_map={'Present': '#4A5568', 'Absent': '#E53E3E'},
                             hole=0.4) # The 'hole' makes it a sleek donut chart!
                             
                fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig, use_container_width=True)
                
            with col_risk:
                st.subheader("⚠️ High Risk (<75%)")
                if not high_risk.empty:
                    st.dataframe(
                        high_risk.style.format({"Attendance %": "{:.1f}%"})\
                                 .map(lambda _: 'color: #E53E3E; font-weight: bold;', subset=['Attendance %']), 
                        use_container_width=True,
                        hide_index=True 
                    )
                else:
                    st.success("🎉 All students have good attendance!")
            
            st.divider()
            
            # --- CSV EXPORT BUTTON ---
            st.subheader("📥 Export Data")
            csv = df.to_csv(index=False).encode('utf-8')
            
            st.download_button(
                label="Download Full Attendance Report (CSV)",
                data=csv,
                file_name=f"rural_school_attendance_{date.today()}.csv",
                mime="text/csv",
                use_container_width=True
            )
            
        else:
            st.info("No attendance data recorded yet. Submit attendance to see graphs here.")
            
        conn.close()

    # --- PAGE 4: MANAGE DATABASE ---
    elif page == "Manage Database":
        st.header("🗄️ Database Management")
        
        # --- Clean Tab Segregation ---
        tab_stu, tab_att, tab_teach = st.tabs(["🧑‍🎓 Enrolled Students", "📅 Attendance Logs", "👨‍🏫 Registered Teachers"])
        
        conn = get_db_connection()
        
        # 1. STUDENTS TAB
        with tab_stu:
            students_df = pd.read_sql_query("SELECT id, name, class_name, roll_no FROM students", conn)
            
            if not students_df.empty:
                # Add a smart dropdown to filter students by their class
                class_options = ["All Classes"] + students_df['class_name'].unique().tolist()
                selected_filter = st.selectbox("Filter Directory by Class", class_options)
                
                if selected_filter != "All Classes":
                    display_df = students_df[students_df['class_name'] == selected_filter]
                else:
                    display_df = students_df
                    
                st.dataframe(display_df, use_container_width=True, hide_index=True)
                
                st.divider()
                st.markdown("#### ⚠️ Danger Zone")
                student_to_delete = st.selectbox("Select Student to Remove", students_df['name'].tolist())
                
                if st.button("❌ Delete Student", type="secondary"):
                    student_id = students_df[students_df['name'] == student_to_delete]['id'].values[0]
                    c = conn.cursor()
                    c.execute("DELETE FROM students WHERE id=?", (student_id,))
                    c.execute("DELETE FROM face_encodings WHERE student_id=?", (student_id,))
                    c.execute("DELETE FROM attendance WHERE student_id=?", (student_id,))
                    conn.commit()
                    st.success(f"{student_to_delete} completely removed from database.")
                    time.sleep(1)
                    st.rerun()
            else:
                st.info("Student directory is currently empty.")
                
        # 2. ATTENDANCE LOGS TAB
        with tab_att:
            att_df = pd.read_sql_query("""
                SELECT a.date, s.name, s.class_name, a.status 
                FROM attendance a 
                JOIN students s ON a.student_id = s.id
                ORDER BY a.date DESC
            """, conn)
            
            if not att_df.empty:
                st.dataframe(att_df, use_container_width=True, hide_index=True)
            else:
                st.info("No attendance records found.")
                
        # 3. TEACHERS TAB
        with tab_teach:
            # We ONLY pull the email. We never pull or display passwords for security.
            teachers_df = pd.read_sql_query("SELECT email as 'Authorized Admin Emails' FROM teachers", conn)
            
            if not teachers_df.empty:
                st.dataframe(teachers_df, use_container_width=True, hide_index=True)
            else:
                st.info("No teachers registered.")
                
        conn.close()