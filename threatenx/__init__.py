"""Threatenx — collaborative multi-agent cybersecurity incident response.

A federation of 7 specialized agents that coordinate over the Band.ai (Thenvoi)
mesh using a lightweight Composition Architecture (no CrewAI/LangGraph). Each
agent shares one reusable adapter/brain and a "Mix and Match" LLM strategy:
Gemini 1.5 Flash for fast worker parsing, Llama 3 (Groq) for Commander reasoning.
"""

__version__ = "1.0.0"
