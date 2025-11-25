import streamlit as st
import json
import pandas as pd
import requests
import time
import os

# API Configuration
API_URL = "http://127.0.0.1:8000"

# Page Config
st.set_page_config(
    page_title="Email Agent",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- Custom CSS for MacOS Premium Theme ---
st.markdown("""
<style>
    /* General Font and Background */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');
    
    body {
        font-family: -apple-system, BlinkMacSystemFont, 'Inter', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        background-color: #FFFFFF; /* Pure White Background */
        color: #1D1D1F; /* Apple Near-Black */
    }
    .stApp {
        background-color: #FFFFFF;
        color: #1D1D1F;
    }

    /* Sidebar Styling */
    section[data-testid="stSidebar"] {
        background-color: #F5F5F7; /* Light Gray Sidebar */
        border-right: 1px solid #D2D2D7;
    }
    
    /* Card Styling (Containers) */
    div[data-testid="stVerticalBlock"] > div[style*="background-color"] {
        background-color: #FFFFFF;
        border-radius: 12px;
        padding: 24px;
        border: 1px solid #E5E5EA; /* Subtle border */
        box-shadow: none; /* Flat design */
        margin-bottom: 16px;
    }
    
    /* Buttons (Primary - Black) */
    div.stButton > button[kind="primary"] {
        background-color: #1D1D1F;
        color: white;
        border: none;
        border-radius: 20px; /* Pill shape */
        font-weight: 500;
        padding: 0.5rem 1.5rem;
        transition: all 0.2s ease;
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #333336;
        box-shadow: 0 4px 12px rgba(0,0,0,0.1);
    }
    
    /* Buttons (Secondary) */
    div.stButton > button[kind="secondary"] {
        background-color: #FFFFFF;
        color: #1D1D1F;
        border: 1px solid #D2D2D7;
        border-radius: 20px;
        font-weight: 500;
    }
    div.stButton > button[kind="secondary"]:hover {
        border-color: #1D1D1F;
        background-color: #F5F5F7;
    }

    /* Headers */
    h1, h2, h3 {
        font-family: -apple-system, BlinkMacSystemFont, 'Inter', sans-serif;
        color: #1D1D1F;
        font-weight: 600;
        letter-spacing: -0.02em;
    }
    
    /* Metrics */
    div[data-testid="stMetricValue"] {
        color: #1D1D1F;
        font-weight: 600;
    }
    div[data-testid="stMetricLabel"] {
        color: #86868B; /* Secondary Text */
    }
    
    /* Expander styling */
    .streamlit-expanderHeader {
        background-color: #FFFFFF;
        border-radius: 8px;
        border: 1px solid #E5E5EA;
        color: #1D1D1F;
    }
    
    /* Inputs */
    .stTextInput > div > div > input {
        border-radius: 8px;
        border: 1px solid #D2D2D7;
        color: #1D1D1F;
    }
    .stTextArea > div > div > textarea {
        border-radius: 8px;
        border: 1px solid #D2D2D7;
        color: #1D1D1F;
    }
    
    /* Clean up padding */
    .block-container {
        padding-top: 3rem;
        padding-bottom: 3rem;
    }
    
    /* Divider */
    hr {
        margin-top: 2rem;
        margin-bottom: 2rem;
        border-color: #E5E5EA;
    }
</style>
""", unsafe_allow_html=True)

# --- Helper Functions ---
def get_prompts():
    try:
        response = requests.get(f"{API_URL}/prompts")
        return response.json() if response.status_code == 200 else {}
    except: return {}

def update_prompt(prompt_type, new_prompt):
    try: requests.post(f"{API_URL}/prompts", json={"prompt_type": prompt_type, "new_prompt": new_prompt})
    except: pass

def trigger_ingestion():
    try: requests.post(f"{API_URL}/ingest")
    except: pass

def get_processed_data():
    try:
        response = requests.get(f"{API_URL}/emails")
        return response.json() if response.status_code == 200 else []
    except: return []

def generate_draft(content):
    try:
        response = requests.post(f"{API_URL}/draft", json={"email_content": content})
        return response.json().get("draft", "") if response.status_code == 200 else "Error generating draft."
    except: return "Error generating draft."

def reset_demo_data():
    try: requests.post(f"{API_URL}/reset")
    except: pass

def load_calendar():
    try:
        response = requests.get(f"{API_URL}/calendar")
        return response.json() if response.status_code == 200 else {}
    except: return {}

# --- Navigation ---
with st.sidebar:
    st.title("Email Agent")
    
    # Navigation Menu
    selected_page = st.radio(
        "Navigate",
        ["Inbox", "Chat", "Drafts", "Calendar", "Settings"],
        label_visibility="collapsed"
    )
    
    st.divider()
    
    # Global Actions
    st.caption("Quick Actions")
    if st.button("Sync Inbox", type="primary", use_container_width=True):
        with st.spinner("Syncing..."):
            trigger_ingestion()
        st.success("Synced")
        time.sleep(0.5)
        st.rerun()
        
    if st.button("Reset Demo", type="secondary", use_container_width=True):
        with st.spinner("Resetting..."):
            reset_demo_data()
        st.success("Reset")
        time.sleep(0.5)
        st.rerun()

# --- Main Content Area ---

# 1. INBOX PAGE
if selected_page == "Inbox":
    st.title("Inbox")
    
    data = get_processed_data()
    
    if not data:
        st.info("Inbox is empty. Click 'Sync Inbox' in the sidebar to load emails.")
    else:
        # Metrics Row
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Emails", len(data))
        with col2:
            unread_count = len(data) # Assuming all are unread for demo
            st.metric("Unread", unread_count)
        with col3:
            # Simple category breakdown
            categories = [item['category'] for item in data]
            top_cat = max(set(categories), key=categories.count) if categories else "None"
            st.metric("Top Category", top_cat)
            
        st.divider()
        
        # Email List
        for item in data:
            email = item['original_email']
            
            # Card-like container for each email
            with st.container():
                # Header line
                c1, c2 = st.columns([3, 1])
                with c1:
                    st.subheader(email['subject'])
                    st.caption(f"{email['sender']} • {email['timestamp']}")
                with c2:
                    st.markdown(f"**{item['category']}**")
                
                # Content
                with st.expander("View Details"):
                    ec1, ec2 = st.columns(2)
                    with ec1:
                        st.markdown("#### Message")
                        st.text_area("Body", email['body'], height=150, disabled=True, key=f"body_{email['id']}")
                    
                    with ec2:
                        st.markdown("#### Agent Analysis")
                        
                        # Action Items
                        st.markdown("**Action Items**")
                        try:
                            actions = json.loads(item['action_items'])
                            if isinstance(actions, dict) and 'tasks' in actions: actions = actions['tasks']
                            if isinstance(actions, list) and actions:
                                for action in actions:
                                    st.checkbox(f"{action.get('task')} (Due: {action.get('deadline')})", key=f"task_{email['id']}_{action.get('task')[:5]}")
                            else:
                                st.write("No actions detected.")
                        except:
                            st.write(str(item['action_items'])[:100] + "...")

                        # Draft Preview
                        st.markdown("**Draft Reply**")
                        draft_data = item.get('draft_reply', '')
                        draft_text = ""
                        if isinstance(draft_data, dict):
                            draft_text = f"Subject: {draft_data.get('subject', '')}\n\n{draft_data.get('body', '')}"
                        elif isinstance(draft_data, str):
                            draft_text = draft_data
                        
                        st.code(draft_text, language="text")

# 2. CHAT PAGE
elif selected_page == "Chat":
    st.title("Copilot Chat")
    
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # Suggested Prompts / Quick Actions
    st.write("###### Quick Actions")
    col1, col2, col3, col4 = st.columns(4)
    
    prompt_to_send = None
    
    with col1:
        if st.button("🚨 Urgent Emails", use_container_width=True):
            prompt_to_send = "What are the urgent emails I need to attend to?"
    with col2:
        if st.button("📅 Due Today", use_container_width=True):
            prompt_to_send = "What items are due today or tomorrow?"
    with col3:
        if st.button("📝 Summarize All", use_container_width=True):
            prompt_to_send = "Summarize my unread emails in a bulleted list."
    with col4:
        if st.button("✍️ Draft Reply", use_container_width=True):
            prompt_to_send = "Help me draft a reply to the most recent important email."

    # Handle button click or manual input
    if prompt := st.chat_input("Ask about your emails...") or prompt_to_send:
        # If it came from a button, we need to display it manually as if the user typed it
        if prompt_to_send:
             # A small hack to make it look like user input if it wasn't typed
             pass
        
        st.chat_message("user").markdown(prompt)
        st.session_state.messages.append({"role": "user", "content": prompt})

        data = get_processed_data()
        if not data:
            response = "Please sync the inbox first."
        else:
            try:
                with st.spinner("Thinking..."):
                    api_res = requests.post(f"{API_URL}/chat", json={"message": prompt})
                    response = api_res.json().get("response", "Error getting response.") if api_res.status_code == 200 else f"Error: {api_res.text}"
            except Exception as e:
                response = f"Connection Error: {str(e)}"

        with st.chat_message("assistant"):
            st.markdown(response)
        st.session_state.messages.append({"role": "assistant", "content": response})

# 3. DRAFTS PAGE
elif selected_page == "Drafts":
    st.title("Draft Composer")
    
    data = get_processed_data()
    if not data:
        st.warning("Inbox empty. Sync to see emails.")
    else:
        email_options = {f"{item['original_email']['id']}: {item['original_email']['subject']}": item for item in data}
        selected_option = st.selectbox("Select Email to Reply", options=list(email_options.keys()))
        
        if selected_option:
            selected_item = email_options[selected_option]
            
            col1, col2 = st.columns(2)
            with col1:
                st.markdown("#### Original Message")
                st.info(selected_item['original_email']['body'])
            
            with col2:
                st.markdown("#### Draft")
                if st.button("Generate AI Draft", type="primary"):
                    with st.spinner("Generating..."):
                        draft = generate_draft(selected_item['original_email']['body'])
                        st.session_state.current_draft = draft
                
                current_val = st.session_state.get('current_draft', '')
                edited_draft = st.text_area("Content", value=current_val, height=300)
                
                if st.button("Send / Save"):
                    st.success("Draft saved successfully.")

# 4. CALENDAR PAGE
elif selected_page == "Calendar":
    st.title("Calendar")
    
    calendar_data = load_calendar()
    
    if not calendar_data:
        st.info("No events scheduled.")
    else:
        sorted_dates = sorted(calendar_data.keys())
        
        for date in sorted_dates:
            st.subheader(date)
            events = calendar_data[date]
            
            # Container for each day's events
            with st.container():
                if isinstance(events, list):
                    for event in events:
                        time_str = event.get('time', 'All Day')
                        desc = event.get('event', '')
                        # Simple row layout
                        c1, c2 = st.columns([1, 4])
                        c1.markdown(f"**{time_str}**")
                        c2.write(desc)
                        st.divider()
                elif isinstance(events, str):
                    st.write(events)

# 5. SETTINGS PAGE
elif selected_page == "Settings":
    st.title("Settings")
    
    st.subheader("System Prompts")
    current_prompts = get_prompts()
    
    cat_prompt = st.text_area("Categorization Prompt", value=current_prompts.get("categorization_prompt", ""))
    action_prompt = st.text_area("Action Extraction Prompt", value=current_prompts.get("action_extraction_prompt", ""))
    reply_prompt = st.text_area("Auto-Reply Prompt", value=current_prompts.get("auto_reply_prompt", ""))
    
    if st.button("Save Configuration", type="primary"):
        update_prompt("categorization_prompt", cat_prompt)
        update_prompt("action_extraction_prompt", action_prompt)
        update_prompt("auto_reply_prompt", reply_prompt)
        st.success("Configuration saved.")
