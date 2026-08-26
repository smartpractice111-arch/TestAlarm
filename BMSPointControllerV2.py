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
# 2. MASTER WHOLE-STATION DRIVERS URL
# ==========================================
PARENT_OBIX_URL = "https://localhost:443/obix/config/Drivers/"
USERNAME = "admin"
PASSWORD = "Admin12345"

# ==========================================
# 3. CUSTOM TEMPERATURE LIMITS PER ROOM
# ==========================================
ROOM_LIMITS = {
    "Room1_Temp": {"low": 18.0, "high": 25.0},   # Server Room
    "Room2_Temp": {"low": 12.0, "high": 22.0},   # Cold Room
    "Room3_Temp": {"low": 20.0, "high": 30.0},   # Office Room
    "Sensor Test": {"low": 20.0, "high": 30.0},  # Test Sensor
    "DEFAULT":     {"low": 20.0, "high": 30.0}   # Default fallback
}

# Direct Basic Auth Header
auth_bytes = f"{USERNAME}:{PASSWORD}".encode('utf-8')
b64_auth = base64.b64encode(auth_bytes).decode('utf-8')

headers = {
    'Authorization': f'Basic {b64_auth}',
    'Accept': 'application/xml, text/xml'
}

# Live Data Cache for 2-Way Telegram Chatbot
live_bms_data = {}
last_states = {}
last_telegram_update_id = 0

def send_telegram_msg(msg_text):
    """Utility to send an HTML message to Telegram"""
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": CHAT_ID, "text": msg_text, "parse_mode": "HTML"})
    except Exception as e:
        print("❌ Telegram Send Error:", e)

