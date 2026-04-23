import sqlite3
import cv2
import face_recognition
import numpy as np
import os
from sklearn.metrics import classification_report, accuracy_score

# ================= CONFIGURATION =================
DB_FILE = "rural_attendance.db"
TEST_DIR = "test_dataset"
TOLERANCE = 0.55  # Tuned for better balance
# =================================================

def load_known_faces():
    """Loads encodings from your SQLite database."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT s.name, f.encoding FROM face_encodings f JOIN students s ON f.student_id = s.id")
    rows = c.fetchall()
    conn.close()
    
    known_names = []
    known_encodings = []
    for name, enc_blob in rows:
        known_names.append(name)
        # Convert binary blob back to numpy array
        known_encodings.append(np.frombuffer(enc_blob, dtype=np.float64))
    
    return known_names, known_encodings

def evaluate():
    print("⏳ Loading database...")
    known_names, known_encodings = load_known_faces()
    
    if not known_encodings:
        print("❌ Database is empty! Enroll students in the app first.")
        return

    print(f"✅ Loaded {len(known_names)} enrolled profiles.")
    print(f"🔍 Starting Evaluation with Tolerance: {TOLERANCE}...\n")

    y_true = [] # Actual names (from folder labels)
    y_pred = [] # Model predictions

    # Loop through the test_dataset folder
    if not os.path.exists(TEST_DIR):
        print(f"❌ Error: '{TEST_DIR}' directory not found.")
        return

    for actual_name in os.listdir(TEST_DIR):
        person_dir = os.path.join(TEST_DIR, actual_name)
        if not os.path.isdir(person_dir): continue

        for filename in os.listdir(person_dir):
            if filename.lower().endswith((".jpg", ".jpeg", ".png")):
                filepath = os.path.join(person_dir, filename)
                
                # Load image
                image = face_recognition.load_image_file(filepath)
                
                # Detect faces
                face_locations = face_recognition.face_locations(image)
                face_encodings_in_image = face_recognition.face_encodings(image, face_locations)

                predicted_name = "Unknown"
                match_distance = None

                # If a face is found, find the BEST match
                if len(face_encodings_in_image) > 0:
                    # Take the first face found in the test image
                    test_encoding = face_encodings_in_image[0]
                    
                    # 1. Calculate distances to ALL known faces
                    face_distances = face_recognition.face_distance(known_encodings, test_encoding)
                    
                    # 2. Find the index of the minimum distance
                    best_match_index = np.argmin(face_distances)
                    match_distance = face_distances[best_match_index]
                    
                    # 3. Check if the best match is within tolerance
                    if match_distance <= TOLERANCE:
                        predicted_name = known_names[best_match_index]

                y_true.append(actual_name)
                y_pred.append(predicted_name)
                
                # visual feedback
                icon = "✅" if actual_name == predicted_name else "❌"
                dist_str = f"(Dist: {match_distance:.4f})" if match_distance is not None else "(No Face)"
                print(f"{icon} {filename}: Real='{actual_name}' | Pred='{predicted_name}' {dist_str}")

    print("\n" + "="*50)
    print("📊 FINAL MODEL EVALUATION REPORT")
    print("="*50)
    
    if not y_true:
        print("⚠️ No images found to evaluate.")
        return

    # Calculate Metrics
    acc = accuracy_score(y_true, y_pred)
    print(f"\n🎯 OVERALL ACCURACY: {acc * 100:.2f}%\n")
    
    print("📈 DETAILED METRICS:")
    print(classification_report(y_true, y_pred, zero_division=0))

if __name__ == "__main__":
    evaluate()
