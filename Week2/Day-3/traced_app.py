import os
import time
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
llm = ChatOpenAI(model="gpt-6-luna", api_key=api_key)

prompts = [
    "what is today's date",
    "Which country celebrating the new year at last",
    "What is your last Knowledge cut off date and what you will do after that",
]

print(f"Project: {os.getenv('LANGSMITH_PROJECT')}\n")

results = []

# Run all prompts and collect metrics
for i, p in enumerate(prompts, start=1):
  start_time = time.perf_counter()
  response = llm.invoke(p)
  elapsed = time.perf_counter() - start_time

  # Extract total tokens from LangChain's usage_metadata
  tokens = (
      response.usage_metadata.get("total_tokens", 0)
      if response.usage_metadata
      else 0
  )

  # Truncate prompt for display
  short_prompt = (p[:22] + "...") if len(p) > 22 else p

  results.append({
      "run": i,
      "prompt": short_prompt,
      "time": elapsed,
      "tokens": tokens,
  })

# Find the run with the highest token count to add the label
max_tokens = max(r["tokens"] for r in results) if results else 0

# Print formatted table matching the screenshot
for r in results:
  note = (
      "<- the expensive one"
      if r["tokens"] == max_tokens and max_tokens > 0
      else ""
  )
  print(
      f"run {r['run']}  {r['prompt']:<26} {r['time']:>4.1f}s   "
      f" {r['tokens']:,} tokens   {note}"
  )