def reply_user_query(query_text):
    """Strict Filter Engine: Only replies if the message is genuinely about BMS points!"""
    query_lower = query_text.lower()
    
    valid_keywords = ["temp", "temperature", "room", "sensor", "fire", "smoke", "heat", "pump", "acb", "electaarical", "alarm", "fault", "disable", "status", "all", "/", "1", "2", "3", "4", "5"]
    if not any(k in query_lower for k in valid_keywords):
        print(f"🛑 Ignored non-BMS chat message: '{query_text}'")
        return  # SILENT!
        
    print(f"📩 Processing BMS Question: '{query_text}'")
    
    matching_points = {}
    query_numbers = re.findall(r'\d+', query_lower)
    
    for pt_name, info in live_bms_data.items():
        pt_lower = pt_name.lower().replace('$20', ' ')
        pt_numbers = re.findall(r'\d+', pt_lower)
        
        if query_numbers:
            if any(n in pt_numbers for n in query_numbers):
                if "temp" in query_lower and ("temp" in pt_lower or "sensor" in pt_lower):
                    matching_points[pt_name] = info
                elif ("smoke" in query_lower or "fire" in query_lower or "alarm" in query_lower) and ("smoke" in pt_lower or "fire" in pt_lower or "alarm" in pt_lower):
                    matching_points[pt_name] = info
                elif "heat" in query_lower and "heat" in pt_lower:
                    matching_points[pt_name] = info
                elif "pump" in query_lower and "pump" in pt_lower:
                    matching_points[pt_name] = info
                elif "acb" in query_lower and "acb" in pt_lower:
                    matching_points[pt_name] = info
                elif "electrical" in query_lower and "electrical" in pt_lower:
                    matching_points[pt_name] = info
                elif not any(k in query_lower for k in ["temp", "smoke", "fire", "heat", "pump", "acb", "electrical"]):
                    matching_points[pt_name] = info
        else:
            if "temp" in query_lower or "temperature" in query_lower:
                if "temp" in pt_lower or "sensor" in pt_lower or info["state"] in ["HIGH", "LOW", "NORMAL"]:
                    matching_points[pt_name] = info
            elif "smoke" in query_lower or "fire" in query_lower or "alarm" in query_lower:
                if "smoke" in pt_lower or "fire" in pt_lower or "alarm" in pt_lower or "SMOKE" in info["state"]:
                    matching_points[pt_name] = info
            elif "heat" in query_lower:
                if "heat" in pt_lower:
                    matching_points[pt_name] = info
            elif "pump" in query_lower:
                if "pump" in pt_lower or "PUMP" in info["state"]:
                    matching_points[pt_name] = info
            elif "acb" in query_lower:
                if "acb" in pt_lower or "ACB" in info["state"]:
                    matching_points[pt_name] = info
            elif "electrical" in query_lower:
                if "electrical" in pt_lower or "electrical" in info["state"]:
                    matching_points[pt_name] = info
            elif "status" in query_lower or "all" in query_lower:
                matching_points[pt_name] = info


    if not matching_points:
        for pt_name, info in live_bms_data.items():
            pt_clean = pt_name.lower().replace('$20', '').replace('_', '')
            q_clean = query_lower.replace(' ', '').replace('_', '')
            if pt_clean in q_clean or q_clean in pt_clean:
                matching_points[pt_name] = info

    if not matching_points:
        print(f"🛑 No matching BMS points found for: '{query_text}'")
        return
        
    reply_card = f"🤖 <b>BMS REPORT</b>\n"
    
    for pt_name, info in matching_points.items():
        clean_name = pt_name.replace('$20', ' ')
        state = info['state']
        val = info['val']
        dev = info.get('device', 'BMS')
        low_lim = info.get('low', 20.0)
        high_lim = info.get('high', 30.0)
        
        if state == "HIGH":
            icon = "🚨"
            desc = f"HIGH (&gt; {high_lim}°C)"
        elif state == "LOW":
            icon = "❄️"
            desc = f"LOW (&lt; {low_lim}°C)"
        elif state == "SMOKE_ALARM":
            icon = "🚨"
            desc = "SMOKE DETECTED!"
        elif state == "SMOKE_NORMAL":
            icon = "✅"
            desc = "NO SMOKE"
        elif state == "ENUM_ALARM":
            icon = "🚨"
            desc = "ALARM (2)"
        elif state == "ENUM_FAULT":
            icon = "⚠️"
            desc = "FAULT (3)"
        elif state == "ENUM_DISABLE":
            icon = "🔴"
            desc = "DISABLED (4)"
        elif state == "PUMP_RUN":
            icon = "💧"
            desc = "RUNNING"
        elif state == "PUMP_STOP":
            icon = "⏸️"
            desc = "STOPPED"
        elif state == "ACB_ON":
            icon = "⚡"
            desc = "ACB is ON"
        elif state == "ACB_OFF":
            icon = "⏸️"
            desc = "ACB is OFF"
        else:
            icon = "🟢"
            desc = "NORMAL"
            
        reply_card += f"{icon} <b>[{dev}] {clean_name}:</b> {val} ({desc})\n"
        
    reply_card += f"\n⏰ <b>Time:</b> {time.strftime('%H:%M:%S')}"
    send_telegram_msg(reply_card)

def check_incoming_telegram_questions():
    """Polls Telegram for questions typed by group members"""
    global last_telegram_update_id
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    params = {"offset": last_telegram_update_id + 1, "timeout": 1}
    
    try:
        res = requests.get(url, params=params, timeout=3)
        if res.status_code == 200:
            updates = res.json().get("result", [])
            for update in updates:
                last_telegram_update_id = update["update_id"]
                msg = update.get("message", {})
                text = msg.get("text", "")
                
                if text and not text.startswith("🚨") and not text.startswith("✅") and not text.startswith("❄️") and not text.startswith("⚠️") and not text.startswith("🔴") and not text.startswith("🤖"):
                    reply_user_query(text)
    except Exception as e:
        pass

