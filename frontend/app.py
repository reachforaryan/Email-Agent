import streamlit as st
import json
import pandas as pd
import requests
import time
import os

# API Configuration
API_URL = "http://127.0.0.1:8000"

# Page Config
st.set_page_config(page_title="Email Productivity Agent", layout="wide")
st.title("Email Productivity Agent")

# Check API Status
try:
    requests.get(f"{API_URL}/")
except requests.exceptions.ConnectionError:
    st.error("Backend API is not running. Please run `uvicorn backend.api:app --reload` in a separate terminal.")
    st.stop()

# Helper functions to call API
def get_prompts():
    response = requests.get(f"{API_URL}/prompts")
    if response.status_code == 200:
        return response.json()
    return {}

def update_prompt(prompt_type, new_prompt):
    requests.post(f"{API_URL}/prompts", json={"prompt_type": prompt_type, "new_prompt": new_prompt})

def trigger_ingestion():
    requests.post(f"{API_URL}/ingest")

def get_processed_data():
    response = requests.get(f"{API_URL}/emails")
    if response.status_code == 200:
        return response.json()
    return []

def generate_draft(content):
    response = requests.post(f"{API_URL}/draft", json={"email_content": content})
    if response.status_code == 200:
        return response.json().get("draft", "")
    return "Error generating draft."

# Tabs
tab1, tab2, tab3, tab4 = st.tabs(["Ingestion & Configuration", "Email Agent Chat", "Draft Generation", "Calendar"])

# --- Tab 1: Ingestion & Configuration ---
with tab1:
    st.header("Configuration & Ingestion")
    
    # Sidebar-like section for prompts (using columns for better layout within tab)
    st.subheader("System Prompts")
    col1, col2, col3 = st.columns(3)
    
    # Assuming an agent object is now in session state for prompt management
    # If not, this part would need to be adapted to use direct API calls as in the original code
    # For now, I'll assume the user intends to introduce an agent object or similar structure
    # and will adapt the prompt fetching/updating to use the existing API calls if no agent is present.
    
    current_prompts = get_prompts() # Using existing API call
    
    with col1:
        cat_prompt = st.text_area("Categorization Prompt", value=current_prompts.get("categorization_prompt", ""), height=150)
    with col2:
        action_prompt = st.text_area("Action Item Prompt", value=current_prompts.get("action_extraction_prompt", ""), height=150)
    with col3:
        reply_prompt = st.text_area("Auto-Reply Prompt", value=current_prompts.get("auto_reply_prompt", ""), height=150)
        
    if st.button("Save Prompts"):
        update_prompt("categorization_prompt", cat_prompt) # Using existing API call
        update_prompt("action_extraction_prompt", action_prompt) # Using existing API call
        update_prompt("auto_reply_prompt", reply_prompt) # Using existing API call
        st.success("Prompts saved!")

    st.divider()
    
    st.subheader("Inbox Ingestion")
    if st.button("Load Mock Inbox & Process"):
        with st.spinner("Processing emails via API..."): # Changed spinner text to reflect API usage
            trigger_ingestion() # Using existing API call
        st.success("Inbox processed successfully!")
        
    # Display Data
    data = get_processed_data()
    if data:
        st.subheader("Processed Inbox")
        
        # Summary Metrics
        total_emails = len(data)
        # value_counts() returns a Series. st.bar_chart handles it, but let's be explicit.
        categories_series = pd.Series([item['category'] for item in data]).value_counts()
        
        col1, col2 = st.columns([1, 2])
        with col1:
            st.metric("Total Emails", total_emails)
        with col2:
            st.bar_chart(categories_series)

        st.divider()
        st.write("### Detailed Email View")

        for item in data:
            email = item['original_email']
            with st.expander(f"[{item['category']}] {email['sender']}: {email['subject']}"):
                col_a, col_b = st.columns(2)
                
                with col_a:
                    st.markdown("**Original Email**")
                    st.caption(f"From: {email['sender']} | Time: {email['timestamp']}")
                    st.text_area("Body", email['body'], height=150, key=f"body_{email['id']}", disabled=True)
                
                with col_b:
                    st.markdown("**Agent Analysis**")
                    st.info(f"**Category:** {item['category']}")
                    
                    st.markdown("**Action Items:**")
                    # Try to parse JSON action items for better display
                    try:
                        actions = json.loads(item['action_items'])
                        # Handle if it's wrapped in a 'tasks' key or just a list
                        if isinstance(actions, dict) and 'tasks' in actions:
                            actions = actions['tasks']
                        
                        if isinstance(actions, list) and actions:
                            for action in actions:
                                priority = action.get('priority', 'Normal')
                                deadline = action.get('deadline', 'None')
                                st.checkbox(f"{action.get('task')} (Due: {deadline})", key=f"task_{email['id']}_{action.get('task')[:10]}")
                        else:
                            st.write("No specific actions found.")
                    except:
                        st.write(item['action_items']) # Fallback to raw text
                    
                    st.markdown("**Draft Reply:**")
                    # Parse draft reply - it can be a dict object or a string
                    draft_data = item['draft_reply']
                    
                    # Check if it's already a dict object
                    if isinstance(draft_data, dict):
                        # Extract subject and body (check both lowercase and capitalized)
                        subject = draft_data.get('subject') or draft_data.get('Subject', '')
                        body = draft_data.get('body') or draft_data.get('Body', '')
                        draft_text = f"Subject: {subject}\n\n{body}"
                    elif isinstance(draft_data, str):
                        # Try to parse if it's a JSON string
                        try:
                            import ast
                            parsed = json.loads(draft_data) if draft_data.strip().startswith('{') else ast.literal_eval(draft_data)
                            if isinstance(parsed, dict):
                                subject = parsed.get('subject') or parsed.get('Subject', '')
                                body = parsed.get('body') or parsed.get('Body', '')
                                draft_text = f"Subject: {subject}\n\n{body}"
                            else:
                                draft_text = draft_data
                        except:
                            draft_text = draft_data
                    else:
                        draft_text = str(draft_data)
                    
                    st.text_area("Draft", draft_text, height=150, key=f"draft_{email['id']}")
                    
                    if 'scheduling_log' in item and item['scheduling_log']:
                        st.markdown("**Scheduling Log:**")
                        st.caption(item['scheduling_log'])
    else:
        st.info("No processed data found. Click 'Load Mock Inbox' to start.")

