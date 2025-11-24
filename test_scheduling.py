#!/usr/bin/env python3
"""
Test script to verify agentic scheduling works.
Run this from the project root: python test_scheduling.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from backend.email_agent import EmailAgent
from backend.tools import _load_calendar
import json

# Create a test email with a clear deadline
test_email = {
    "id": 999,
    "sender": "test@example.com",
    "subject": "Test Deadline",
    "body": "Please submit the quarterly report by Friday, November 29th at 3 PM.",
    "timestamp": "2025-11-24T10:00:00Z",
    "read_status": False
}

print("=" * 60)
print("TESTING AGENTIC SCHEDULING")
print("=" * 60)

# Initialize agent
agent = EmailAgent()

# Process the test email
print("\n1. Processing test email...")
print(f"   Subject: {test_email['subject']}")
print(f"   Body: {test_email['body']}")

# Extract action items
actions = agent._call_llm(
    agent.prompts.get("action_extraction_prompt", ""),
    test_email['body']
)
print(f"\n2. Extracted Actions:\n   {actions}")

# Run scheduling
scheduling_result = agent.process_scheduling(
    test_email['body'],
    actions,
    email_id=test_email['id']
)
print(f"\n3. Scheduling Result:\n   {scheduling_result}")

# Check calendar
calendar = _load_calendar()
print(f"\n4. Current Calendar State:")
print(json.dumps(calendar, indent=2))

print("\n" + "=" * 60)
print("TEST COMPLETE")
print("=" * 60)
