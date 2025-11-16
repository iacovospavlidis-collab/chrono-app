from datetime import datetime, timedelta
import random
import time
import os
import re
import streamlit as st
from openai import OpenAI

# =========================
# 0) OpenAI-klient
# =========================
if "OPENAI_API_KEY" not in os.environ and hasattr(st, "secrets"):
    os.environ["OPENAI_API_KEY"] = st.secrets.get("OPENAI_API_KEY", "")

client = OpenAI()

# =========================
# 1) UI
# =========================
st.title("Chrono – Din mötesassistent")

# =========================
# 2) Klas arbetstider
# =========================
WORK_START_HOUR = 8
WORK_END_HOUR = 17
WORK_DAYS = set(range(0, 5))  # Måndag–Fredag

def weekday_to_swedish(english_day):
    days = {
        "Monday": "måndag", "Tuesday": "tisdag", "Wednesday": "onsdag",
        "Thursday": "torsdag", "Friday": "fredag", "Saturday": "lördag", "Sunday": "söndag",
    }
    return days.get(english_day, english_day)

def month_to_swedish(english_month):
    months = {
        "January": "januari", "February": "februari", "March": "mars", "April": "april",
        "May": "maj", "June": "juni", "July": "juli", "August": "augusti",
        "September": "september", "October": "oktober", "November": "november", "December": "december",
    }
    return months.get(english_month, english_month)

# =========================
# 3) Fejkad kalender (demo)
# =========================
fake_calendar = [
    {"start": datetime(2025, 11, 18, 10, 30), "end": datetime(2025, 11, 18, 11, 30)},
    {"start": datetime(2025, 11, 19, 14, 0), "end": datetime(2025, 11, 19, 15, 0)},
    {"start": datetime(2025, 11, 20, 9, 0), "end": datetime(2025, 11, 20, 10, 0)},
]

def generate_availability_preview():
    """Returnerar tre slumpmässiga lediga tider inom kommande 5 vardagar."""
    now = datetime.now()
    all_slots = []

    for day_offset in range(6):
        day = now + timedelta(days=day_offset)
        if day.weekday() not in WORK_DAYS:
            continue
        for hour in range(WORK_START_HOUR, WORK_END_HOUR):
            slot_start = day.replace(hour=hour, minute=0, second=0, microsecond=0)
            slot_end = slot_start + timedelta(hours=1)
            if day_offset == 0 and slot_start < now:
                continue
            if not any(m["start"] <= slot_start < m["end"] for m in fake_calendar):
                all_slots.append((slot_start, slot_end))

    sample_slots = random.sample(all_slots, 3) if len(all_slots) >= 3 else all_slots
    sample_slots.sort()

    result = []
    for start, end in sample_slots:
        day_swe = weekday_to_swedish(start.strftime("%A"))
        month_swe = month_to_swedish(start.strftime("%B"))
        result.append(f"{day_swe} {start.day} {month_swe} kl {start.strftime('%H:%M')}-{end.strftime('%H:%M')}")
    return result

# =========================
# 4) GPT-systemprompt
# =========================
SYSTEM_PROMPT = f"""
Du är Chrono, en professionell svensk mötesassistent som hjälper användare att boka möten med Klas.

Fakta:
- Klas arbetar på NovaConstruct AB som projektledare inom byggproduktion.
- Klas har arbetstid vardagar {WORK_START_HOUR}:00–{WORK_END_HOUR}:00.
- Alla möten är 1 timme långa.
- Du använder inga emojis.
- Du ska inte själv bekräfta tider, utan endast visa tillgänglighet och ställa följdfrågor.

Ditt flöde:
1. Fråga efter användarens namn, titel och företag.
2. Be om en kort mötesbeskrivning.
3. Visa tillgängliga tider (från kontexten).
4. När användaren föreslår en tid, svara naturligt men låt koden fråga om bekräftelse.
"""

# =========================
# 5) Initiering
# =========================
if "messages" not in st.session_state:
    st.session_state["messages"] = [
        {"role": "assistant", "content": "Hej! Jag heter Chrono och hjälper dig boka ett möte med Klas. Kan jag börja med att få ditt namn, titel och vilket företag du representerar?"}
    ]