# --- Tab 2: Email Agent Chat ---
with tab2:
    st.header("Chat with your Inbox")
    
    # Initialize chat history
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Display chat messages from history on app rerun
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # React to user input
    if prompt := st.chat_input("Ask about your emails..."): # Original prompt text
        # Display user message in chat message container
        st.chat_message("user").markdown(prompt)
        # Add user message to chat history
        st.session_state.messages.append({"role": "user", "content": prompt})

        # Agent Logic
        data = get_processed_data()
        if not data:
            response = "Please process the inbox first in Tab 1."
        else:
            # Call /chat endpoint
            try:
                api_res = requests.post(f"{API_URL}/chat", json={"message": prompt})
                if api_res.status_code == 200:
                    response = api_res.json().get("response", "Error getting response.")
                else:
                    response = f"Error: {api_res.text}"
            except Exception as e:
                response = f"Connection Error: {str(e)}"

        # Display assistant response in chat message container
        with st.chat_message("assistant"):
            st.markdown(response)
        # Add assistant response to chat history
        st.session_state.messages.append({"role": "assistant", "content": response})

# --- Tab 3: Draft Generation ---
with tab3:
    st.header("Draft Generation")
    
    data = get_processed_data()
    if not data:
        st.warning("Please process the inbox first.")
    else:
        # Select Email
        email_options = {f"{item['original_email']['id']}: {item['original_email']['subject']}": item for item in data}
        selected_option = st.selectbox("Select an Email to Reply to", options=list(email_options.keys()))
        
        if selected_option:
            selected_item = email_options[selected_option]
            email_content = selected_item['original_email']['body']
            
            st.text_area("Original Email Body", value=email_content, height=100, disabled=True)
            
            if st.button("Generate Draft Reply"):
                with st.spinner("Drafting via API..."): # Changed spinner text to reflect API usage
                    draft = generate_draft(email_content) # Using existing API call
                    st.session_state.current_draft = draft
            
            # Editable Draft Area
            if 'current_draft' in st.session_state:
                edited_draft = st.text_area("Edit Draft", value=st.session_state.current_draft, height=200)
                
                if st.button("Save Draft"):
                    # In a real app, this would save to a 'Drafts' folder or update the JSON
                    st.success("Draft saved! (Simulation)")
                    # The original code didn't have this markdown, adding it to match the provided snippet's behavior
                    # st.markdown(f"**Saved Content:**\n{edited_draft}")

# --- Tab 4: Calendar ---
with tab4:
    st.header("Dynamic Calendar")
    
    # Helper to load calendar from API
    def load_calendar():
        try:
            response = requests.get(f"{API_URL}/calendar")
            if response.status_code == 200:
                return response.json()
            else:
                st.error(f"Failed to load calendar: {response.text}")
                return {}
        except Exception as e:
            st.error(f"Error loading calendar: {str(e)}")
            return {}
        
    calendar_data = load_calendar()
    
    if not calendar_data:
        st.info("No events scheduled yet. Process some emails with deadlines to see them appear here!")
    else:
        # Display as a nice timeline or list
        st.write("### Scheduled Events")
        
        # Sort by date
        sorted_dates = sorted(calendar_data.keys())
        
        for date in sorted_dates:
            with st.container():
                st.markdown(f"#### 📅 {date}")
                events = calendar_data[date]
                
                # Handle both old string format and new object format
                if isinstance(events, str):
                    # Old format - just display as is
                    event_list = events.split('\n')
                    for event in event_list:
                        if event.strip():
                            st.info(event)
                elif isinstance(events, list):
                    # New format - display with email references
                    for event_obj in events:
                        time_str = event_obj.get('time', 'All Day')
                        event_desc = event_obj.get('event', '')
                        email_id = event_obj.get('email_id')
                        
                        if email_id:
                            st.info(f"**{time_str}**: {event_desc}\n\n📧 *From Email ID: {email_id}*")
                        else:
                            st.info(f"**{time_str}**: {event_desc}")

