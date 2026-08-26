import requests
import re
import time
import urllib3
import base64

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ==========================================
# 1. TELEGRAM CREDENTIALS
# ==========================================
TELEGRAM_TOKEN = "8890272332:AAHprBblI9WaahOIZrT23hJJZs1y1BFNohg"
CHAT_ID = "-5314819518"

# ==========================================
# 2. PARENT FOLDER URL
# ==========================================
PARENT_OBIX_URL = "https://localhost:443/obix/config/Drivers/HTTP$20Test/"
USERNAME = "admin"
PASSWORD = "Admin12345"

# Clean Device Name
url_parts = [p for p in PARENT_OBIX_URL.split('/') if p]
DEVICE_NAME = url_parts[-1].replace('$20', ' ').replace('%20', ' ')

# Direct Basic Auth Header
auth_bytes = f"{USERNAME}:{PASSWORD}".encode('utf-8')
b64_auth = base64.b64encode(auth_bytes).decode('utf-8')

headers = {
    'Authorization': f'Basic {b64_auth}',
    'Accept': 'application/xml, text/xml'
}

def send_telegram_status(device_name, point_name, display_val, state_type):
    """Sends a formatted Telegram alert for Numeric or Boolean points"""
    clean_point = point_name.replace('$20', ' ').replace('%20', ' ')
    
    # 1. Boolean Smoke Alarm States:
    if state_type == "SMOKE_ALARM":
        header = f"🚨 <b>BMS SMOKE DETECTED ALERT!</b> 🚨"
        status_desc = "🔥 <b>Status:</b> SMOKE / FIRE ALARM DETECTED (TRUE)!"
        reading_str = "⚠️ ACTIVE ALARM"
    elif state_type == "SMOKE_NORMAL":
        header = f"✅ <b>BMS {clean_point.upper()} NORMAL</b> ✅"
        status_desc = "🟢 <b>Status:</b> Normal (No Smoke Detected)"
        reading_str = "CLEAR (FALSE)"
        
    # 2. Numeric Temperature States:
    elif state_type == "HIGH":
        header = f"🚨 <b>BMS HIGH {clean_point.upper()} ALERT!</b> 🚨"
        status_desc = "🔥 <b>Status:</b> High Limit (&gt; 30.0 °C)"
        reading_str = f"{display_val} °C"
    elif state_type == "LOW":
        header = f"❄️ <b>BMS LOW {clean_point.upper()} ALERT!</b> ❄️"
        status_desc = "🧊 <b>Status:</b> Low Limit (&lt; 20.0 °C)"
        reading_str = f"{display_val} °C"
    else:  # NORMAL TEMP
        header = f"✅ <b>BMS {clean_point.upper()} NORMAL</b> ✅"
        status_desc = "🟢 <b>Status:</b> Normal (20.0 °C - 30.0 °C)"
        reading_str = f"{display_val} °C"
        
    msg = (
        f"{header}\n\n"
        f"🏷 <b>Device:</b> {device_name}\n"
        f"📍 <b>Point:</b> {clean_point}\n"
        f"🌡 <b>Current Status:</b> {reading_str}\n"
        f"{status_desc}\n"
        f"⏰ <b>Time:</b> {time.strftime('%Y-%m-%d %H:%M:%S')}"
    )
    
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        res = requests.post(url, json={"chat_id": CHAT_ID, "text": msg, "parse_mode": "HTML"})
        if res.status_code == 200:
            print(f"📱 Telegram [{state_type}] Alert Sent for '{clean_point}'!")
        else:
            print("❌ Telegram API Error:", res.text)
    except Exception as e:
        print("❌ Failed to send Telegram alert:", e)

print(f"📡 Monitoring Parent Device Folder [{DEVICE_NAME}] (Numeric + Boolean Engine)...")

# Track independent state for every point
last_states = {}
while True:
    try:
        response = requests.get(PARENT_OBIX_URL, headers=headers, verify=False, timeout=5)
        
        if response.status_code == 200:
            # Matches all child point tags & display text: <ref name="..." display="...">
            points_found = re.findall(r'<ref\s+name="([^"]+)"[^>]*display="([^"]+)"', response.text)
            
            for pt_name, display_str in points_found:
                # Filter out system tags like Random
                if "Random" in pt_name:
                    continue
                    
                clean_pt_name = pt_name.replace('$20', ' ')
                display_clean = display_str.lower()
                
                # ==========================================
                # TYPE A: BOOLEAN POINT (FireAlarm / Smoke)
                # ==========================================
                if "true" in display_clean or "false" in display_clean:
                    if "true" in display_clean:
                        current_state = "SMOKE_ALARM"
                    else:
                        current_state = "SMOKE_NORMAL"
                    val_out = display_str
                    
                # ==========================================
                # TYPE B: NUMERIC POINT (Temperature)
                # ==========================================
                else:
                    num_match = re.search(r'([0-9.-]+)', display_str)
                    if not num_match:
                        continue
                    current_val = float(num_match.group(1))
                    val_out = f"{current_val:.1f}"
                    
                    if current_val > 30.0:
                        current_state = "HIGH"
                    elif current_val < 20.0:
                        current_state = "LOW"
                    else:
                        current_state = "NORMAL"
                
                # Initialize state tracking if point is new
                if clean_pt_name not in last_states:
                    last_states[clean_pt_name] = None
                
                print(f"📡 [{clean_pt_name}]: {display_str} | State: [{current_state}] | Last Alerted: [{last_states[clean_pt_name] or 'NONE'}]")
                
                # Send alert ONLY 1 time when THIS point changes state!
                if current_state != last_states[clean_pt_name]:
                    send_telegram_status(DEVICE_NAME, clean_pt_name, val_out, current_state)
                    last_states[clean_pt_name] = current_state
        else:
            print(f"⚠️ Parent Folder returned HTTP Status {response.status_code}")
                
    except Exception as e:
        print("⚠️ Error reading Parent Folder:", e)
        
    time.sleep(2)