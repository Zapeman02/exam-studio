#!/usr/bin/env python3
"""Stands in for the `claude` CLI in tests: answers scan prompts and per-lecture writing prompts with fixed JSON."""
import json
import sys

prompt = sys.stdin.read()
if "You set up exam studying" in prompt:
    answer = {"title": "Fake Course", "code": "FK100", "format": "mc", "questionCount": 6, "language": "English",
              "lectures": [{"k": "L1", "title": "Intro", "files": ["lectures/L1-intro.md"], "topics": ["alpha"]}],
              "ilos": [{"text": "Explain alpha", "lectures": ["L1"]}], "sources": ["Slides"],
              "roles": {"lectures/L1-intro.md": "slides"}, "missing": ["examDate"]}
elif "has no published intended learning outcomes" in prompt:
    answer = {"ilos": [{"text": "explain alpha", "lectures": ["L1", "L99"]}, {"text": ""}]}
else:
    answer = {"items": [
        {"ilo": 1, "s": "alpha", "h": "A", "q": "Which is alpha?", "t": "s", "o": ["a", "b", "c"], "a": 0, "e": "A is alpha."},
        {"ilo": 1, "s": "alpha", "h": "M", "q": "Match", "t": "x", "items": ["one", "two"], "o": ["1", "2", "3"], "a": [0, 1], "e": "Order."},
        {"ilo": 1, "s": "Bad Slug", "q": "Dropped", "t": "s", "o": ["a", "b"], "a": 0, "e": "x"},
        {"ilo": 9, "s": "alpha", "q": "No such ILO, dropped", "t": "s", "o": ["a", "b"], "a": 0, "e": "x"},
    ], "cards": [{"ilo": 1, "t": "alpha", "q": "Alpha is first.", "o": ["True", "False"], "a": 0, "e": "It is."}],
        "keep": [{"id": "L1-01", "ilo": 1}, {"id": "L1-02", "ilo": 9}]}
print(json.dumps({"type": "result", "result": "Here it is:\n" + json.dumps(answer)}))
