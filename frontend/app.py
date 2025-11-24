import streamlit as st
import json
import pandas as pd
import requests
import time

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
tab1, tab2, tab3 = st.tabs(["Ingestion & Configuration", "Email Agent Chat", "Draft Generation"])

# --- Tab 1: Ingestion & Configuration ---
with tab1:
    st.header("Configuration & Ingestion")
    
    st.subheader("System Prompts")
    col1, col2, col3 = st.columns(3)
    
    current_prompts = get_prompts()
    
    with col1:
        cat_prompt = st.text_area("Categorization Prompt", value=current_prompts.get("categorization_prompt", ""), height=150)
    with col2:
        action_prompt = st.text_area("Action Item Prompt", value=current_prompts.get("action_extraction_prompt", ""), height=150)
    with col3:
        reply_prompt = st.text_area("Auto-Reply Prompt", value=current_prompts.get("auto_reply_prompt", ""), height=150)
        
    if st.button("Save Prompts"):
        update_prompt("categorization_prompt", cat_prompt)
        update_prompt("action_extraction_prompt", action_prompt)
        update_prompt("auto_reply_prompt", reply_prompt)
        st.success("Prompts saved!")

    st.divider()
    
    st.subheader("Inbox Ingestion")
    if st.button("Load Mock Inbox & Process"):
        with st.spinner("Processing emails via API..."):
            trigger_ingestion()
        st.success("Inbox processed successfully!")
        
    # Display Data
    data = get_processed_data()
    if data:
        st.subheader("Processed Inbox")
        display_data = []
        for item in data:
            email = item['original_email']
            display_data.append({
                "ID": email['id'],
                "Sender": email['sender'],
                "Subject": email['subject'],
                "Timestamp": email['timestamp'],
                "Category": item['category']
            })
        df = pd.DataFrame(display_data)
        st.dataframe(df, width='stretch')
    else:
        st.info("No processed data found. Click 'Load Mock Inbox' to start.")

# --- Tab 2: Email Agent Chat ---
with tab2:
    st.header("Chat with your Inbox")
    
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    if prompt := st.chat_input("Ask about your emails..."):
        st.chat_message("user").markdown(prompt)
        st.session_state.messages.append({"role": "user", "content": prompt})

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
            
        with st.chat_message("assistant"):
            st.markdown(response)
        st.session_state.messages.append({"role": "assistant", "content": response})

# --- Tab 3: Draft Generation ---
with tab3:
    st.header("Draft Generation")
    
    data = get_processed_data()
    if not data:
        st.warning("Please process the inbox first.")
    else:
        email_options = {f"{item['original_email']['id']}: {item['original_email']['subject']}": item for item in data}
        selected_option = st.selectbox("Select an Email to Reply to", options=list(email_options.keys()))
        
        if selected_option:
            selected_item = email_options[selected_option]
            email_content = selected_item['original_email']['body']
            
            st.text_area("Original Email Body", value=email_content, height=100, disabled=True)
            
            if st.button("Generate Draft Reply"):
                with st.spinner("Drafting via API..."):
                    draft = generate_draft(email_content)
                    st.session_state.current_draft = draft
            
            if 'current_draft' in st.session_state:
                edited_draft = st.text_area("Edit Draft", value=st.session_state.current_draft, height=200)
                if st.button("Save Draft"):
                    st.success("Draft saved! (Simulation)")
