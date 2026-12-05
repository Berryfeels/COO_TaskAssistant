"""Audio input: speech-to-text for the SimpleX gateway's transcriber hook.

Backed by VoiceAI (GWDG Academic Cloud / SAIA, whisper-large-v3); swap the
transcriber in scripts/run_bot.py to change provider - the SimpleX gateway
itself does not change (blueprint: the Orchestrator takes only text; audio
is transcribed before it reaches the LLM).
"""
