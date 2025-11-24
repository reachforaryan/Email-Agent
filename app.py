import streamlit as st
import json
import os
import pandas as pd
from email_agent import EmailAgent

# Page Config
st.set_page_config(page_title="Email Productivity Agent", layout="wide")
st.title("Email Productivity Agent")

# Initialize Agent
if 'agent' not in st.session_state:
    st.session_state.agent = EmailAgent()

# Helper to load processed data
def load_processed_data():
    if os.path.exists("processed_emails.json"):
        with open("processed_emails.json", "r") as f:
            return json.load(f)
    return []

# Tabs
tab1, tab2, tab3 = st.tabs(["Ingestion & Configuration", "Email Agent Chat", "Draft Generation"])

# --- Tab 1: Ingestion & Configuration ---
with tab1:
    st.header("Configuration & Ingestion")
    
    # Sidebar-like section for prompts (using columns for better layout within tab)
    st.subheader("System Prompts")
    col1, col2, col3 = st.columns(3)
    
    current_prompts = st.session_state.agent.prompts
    
    with col1:
        cat_prompt = st.text_area("Categorization Prompt", value=current_prompts.get("categorization_prompt", ""), height=150)
    with col2:
        action_prompt = st.text_area("Action Item Prompt", value=current_prompts.get("action_extraction_prompt", ""), height=150)
    with col3:
        reply_prompt = st.text_area("Auto-Reply Prompt", value=current_prompts.get("auto_reply_prompt", ""), height=150)
        
    if st.button("Save Prompts"):
        st.session_state.agent.update_prompt("categorization_prompt", cat_prompt)
        st.session_state.agent.update_prompt("action_extraction_prompt", action_prompt)
        st.session_state.agent.update_prompt("auto_reply_prompt", reply_prompt)
        st.success("Prompts saved!")

    st.divider()
    
    st.subheader("Inbox Ingestion")
    if st.button("Load Mock Inbox & Process"):
        with st.spinner("Processing emails..."):
            st.session_state.agent.ingest_emails("mock_inbox.json")
        st.success("Inbox processed successfully!")
        
    # Display Data
    data = load_processed_data()
    if data:
        st.subheader("Processed Inbox")
        # Flatten data for display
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
    
    # Initialize chat history
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Display chat messages from history on app rerun
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # React to user input
    if prompt := st.chat_input("Ask about your emails (e.g., 'What tasks do I have?')..."):
        # Display user message in chat message container
        st.chat_message("user").markdown(prompt)
        # Add user message to chat history
        st.session_state.messages.append({"role": "user", "content": prompt})

        # Agent Logic
        data = load_processed_data()
        if not data:
            response = "Please process the inbox first in Tab 1."
        else:
            # Simple context injection
            context = json.dumps(data, indent=2)
            # We use the agent's internal LLM call method for the chat
            # Construct a prompt for the chat
            chat_system_prompt = f"""
            You are an Email Productivity Assistant. You have access to the user's processed inbox data below.
            Answer the user's question based ONLY on this data.
            
            Data:
            {context}
            
            User Question: {prompt}
            """
            
            with st.spinner("Thinking..."):
                # Re-using the _call_llm method, but we might want a cleaner way. 
                # Since _call_llm takes (prompt, content), we can pass the system prompt as 'prompt' and empty content, 
                # or split it. Let's pass the instruction as prompt and data as content.
                response = st.session_state.agent._call_llm(
                    "You are an helpful assistant. Answer the question based on the provided email data.",
                    f"Data: {context}\n\nQuestion: {prompt}"
                )

        # Display assistant response in chat message container
        with st.chat_message("assistant"):
            st.markdown(response)
        # Add assistant response to chat history
        st.session_state.messages.append({"role": "assistant", "content": response})

# --- Tab 3: Draft Generation ---
with tab3:
    st.header("Draft Generation")
    
    data = load_processed_data()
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
                with st.spinner("Drafting..."):
                    draft = st.session_state.agent.draft_reply(email_content)
                    st.session_state.current_draft = draft
            
            # Editable Draft Area
            if 'current_draft' in st.session_state:
                edited_draft = st.text_area("Edit Draft", value=st.session_state.current_draft, height=200)
                
                if st.button("Save Draft"):
                    # In a real app, this would save to a 'Drafts' folder or update the JSON
                    st.success("Draft saved! (Simulation)")
                    st.markdown(f"**Saved Content:**\n{edited_draft}")