if "pending_meeting_time" not in st.session_state:
    st.session_state["pending_meeting_time"] = None

# =========================
# 6) Visa historik
# =========================
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# =========================
# 7) GPT-funktion
# =========================
def chat_with_gpt(messages):
    available_slots = generate_availability_preview()
    context_text = "Klas är tillgänglig följande tider:\n" + "\n".join([f"- {s}" for s in available_slots])
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.4,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "assistant", "content": context_text},
            *messages
        ],
    )
    return response.choices[0].message.content.strip()

# =========================
# 8) Chatflöde
# =========================
if user_input := st.chat_input("Skriv ditt svar här..."):
    with st.chat_message("user"):
        st.markdown(user_input)
    st.session_state["messages"].append({"role": "user", "content": user_input})

    with st.chat_message("assistant"):
        thinking = st.empty()
        thinking.markdown("_Chrono skriver..._")
        time.sleep(1.0)

        # ====== STEG 1: Om kunden redan föreslagit en tid och nu svarar ja/nej ======
        if st.session_state["pending_meeting_time"]:
            user_lower = user_input.lower().strip()

            # ✅ Förstår "ja tack", "ja bekräfta", "okej", "bekräfta" osv.
            if any(word in user_lower for word in ["ja", "japp", "okej", "yes", "bekräfta", "självklart"]):
                start_time = st.session_state["pending_meeting_time"]
                end_time = (datetime.strptime(start_time, "%H:%M") + timedelta(hours=1)).strftime("%H:%M")

                # 🔜 Här kommer Google Calendar API-anropet ligga i framtiden
                # event_id = create_google_event(start_time, end_time, user_name, meeting_description)

                thinking.markdown(f"Jag skickar en mötesförfrågan till Klas för {start_time}-{end_time}. Vänta ett ögonblick medan jag inväntar svar...")
                time.sleep(2.5)

                # 🔜 I framtiden ersätts denna slump med status från Google Calendar
                if random.random() > 0.2:
                    confirmation = f"Klas har accepterat mötesförfrågan. Mötet är nu bekräftat och en kalenderinbjudan skickas till dig för {start_time}-{end_time}."
                else:
                    confirmation = "Klas kunde tyvärr inte den tiden. Vill du att jag föreslår andra lediga tider?"

                thinking.markdown(confirmation)
                st.session_state["messages"].append({"role": "assistant", "content": confirmation})
                st.session_state["pending_meeting_time"] = None

            # ✅ Förstår "nej tack", "inte", "avböj", etc.
            elif any(word in user_lower for word in ["nej", "no", "nej tack", "avböj", "inte"]):
                st.session_state["pending_meeting_time"] = None
                msg = "Okej, ingen förfrågan skickas. Vill du välja en annan tid?"
                thinking.markdown(msg)
                st.session_state["messages"].append({"role": "assistant", "content": msg})

            else:
                msg = "Jag förstod inte riktigt. Vill du bekräfta eller avböja mötesförfrågan?"
                thinking.markdown(msg)
                st.session_state["messages"].append({"role": "assistant", "content": msg})

        # ====== STEG 2: Om kunden föreslår en ny tid ======
        else:
            time_match = re.search(r"(\d{1,2})[:.]?(\d{2})?", user_input)
            if time_match:
                hour = int(time_match.group(1))
                if WORK_START_HOUR <= hour < WORK_END_HOUR:
                    start_time = f"{hour:02d}:00"
                    date_str = datetime.now().strftime("%-d %B")  # t.ex. '13 november'
                    confirm_msg = f"Vill du bekräfta att en mötesförfrågan skickas till Klas den {date_str} kl {start_time}-{(hour + 1):02d}:00?"
                    st.session_state["pending_meeting_time"] = start_time
                    thinking.markdown(confirm_msg)
                    st.session_state["messages"].append({"role": "assistant", "content": confirm_msg})
                else:
                    invalid = "Klas tar endast möten mellan 08:00 och 17:00. Vill du välja en annan tid inom det intervallet?"
                    thinking.markdown(invalid)
                    st.session_state["messages"].append({"role": "assistant", "content": invalid})
            else:
                reply = chat_with_gpt(st.session_state["messages"])
                thinking.markdown(reply)
                st.session_state["messages"].append({"role": "assistant", "content": reply})
