import json
import os
import time
import google.generativeai as genai
from dotenv import load_dotenv
from typing import List, Dict, Any
from .tools import tools_list

# Load environment variables
load_dotenv()

class EmailAgent:
    def __init__(self, prompts_file: str = "prompts.json", storage_file: str = "processed_emails.json", model_name: str = "gemini-2.0-flash-lite-preview-02-05"):
        """
        Initialize the EmailAgent with paths to prompts and storage.
        """
        # Resolve paths relative to this file (backend directory)
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.prompts_file = os.path.join(base_dir, prompts_file)
        self.storage_file = os.path.join(base_dir, storage_file)
        
        self.prompts = self._load_prompts()
        self.processed_data = self._load_processed_data()
        
        # Configure Gemini
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            print("Warning: GEMINI_API_KEY not found in environment variables.")
        else:
            genai.configure(api_key=api_key)
            # Initialize model WITH tools
            self.model = genai.GenerativeModel(model_name, tools=tools_list)

    def _load_prompts(self) -> Dict[str, str]:
        """
        Load user-defined prompts from a local JSON file.
        """
        if not os.path.exists(self.prompts_file):
            # Default prompts if file doesn't exist
            return {
                "categorization_prompt": "Categorize this email.",
                "action_extraction_prompt": "Extract action items.",
                "auto_reply_prompt": "Draft a reply."
            }
        with open(self.prompts_file, 'r') as f:
            return json.load(f)

    def _load_processed_data(self) -> List[Dict]:
        """
        Load previously processed emails to avoid re-processing.
        """
        if os.path.exists(self.storage_file):
            with open(self.storage_file, 'r') as f:
                try:
                    return json.load(f)
                except json.JSONDecodeError:
                    return []
        return []

    def _save_results(self):
        """
        Save processed emails and their metadata to a local JSON file.
        """
        with open(self.storage_file, 'w') as f:
            json.dump(self.processed_data, f, indent=2)

    def _call_llm(self, prompt: str, content: str, retries: int = 3) -> str:
        """
        Call Gemini API with retry logic for rate limits.
        """
        if not hasattr(self, 'model'):
            return "[Mock Output: GEMINI_API_KEY not set]"
            
        full_prompt = f"{prompt}\n\nEmail Content:\n{content}"
        
        for attempt in range(retries):
            try:
                # For simple calls (categorization/extraction), we might not need tools, 
                # but it's fine to leave them enabled or disable them for speed if needed.
                # Here we just use the standard generate_content.
                response = self.model.generate_content(full_prompt)
                return response.text.strip()
            except Exception as e:
                error_str = str(e)
                
                # Check if it's a rate limit error
                if "429" in error_str or "quota" in error_str.lower() or "rate" in error_str.lower():
                    # Try to extract retry delay from error message
                    retry_delay = None
                    if "retry in" in error_str.lower():
                        # Extract seconds from message like "Please retry in 52.759871342s"
                        import re
                        match = re.search(r'retry in (\d+(?:\.\d+)?)', error_str.lower())
                        if match:
                            retry_delay = float(match.group(1))
                    
                    # If no specific delay found, use exponential backoff with longer delays
                    if retry_delay is None:
                        retry_delay = min((2 ** attempt) * 10, 60)  # 10s, 20s, 40s, max 60s
                    
                    # Cap at 60 seconds for safety
                    retry_delay = min(retry_delay, 60)
                    
                    if attempt < retries - 1:
                        print(f"Rate limit hit. Waiting {retry_delay:.1f}s before retry {attempt + 1}/{retries}...")
                        time.sleep(retry_delay)
                    else:
                        print(f"Rate limit exceeded after {retries} attempts. Skipping this call.")
                        return f"[Skipped due to rate limit: {error_str[:100]}]"
                else:
                    # Non-rate-limit error
                    return f"[Error calling Gemini: {error_str[:100]}]"
        
        return "[Error: Max retries exceeded]"

    def ingest_emails(self, inbox_file: str):
        """
        Processes a list of emails from a JSON file, categorizing them,
        extracting action items, drafting replies, and saving the results.
        """
        if not os.path.exists(inbox_file):
            print(f"Error: Inbox file not found at {inbox_file}")
            return

        with open(inbox_file, 'r') as f:
            inbox = json.load(f)

        print(f"Processing {len(inbox)} emails...")

        for email in inbox:
            email_id = email.get('id')
            if any(p_email['original_email'].get('id') == email_id for p_email in self.processed_data):
                print(f"Email {email_id} already processed. Skipping.")
                continue

            print(f"Processing email: {email.get('subject', 'No Subject')} (ID: {email_id})")

            # 1. Categorize
            category = self._call_llm(self.prompts.get("categorization_prompt", ""), email['body'])
            
            # 2. Extract Action Items
            actions = self._call_llm(self.prompts.get("action_extraction_prompt", ""), email['body'])
            
            # 2.5 Agentic Scheduling (New)
            # We ask the agent to check if there are deadlines and schedule them.
            scheduling_result = self.process_scheduling(email['body'], actions, email_id=email['id'])
            if scheduling_result:
                print(f"Scheduling Action: {scheduling_result}")

            # 3. Draft Reply (Safety: Generate only, do not send)
            draft = self.draft_reply(email['body'])

            processed_email = {
                "original_email": email,
                "category": category,
                "action_items": actions,
                "draft_reply": draft,
                "scheduling_log": scheduling_result # Store what the agent did
            }
            self.processed_data.append(processed_email)
            
            # Save incrementally
            self._save_results()
            
            # Add a delay between emails to avoid rate limits
            # Each email makes ~3-4 API calls, so we need to pace ourselves
            if i < len(emails) - 1:  # Don't wait after the last email
                print(f"⏳ Waiting 3 seconds before next email to respect rate limits...")
                time.sleep(3)
        
        print("Ingestion complete. Results saved.")

    def process_scheduling(self, email_content: str, action_items: str, email_id: int = None) -> str:
        """
        Uses the agent to decide if an event needs to be added to the calendar.
        """
        if not hasattr(self, 'model'):
            return ""

        prompt = f"""
        You are a scheduling assistant. Analyze the email and extracted action items to find deadlines or time-sensitive events.
        
        TODAY'S DATE: 2025-11-24 (November 24, 2025)
        
        Your task:
        1. Identify any deadlines, meetings, or time-sensitive events
        2. Calculate the exact date for relative time expressions
        3. Use the 'add_calendar_event' tool to schedule them
        
        IMPORTANT: When calling add_calendar_event, you MUST pass email_id={email_id}
        
        Examples of relative dates to handle:
        - "in 3 days" → 2025-11-27
        - "next Friday" → 2025-11-29 (if today is Sunday Nov 24)
        - "next Monday" → 2025-11-25
        - "next Tuesday" → 2025-12-03
        - "next week" → 2025-12-01 (approximate)
        - "by Friday" → 2025-11-29
        - "by Wednesday" → 2025-11-27
        - "tomorrow" → 2025-11-25
        - "EOD" or "end of day" → 2025-11-24 at 5 PM
        
        For events like "password expires in 3 days", create a reminder event.
        For meetings like "call on Thursday", schedule the meeting.
        
        If you find a deadline or time-sensitive event, call add_calendar_event with:
        - event: Brief description of what needs to be done
        - date: The calculated date in YYYY-MM-DD format
        - time: Specific time if mentioned, otherwise "All Day"
        - email_id: {email_id}
        
        If no specific deadline is found, respond with: "No specific deadline found to schedule."
        """
        
        full_prompt = f"""
        {prompt}
        
        Email Content: {email_content}
        
        Extracted Action Items: {action_items}
        """
        
        # Start a chat to enable tool use
        chat = self.model.start_chat(enable_automatic_function_calling=True)
        try:
            response = chat.send_message(full_prompt)
            return response.text.strip()
        except Exception as e:
            return f"Error scheduling: {str(e)}"

    def draft_reply(self, email_content: str) -> str:
        """
        Generates a response using Agentic Workflow (Tools).
        SAFETY: This method NEVER calls a send function.
        """
        if not hasattr(self, 'model'):
            return "[Mock Output: GEMINI_API_KEY not set]"

        prompt = self.prompts.get("auto_reply_prompt", "")
        full_prompt = f"""
        {prompt}
        
        You have access to the following tools to help you draft a better reply:
        - check_calendar(day): Check availability.
        - search_knowledge_base(query): Look up policies or project info.
        
        Use these tools if the email asks about schedule or specific company info.
        If no tool is needed, just draft the reply.
        
        Email Content:
        {email_content}
        """
        
        # Use automatic function calling (chat session is easier for multi-turn tool use)
        chat = self.model.start_chat(enable_automatic_function_calling=True)
        
        try:
            response = chat.send_message(full_prompt)
            return response.text.strip()
        except Exception as e:
            return f"[Error in Agentic Draft: {str(e)}]"

    def update_prompt(self, prompt_type: str, new_prompt: str):
        """
        Update a specific prompt and save to state.
        """
        self.prompts[prompt_type] = new_prompt
        with open(self.prompts_file, 'w') as f:
            json.dump(self.prompts, f, indent=2)

# Example usage:
if __name__ == "__main__":
    agent = EmailAgent()
    # Resolve mock_inbox.json relative to this file
    base_dir = os.path.dirname(os.path.abspath(__file__))
    mock_inbox_path = os.path.join(base_dir, "mock_inbox.json")
    agent.ingest_emails(mock_inbox_path)
