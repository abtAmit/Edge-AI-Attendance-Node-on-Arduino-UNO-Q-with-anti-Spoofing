import cv2
import numpy as np
import os
import time
from datetime import datetime

# NEW: Import the official App Lab Bridge module
from arduino.app_utils import Bridge

# Initialize the RPC Bridge client
rpc = Bridge()

def load_database(csv_filename="users_data.csv"):
    db_embeddings = {}
    db_names = {}
    if not os.path.isfile(csv_filename):
        print(f"Error: Database '{csv_filename}' not found!")
        return db_embeddings, db_names
    with open(csv_filename, 'r') as f:
        lines = f.readlines()
    for line in lines[1:]: 
        line = line.strip()
        if not line: continue
        parts = line.split(',')
        userid, name = parts[0], parts[1]
        vector = np.array(parts[2:], dtype=np.float32).reshape(1, 128)
        db_embeddings[userid] = vector
        db_names[userid] = name
    return db_embeddings, db_names

def resize(img, max_size=800):
    height, width = img.shape[:2]
    if max(height, width) > max_size:
        scale = max_size / max(height, width)
        return cv2.resize(img, (int(width * scale), int(height * scale)))
    return img

def get_minifasnet_crop(frame, face_box, scale=2.7):
    x, y, w, h = map(int, face_box)
    img_h, img_w = frame.shape[:2]
    cx, cy = x + w // 2, y + h // 2
    side = min(int(max(w, h) * scale), img_w, img_h)
    half = side // 2
    x1, y1 = max(0, cx - half), max(0, cy - half)
    x2, y2 = min(img_w, x1 + side), min(img_h, y1 + side)
    return cv2.resize(frame[y1:y2, x1:x2], (80, 80))

def log_attendance(name, log_file="attendance_log.csv"):
    now = datetime.now()
    if not os.path.isfile(log_file):
        with open(log_file, 'w') as f: f.write("Name,Date,Time\n")
    with open(log_file, 'a') as f:
        f.write(f"{name},{now.strftime('%Y-%m-%d')},{now.strftime('%H:%M:%S')}\n")
    print(f"✅ ATTENDANCE LOGGED: {name} at {now.strftime('%H:%M:%S')}")

def verify_live_stream(stream_url):
    db_embeddings, db_names = load_database()
    if not db_embeddings: return

    print("Loading AI Models...")
    detector = cv2.FaceDetectorYN.create("face_detection_yunet_2023mar.onnx", "", (320, 320))
    spoof_net = cv2.dnn.readNet("MiniFASNetV2.onnx")
    recognizer = cv2.FaceRecognizerSF.create("face_recognition_sface_2021dec.onnx", "")
    
    threshold = 0.363  
    attendance_tracker = {}
    COOLDOWN_SECONDS = 5 * 60  

    print(f"Connecting to stream: {stream_url}")
    cap = cv2.VideoCapture(stream_url)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    
    while not cap.isOpened():
        time.sleep(1)

    print("System active. Press Ctrl+C in the console to stop.\n")

    try:
        while True:
            loop_start_time = time.time()
            for _ in range(10): cap.grab()
            ret, frame = cap.retrieve()
            if not ret or frame is None: continue

            frame = resize(frame)
            det_w, det_h = 320, 240
            orig_h, orig_w = frame.shape[:2]
            scale_x, scale_y = orig_w / det_w, orig_h / det_h
            
            small_frame = cv2.resize(frame, (det_w, det_h))
            detector.setInputSize((det_w, det_h))
            _, faces = detector.detect(small_frame)

            if faces is not None:
                face = faces[0].copy()
                face[0] *= scale_x; face[1] *= scale_y; face[2] *= scale_x; face[3] *= scale_y  
                for j in range(4, 14):
                    face[j] *= scale_x if j % 2 == 0 else scale_y 

                face_crop = get_minifasnet_crop(frame, face[0:4])
                blob = cv2.dnn.blobFromImage(face_crop, 1.0, (80, 80), (0,0,0), swapRB=False, crop=False)
                spoof_net.setInput(blob)
                live_score = (np.exp(spoof_net.forward()[0] - np.max(spoof_net.forward()[0])) / np.exp(spoof_net.forward()[0] - np.max(spoof_net.forward()[0])).sum())[1]
                
                if live_score <= 0.90:
                    print(f"Result: SPOOF DETECTED ({live_score*100:.1f}%)")
                    # NEW: Call C++ RPC for Spoof
                    try: rpc.call("update_display", "SPOOF", "")
                    except Exception as e: print(f"RPC Error: {e}")
                    time.sleep(1)
                    continue

                aligned_face = recognizer.alignCrop(frame, face)
                target_embedding = recognizer.feature(aligned_face)

                best_match_name, highest_score = "Unknown", -1.0
                for uid, db_emb in db_embeddings.items():
                    score = recognizer.match(target_embedding, db_emb, cv2.FaceRecognizerSF_FR_COSINE)
                    if score > highest_score:
                        highest_score, best_match_name = score, db_names[uid]

                if highest_score >= threshold:
                    time_elapsed = time.time() - attendance_tracker.get(best_match_name, 0)
                    if time_elapsed >= COOLDOWN_SECONDS:
                        log_attendance(best_match_name)
                        attendance_tracker[best_match_name] = time.time()
                        
                        # Call C++ RPC for Match
                        try: rpc.call("update_display", "MATCH", best_match_name)
                        except Exception as e: print(f"RPC Error: {e}")
                    else:
                        remaining_time = int(COOLDOWN_SECONDS - time_elapsed)
                        print(f"⏳ Cooldown active for {best_match_name}. Wait {remaining_time} sec.")
                        
                        #Call C++ RPC for Cooldown
                        try: rpc.call("update_display", "COOLDOWN", str(remaining_time))
                        except Exception as e: print(f"RPC Error: {e}")
                else:
                    print(f"Result: Unknown user. Best score was {highest_score:.3f}")
                    # NEW: Call C++ RPC for Unknown
                    if remaining_time < 295:
                       try: rpc.call("update_display", "UNKNOWN", "")
                       except Exception as e: print(f"RPC Error: {e}")

            sleep_time = max(0.0, 1.0 - (time.time() - loop_start_time))
            if sleep_time > 0: time.sleep(sleep_time)

    except KeyboardInterrupt:
        print("\nStopping Live Verification System.")
    finally:
        cap.release()

if __name__ == "__main__":
    stream_url = "http://10.175.90.100:4747/video" #
    verify_live_stream(stream_url)
