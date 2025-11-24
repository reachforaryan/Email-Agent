# Rate Limit Handling Strategy

## Current Issue
The Gemini API free tier has a limit of **200 requests per day per model**. 

Each email currently triggers:
1. Categorization (1 API call)
2. Action extraction (1 API call)
3. Scheduling (1-2 API calls with function calling)
4. Draft reply (1-2 API calls with function calling)

**Total: ~5-6 API calls per email**

With 15 emails in the mock inbox, that's **75-90 API calls** just for one full ingestion!

## Implemented Solutions

### 1. **Better Retry Logic**
- Extracts the actual retry delay from the API error message (e.g., "retry in 52s")
- Uses longer exponential backoff: 10s, 20s, 40s (instead of 2s, 4s, 8s)
- Caps retry delay at 60 seconds
- Skips the call if all retries fail (instead of crashing)

### 2. **Pacing Between Emails**
- Increased delay between processing emails from 1s to 3s
- This reduces the burst of API calls

### 3. **Incremental Saving**
- Already implemented: saves after each email
- If you hit the rate limit, you won't lose progress

## Recommended Production Solutions

### Option 1: Batch Processing (Easiest)
Process emails in smaller batches:
```python
# In frontend, add a "Process Next 5 Emails" button
# Or process in background with longer delays (10-15s between emails)
```

### Option 2: Caching (Most Efficient)
- Cache LLM responses for similar emails
- Use embeddings to detect duplicate/similar content
- Only call LLM for truly new content

### Option 3: Upgrade API Tier
- Gemini Pro has higher limits
- Consider paid tier for production use

### Option 4: Combine Calls (Advanced)
Instead of 3 separate calls per email, make 1 call that does everything:
```
"Analyze this email and return JSON with: category, action_items, draft_reply, scheduling"
```
This would reduce from ~5 calls to ~1 call per email.

## Immediate Action
For now, if you hit the limit:
1. Wait 1 minute
2. The agent will resume from where it left off (thanks to incremental saving)
3. Process remaining emails
