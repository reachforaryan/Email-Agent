import json
import os
import threading
from typing import Dict, Any, List

# Resolve path to calendar.json relative to this file
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CALENDAR_FILE = os.path.join(BASE_DIR, "calendar.json")
CALENDAR_LOCK = threading.Lock()

def _load_calendar() -> Dict[str, List[Dict]]:
    """Load calendar data. Structure: {date: [{"time": "...", "event": "...", "email_id": ...}]}"""
    if os.path.exists(CALENDAR_FILE):
        with open(CALENDAR_FILE, 'r') as f:
            try:
                data = json.load(f)
                # Migrate old format if needed
                if data and isinstance(list(data.values())[0], str):
                    # Old format detected, migrate
                    migrated = {}
                    for date, events_str in data.items():
                        migrated[date] = [{"time": "All Day", "event": events_str, "email_id": None}]
                    return migrated
                return data
            except json.JSONDecodeError:
                return {}
    return {}

def _save_calendar(data: Dict[str, List[Dict]]):
    with open(CALENDAR_FILE, 'w') as f:
        json.dump(data, f, indent=2)

def check_calendar(day: str) -> str:
    """
    Checks the user's calendar for a specific day.
    Args:
        day: The day to check (e.g., "Monday", "2025-11-24").
    Returns:
        A string summary of the schedule.
    """
    calendar = _load_calendar()
    day_lower = day.lower()
    
    # Simple partial match for demo purposes
    for date, events in calendar.items():
        if date.lower() in day_lower or day_lower in date.lower():
            event_strs = [f"{e['time']}: {e['event']}" for e in events]
            return f"Schedule for {date}:\n" + "\n".join(event_strs)
            
    return f"No specific events found for {day}."

def add_calendar_event(event: str, date: str, time: str = "All Day", email_id: int = None) -> str:
    """
    Adds an event to the calendar with email reference.
    Args:
        event: Description of the event (e.g., "Meeting with Bob").
        date: Date of the event (e.g., "2025-11-25").
        time: Time of the event (e.g., "2 PM").
        email_id: ID of the email this event is from (optional).
    Returns:
        Confirmation message.
    """
    print(f"🔧 TOOL CALL: add_calendar_event(event='{event}', date='{date}', email_id={email_id})")
    
    with CALENDAR_LOCK:
        calendar = _load_calendar()
        
        event_obj = {
            "time": time,
            "event": event,
            "email_id": email_id
        }
        
        # Append to existing events for that date or create new
        if date in calendar:
            calendar[date].append(event_obj)
        else:
            calendar[date] = [event_obj]
            
        _save_calendar(calendar)
        
    print(f"✅ Calendar updated for {date}")
    return f"Successfully added '{event}' to calendar for {date} at {time}."

def search_knowledge_base(query: str) -> str:
    """
    Searches the company knowledge base for policies or project info.
    Args:
        query: The search query.
    Returns:
        Relevant information.
    """
    kb = {
        "remote work": "Employees can work remotely up to 3 days a week.",
        "expense policy": "Meals under $30 do not require a receipt.",
        "project alpha": "Project Alpha is currently in Phase 2. Deadline is Dec 15th.",
        "marketing spend": "Q4 Marketing budget is $50k. $30k spent so far.",
    }
    query_lower = query.lower()
    results = []
    for key, value in kb.items():
        if key in query_lower or query_lower in key:
            results.append(f"{key.title()}: {value}")
    
    if results:
        return "\n".join(results)
    return "No relevant information found in the knowledge base."

# List of tools for Gemini
tools_list = [check_calendar, add_calendar_event, search_knowledge_base]