def send_telegram_status(device_name, point_name, display_val, state_type, low_lim, high_lim):
    """Sends a formatted Telegram alert"""
    clean_point = point_name.replace('$20', ' ').replace('%20', ' ')
    
    if state_type == "ENUM_ALARM":
        header = f"🚨 <b>BMS {clean_point.upper()} ALARM ALERT!</b> 🚨"
        status_desc = "🔥 <b>Status:</b> ALARM DETECTED (State 2)"
        reading_str = "🚨 ALARM (2)"
    elif state_type == "ENUM_FAULT":
        header = f"⚠️ <b>BMS {clean_point.upper()} FAULT ALERT!</b> ⚠️"
        status_desc = "🛠 <b>Status:</b> EQUIPMENT FAULT (State 3)"
        reading_str = "⚠️ FAULT (3)"
    elif state_type == "ENUM_DISABLE":
        header = f"🔴 <b>BMS {clean_point.upper()} DISABLED!</b> 🔴"
        status_desc = "🚫 <b>Status:</b> System Disabled (State 4)"
        reading_str = "🔴 DISABLED (4)"
    elif state_type == "ENUM_NORMAL":
        header = f"✅ <b>BMS {clean_point.upper()} NORMAL</b> ✅"
        status_desc = "🟢 <b>Status:</b> System Normal (State 1)"
        reading_str = "✅ NORMAL (1)"


    elif state_type == "SMOKE_ALARM":
        header = f"🚨 <b>BMS SMOKE DETECTED ALERT!</b> 🚨"
        status_desc = "🔥 <b>Status:</b> SMOKE / FIRE ALARM DETECTED (TRUE)!"
        reading_str = "⚠️ ACTIVE ALARM"
    elif state_type == "SMOKE_NORMAL":
        header = f"✅ <b>BMS {clean_point.upper()} NORMAL</b> ✅"
        status_desc = "🟢 <b>Status:</b> Normal (No Smoke Detected)"
        reading_str = "CLEAR (FALSE)"
        
    elif state_type == "PUMP_RUN":
        header = f"💧 <b>BMS {clean_point.upper()} RUNNING ALERT!</b> 💧"
        status_desc = "🟢 <b>Status:</b> the Pump1 is running."
        reading_str = "RUN"
    elif state_type == "PUMP_STOP":
        header = f"⏸️ <b>BMS {clean_point.upper()} STOPPED ALERT!</b> ⏸️"
        status_desc = "🔴 <b>Status:</b> the Pump1 is stop."
        reading_str = "STOP"
    elif state_type == "ACB_ON":
        header = f"⚡ <b>BMS {clean_point.upper()} RUNNING ALERT!</b> ⚡"
        status_desc = "🟢 <b>Status:</b> ACB is ON"
        reading_str = "ON"
    elif state_type == "ACB_OFF":
        header = f"⏸️ <b>BMS {clean_point.upper()} STOPPED ALERT!</b> ⏸️"
        status_desc = "🔴 <b>Status:</b> ACB is OFF"
        reading_str = "OFF"        
    elif state_type == "HIGH":
        header = f"🚨 <b>BMS HIGH {clean_point.upper()} ALERT!</b> 🚨"
        status_desc = f"🔥 <b>Status:</b> High Limit (&gt; {high_lim:.1f} °C)"
        reading_str = f"{display_val} °C"
    elif state_type == "LOW":
        header = f"❄️ <b>BMS LOW {clean_point.upper()} ALERT!</b> ❄️"
        status_desc = f"🧊 <b>Status:</b> Low Limit (&lt; {low_lim:.1f} °C)"
        reading_str = f"{display_val} °C"
    else:
        header = f"✅ <b>BMS {clean_point.upper()} NORMAL</b> ✅"
        status_desc = f"🟢 <b>Status:</b> Normal ({low_lim:.1f} °C - {high_lim:.1f} °C)"
        reading_str = f"{display_val} °C"
        
    msg = (
        f"{header}\n\n"
        f"🏷 <b>Device:</b> {device_name}\n"
        f"📍 <b>Point:</b> {clean_point}\n"
        f"🌡 <b>Current Status:</b> {reading_str}\n"
        f"{status_desc}\n"
        f"⏰ <b>Time:</b> {time.strftime('%Y-%m-%d %H:%M:%S')}"
    )
    send_telegram_msg(msg)

print("📡 Starting Master Whole-Station BMS Scanner [Drivers Root]...")

