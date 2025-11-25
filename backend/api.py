from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Dict, List, Optional
import os
import json
from .email_agent import EmailAgent

app = FastAPI(title="Email Productivity Agent API")

# Initialize Agent
# We initialize it once when the server starts
agent = EmailAgent()

# Pydantic models for request bodies
class PromptUpdate(BaseModel):
    prompt_type: str
    new_prompt: str

class DraftRequest(BaseModel):
    email_content: str

@app.get("/")
def read_root():
    return {"status": "online", "message": "Email Productivity Agent API"}

@app.get("/prompts")
def get_prompts():
    return agent.prompts

@app.post("/prompts")
def update_prompt(update: PromptUpdate):
    try:
        agent.update_prompt(update.prompt_type, update.new_prompt)
        return {"status": "success", "message": "Prompt updated"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ingest")
def ingest_emails():
    try:
        # Resolve mock_inbox.json relative to the agent file or backend dir
        base_dir = os.path.dirname(os.path.abspath(__file__))
        mock_inbox_path = os.path.join(base_dir, "mock_inbox.json")
        agent.ingest_emails(mock_inbox_path)
        return {"status": "success", "message": "Ingestion complete"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/emails")
def get_emails():
    # Reload processed data from file to ensure we have the latest
    # (Though the agent object might have it in memory, it's safer to read what was saved)
    data = agent._load_processed_data()
    return data

@app.post("/draft")
def generate_draft(request: DraftRequest):
    try:
        draft = agent.draft_reply(request.email_content)
        return {"draft": draft}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class ChatRequest(BaseModel):
    message: str

@app.post("/chat")
def chat_agent(request: ChatRequest):
    try:
        # Load context
        data = agent._load_processed_data()
        context = json.dumps(data, indent=2)
        
        # Call LLM
        response = agent._call_llm(
            "You are a helpful email assistant. Answer questions based on the provided email data.\n"
            "formatting_instructions: \n"
            "- Use Markdown for lists and emphasis (bold/italic).\n"
            "- When listing emails, include the Sender and Subject.\n"
            "- For 'urgent' or 'due' items, highlight the deadline.\n"
            "- If asked to draft a reply, provide the subject and body clearly.",
            f"Data: {context}\n\nQuestion: {request.message}"
        )
        return {"response": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/calendar")
def get_calendar():
    """Get the current calendar data"""
    try:
        from .tools import _load_calendar
        calendar_data = _load_calendar()
        return calendar_data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/reset")
def reset_demo():
    try:
        agent.reset_demo()
        return {"status": "success", "message": "Demo reset successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

