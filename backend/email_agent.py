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
                # Use start_chat with automatic function calling to handle potential tool use
                # This prevents "Could not convert part.function_call to text" errors
                chat = self.model.start_chat(enable_automatic_function_calling=True)
                response = chat.send_message(full_prompt)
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

    def process_email_unified(self, email: Dict, retries: int = 3) -> Dict:
        """
        Process an email with a SINGLE unified LLM call.
        Returns all analysis results in one go.
        """
        if not hasattr(self, 'model'):
            return {
                "category": "[Mock]",
                "action_items": "{}",
                "draft_reply": {"subject": "Mock", "body": "Mock reply"},
                "scheduling_log": ""
            }

        # Build unified prompt combining all tasks
        unified_prompt = f"""
You are an intelligent email processing assistant. Analyze the following email and provide a comprehensive analysis.

TODAY'S DATE: 2025-11-24 (November 24, 2025)

EMAIL:
From: {email.get('sender', 'Unknown')}
Subject: {email.get('subject', 'No Subject')}
Body: {email.get('body', '')}

YOUR TASKS:

1. CATEGORIZATION
{self.prompts.get('categorization_prompt', 'Categorize this email into: Important, Newsletter, Spam, or To-Do')}

2. ACTION ITEMS
{self.prompts.get('action_extraction_prompt', 'Extract action items as JSON')}

3. SCHEDULING
Check for deadlines, meetings, or time-sensitive events.
If found, you MUST use the 'add_calendar_event' tool to schedule them immediately.
DO NOT just mention it in the JSON without calling the tool.
IMPORTANT: Pass email_id={email.get('id')} when calling the tool.

Examples of relative dates:
- "in 3 days" → 2025-11-27
- "next Friday" → 2025-11-29
- "by Wednesday" → 2025-11-27
- "tomorrow" → 2025-11-25
- "EOD" → 2025-11-24 at 5 PM

4. DRAFT REPLY
{self.prompts.get('auto_reply_prompt', 'Draft a professional reply')}
You can use 'check_calendar' or 'search_knowledge_base' tools if needed.

INSTRUCTIONS:
1. Call any necessary tools (add_calendar_event, etc.) FIRST.
2. Then generate the final JSON response.

RESPONSE FORMAT (JSON):
{{
  "category": "Important|Newsletter|Spam|To-Do",
  "action_items": {{"tasks": [{{"task": "...", "deadline": "YYYY-MM-DD", "priority": "High|Medium|Low"}}]}},
  "draft_reply": {{"subject": "Re: ...", "body": "Your drafted reply here"}},
  "scheduling_notes": "What you scheduled or why you didn't schedule anything"
}}
"""

        # Use chat with automatic function calling
        for attempt in range(retries):
            try:
                chat = self.model.start_chat(enable_automatic_function_calling=True)
                response = chat.send_message(unified_prompt)
                
                # Parse the JSON response
                response_text = response.text.strip()
                
                # Try to extract JSON from response
                if "```json" in response_text:
                    response_text = response_text.split("```json")[1].split("```")[0].strip()
                elif "```" in response_text:
                    response_text = response_text.split("```")[1].split("```")[0].strip()
                
                result = json.loads(response_text)
                
                return {
                    "category": result.get("category", "Unknown"),
                    "action_items": json.dumps(result.get("action_items", {})),
                    "draft_reply": result.get("draft_reply", {"subject": "", "body": ""}),
                    "scheduling_log": result.get("scheduling_notes", "")
                }
                
            except json.JSONDecodeError as e:
                print(f"Warning: Could not parse JSON response. Using text fallback.")
                return {
                    "category": "Unknown",
                    "action_items": "{}",
                    "draft_reply": {"subject": "Error", "body": response.text if 'response' in locals() else ""},
                    "scheduling_log": f"JSON parse error: {str(e)}"
                }
            except Exception as e:
                error_str = str(e)
                
                # Rate limit handling
                if "429" in error_str or "quota" in error_str.lower():
                    retry_delay = self._extract_retry_delay(error_str, attempt)
                    
                    if attempt < retries - 1:
                        print(f"Rate limit hit. Waiting {retry_delay:.1f}s before retry {attempt + 1}/{retries}...")
                        time.sleep(retry_delay)
                    else:
                        print(f"Rate limit exceeded after {retries} attempts. Skipping this email.")
                        return {
                            "category": "[Skipped]",
                            "action_items": "{}",
                            "draft_reply": {"subject": "Skipped", "body": "Skipped due to rate limit"},
                            "scheduling_log": f"Rate limit: {error_str[:100]}"
                        }
                else:
                    return {
                        "category": "[Error]",
                        "action_items": "{}",
                        "draft_reply": {"subject": "Error", "body": f"Error: {error_str[:100]}"},
                        "scheduling_log": ""
                    }
        
        return {
            "category": "[Failed]",
            "action_items": "{}",
            "draft_reply": {"subject": "Failed", "body": "Max retries exceeded"},
            "scheduling_log": ""
        }

    def _extract_retry_delay(self, error_str: str, attempt: int) -> float:
        """Extract retry delay from error message or use exponential backoff."""
        import re
        if "retry in" in error_str.lower():
            match = re.search(r'retry in (\d+(?:\.\d+)?)', error_str.lower())
            if match:
                return min(float(match.group(1)), 60)
        return min((2 ** attempt) * 10, 60)

    def ingest_emails(self, inbox_file: str):
        """
        Processes emails with the OPTIMIZED unified approach.
        Makes only 1 API call per email instead of 4-6.
        """
        if not os.path.exists(inbox_file):
            print(f"Error: Inbox file not found at {inbox_file}")
            return

        with open(inbox_file, 'r') as f:
            inbox = json.load(f)

        # Calendar is NOT cleared here to prevent losing events when skipping processed emails.
        # Use reset_demo() if you want a fresh start.

        # Create a map of ID -> Processed Item for quick lookup
        processed_map = {item['original_email']['id']: item for item in self.processed_data}
        
        emails_to_process = []
        
        for email in inbox:
            eid = email['id']
            if eid not in processed_map:
                print(f"New email found: {eid}")
                emails_to_process.append(email)
            else:
                existing_email = processed_map[eid]['original_email']
                if existing_email['body'] != email['body'] or existing_email['subject'] != email['subject']:
                    print(f"Email {eid} has changed. Re-processing.")
                    self.processed_data = [item for item in self.processed_data if item['original_email']['id'] != eid]
                    emails_to_process.append(email)
        
        if not emails_to_process:
            print("No new or changed emails to process.")
            return

        print(f"\n🚀 Processing {len(emails_to_process)} emails with OPTIMIZED pipeline...")
        print(f"✨ Using parallel processing (max 3 threads) to speed up ingestion while respecting rate limits.\n")

        from concurrent.futures import ThreadPoolExecutor, as_completed

        # Helper to process a single email and return the result
        def process_single_email(email):
            result = self.process_email_unified(email)
            return {
                "original_email": email,
                "category": result["category"],
                "action_items": result["action_items"],
                "draft_reply": result["draft_reply"],
                "scheduling_log": result["scheduling_log"]
            }

        # Use ThreadPoolExecutor for parallelism
        # Limited to 3 workers to avoid aggressive rate limiting
        with ThreadPoolExecutor(max_workers=3) as executor:
            future_to_email = {executor.submit(process_single_email, email): email for email in emails_to_process}
            
            completed_count = 0
            for future in as_completed(future_to_email):
                email = future_to_email[future]
                try:
                    processed_email = future.result()
                    
                    # Update state safely (main thread)
                    self.processed_data.append(processed_email)
                    self._save_results()
                    
                    completed_count += 1
                    print(f"[{completed_count}/{len(emails_to_process)}] Completed: {email.get('subject', 'No Subject')}")
                    
                except Exception as e:
                    print(f"Error processing email {email.get('id')}: {e}")

        print("\n✅ Ingestion complete. Results saved.")

    # Legacy method - kept for backward compatibility but not used in optimized pipeline
    def process_scheduling(self, email_content: str, action_items: str, email_id: int = None) -> str:
        """
        DEPRECATED: This method is kept for backward compatibility.
        The optimized pipeline uses process_email_unified() instead.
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

    def reset_demo(self):
        """
        Resets the demo by clearing processed emails and calendar data.
        """
        # Clear processed emails
        self.processed_data = []
        self._save_results()
        
        # Clear calendar
        from .tools import _save_calendar
        _save_calendar({})
        
        print("🧹 Demo reset: Processed emails and calendar cleared.")

# Example usage:
if __name__ == "__main__":
    agent = EmailAgent()
    # Resolve mock_inbox.json relative to this file
    base_dir = os.path.dirname(os.path.abspath(__file__))
    mock_inbox_path = os.path.join(base_dir, "mock_inbox.json")
    agent.ingest_emails(mock_inbox_path)
