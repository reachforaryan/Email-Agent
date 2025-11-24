import json
import os
import time
import google.generativeai as genai
from dotenv import load_dotenv
from typing import List, Dict, Any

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
            self.model = genai.GenerativeModel(model_name)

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
                response = self.model.generate_content(full_prompt)
                return response.text.strip()
            except Exception as e:
                if "429" in str(e) or "quota" in str(e).lower():
                    wait_time = (2 ** attempt) * 2  # Exponential backoff: 2s, 4s, 8s
                    print(f"Rate limit hit. Retrying in {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    return f"[Error calling Gemini: {str(e)}]"
        
        return "[Error: Max retries exceeded]"

    def ingest_emails(self, json_file: str):
        """
        Iterate through the mock inbox and apply prompts to every email.
        Updates existing emails if content has changed.
        """
        if not os.path.exists(json_file):
            print(f"Error: File {json_file} not found.")
            return

        with open(json_file, 'r') as f:
            emails = json.load(f)

        # Create a map of ID -> Processed Item for quick lookup
        processed_map = {item['original_email']['id']: item for item in self.processed_data}
        
        emails_to_process = []
        
        for email in emails:
            eid = email['id']
            # Check if new or changed
            if eid not in processed_map:
                print(f"New email found: {eid}")
                emails_to_process.append(email)
            else:
                # Check if content changed (simple string comparison of body/subject)
                existing_email = processed_map[eid]['original_email']
                if existing_email['body'] != email['body'] or existing_email['subject'] != email['subject']:
                    print(f"Email {eid} has changed. Re-processing.")
                    # Remove old entry from processed_data list to avoid duplicates
                    self.processed_data = [item for item in self.processed_data if item['original_email']['id'] != eid]
                    emails_to_process.append(email)
        
        if not emails_to_process:
            print("No new or changed emails to process.")
            return

        print(f"Ingesting {len(emails_to_process)} emails...")

        for i, email in enumerate(emails_to_process):
            print(f"Processing email ID: {email['id']} ({i+1}/{len(emails_to_process)})...")
            
            # 1. Categorize
            category = self._call_llm(self.prompts.get("categorization_prompt", ""), email['body'])
            
            # 2. Extract Action Items
            actions = self._call_llm(self.prompts.get("action_extraction_prompt", ""), email['body'])
            
            # 3. Draft Reply (Safety: Generate only, do not send)
            draft = self.draft_reply(email['body'])

            processed_email = {
                "original_email": email,
                "category": category,
                "action_items": actions,
                "draft_reply": draft
            }
            self.processed_data.append(processed_email)
            
            # Save incrementally
            self._save_results()
            
            # Add a small delay to be nice to the rate limit
            time.sleep(1)
        
        print("Ingestion complete. Results saved.")

    def draft_reply(self, email_content: str) -> str:
        """
        Generates a response but returns it as a string.
        SAFETY: This method NEVER calls a send function.
        """
        reply_draft = self._call_llm(self.prompts.get("auto_reply_prompt", ""), email_content)
        return reply_draft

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