while True:
    check_incoming_telegram_questions()
    
    try:
        # Step 1: Query Drivers Root
        res_drivers = requests.get(PARENT_OBIX_URL, headers=headers, verify=False, timeout=5)
        
        if res_drivers.status_code == 200:
            # Discover all driver subfolders
            drivers_found = re.findall(r'<ref\s+name="([^"]+)"[^>]*href="([^"]+)"', res_drivers.text)
            
            for dev_raw_name, dev_href in drivers_found:
                if "ObixNetwork" in dev_raw_name:
                    continue
                    
                dev_clean_name = dev_raw_name.replace('$20', ' ').replace('%20', ' ')
                device_url = f"{PARENT_OBIX_URL}{dev_href}"
                
                try:
                    res_dev = requests.get(device_url, headers=headers, verify=False, timeout=5)
                    if res_dev.status_code == 200:
                        points_found = re.findall(r'<ref\s+name="([^"]+)"[^>]*display="([^"]+)"', res_dev.text)
                        
                        for pt_name, display_str in points_found:
                            if "Random" in pt_name:
                                continue
                                
                            clean_pt_name = pt_name.replace('$20', ' ')
                            display_clean = display_str.lower()
                            
                            limits = ROOM_LIMITS.get(clean_pt_name) or ROOM_LIMITS.get(pt_name, ROOM_LIMITS["DEFAULT"])
                            low_lim = limits["low"]
                            high_lim = limits["high"]
                            
                            # TYPE 1: ENUM POINT
                            if any(k in display_clean for k in ["normal", "alarm", "fault", "disable", "disabled"]) and not ("true" in display_clean or "false" in display_clean):
                                if "alarm" in display_clean or "2" in display_clean:
                                    current_state = "ENUM_ALARM"
                                elif "fault" in display_clean or "3" in display_clean:
                                    current_state = "ENUM_FAULT"
                                elif "disable" in display_clean or "disabled" in display_clean or "4" in display_clean:
                                    current_state = "ENUM_DISABLE"
                                else:
                                    current_state = "ENUM_NORMAL"
                                val_out = display_str


                            # TYPE 2: BOOLEAN POINT
                            # A. Pump System (RUN / STOP)
                            elif "pump" in clean_pt_name.lower() or "run" in display_clean or "stop" in display_clean:
                                if "run" in display_clean or "true" in display_clean:
                                    current_state = "PUMP_RUN"
                                    print(" the Pump is running.")
                                else:
                                    current_state = "PUMP_STOP"
                                    print("the Pump is stop.")
                                val_out = display_str

                            # B. ACB System (ON / OFF)
                            elif "acb" in clean_pt_name.lower() or display_clean.strip() in ["on", "off"] or bool(re.search(r'\b(on|off)\b', display_clean)):
                                if "on" in display_clean or "true" in display_clean:
                                    current_state = "ACB_ON"
                                    print(" the ACB is ON.")
                                else:
                                    current_state = "ACB_OFF"
                                    print("the ACB is OFF.")
                                val_out = display_str

                            # C. Smoke / Fire Alarm (TRUE / FALSE)
                            elif "true" in display_clean or "false" in display_clean:
                                current_state = "SMOKE_ALARM" if "true" in display_clean else "SMOKE_NORMAL"
                                val_out = display_str
                                
                            # TYPE 3: NUMERIC POINT
                            else:
                                num_match = re.search(r'([0-9.-]+)', display_str)
                                if not num_match:
                                    continue
                                current_val = float(num_match.group(1))
                                val_out = f"{current_val:.1f}"
                                
                                if current_val > high_lim:
                                    current_state = "HIGH"
                                elif current_val < low_lim:
                                    current_state = "LOW"
                                else:
                                    current_state = "NORMAL"
                            
                            key_id = f"{dev_clean_name}_{clean_pt_name}"
                            live_bms_data[clean_pt_name] = {"val": val_out, "state": current_state, "device": dev_clean_name, "low": low_lim, "high": high_lim}
                            
                            if key_id not in last_states:
                                last_states[key_id] = None
                            
                            print(f"📡 [{dev_clean_name}] -> [{clean_pt_name}]: {display_str} | State: [{current_state}]")
                            
                            if current_state != last_states[key_id]:
                                send_telegram_status(dev_clean_name, clean_pt_name, val_out, current_state, low_lim, high_lim)
                                last_states[key_id] = current_state
                except Exception as e_dev:
                    pass
        else:
            print(f"⚠️ Drivers Root returned HTTP Status {res_drivers.status_code}")
                
    except Exception as e:
        print("⚠️ Error reading Drivers Root:", e)
        
    time.sleep(2)
