"""Stands in for the agent with eyes: answers every question from the file named in STUB_ANSWERS, or with rubbish."""
import json
import os
import sys

ask = json.load(sys.stdin)
answers = os.environ.get("STUB_ANSWERS")
if not answers:
    print("I am sorry, I cannot look at that.")
    sys.exit(0)
with open(answers) as f:
    known = json.load(f)
kind = next(k for k in known if k in ask["schema"]["properties"])
print(json.dumps({"answer": known[kind], "cost_usd": 0.5}))
