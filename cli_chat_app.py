# ============================================================
# CLI Chat App – Gemini Interactions API
# Features: streaming, memory, token & cost tracking,
#           retry with backoff + jitter, fallback models, clean exit
# ============================================================

# ---------- 1. Imports (all at the top) ----------
import random
import time

from dotenv import load_dotenv
from google import genai
# The Interactions API has its OWN error classes (found with check_error.py).
# Note: the "_" at the start means "internal module" → it may change in future SDK versions.
from google.genai import _interactions_errors as api_errors

# ---------- 2. Setup ----------
load_dotenv()                            # reads GEMINI_API_KEY from .env
client = genai.Client()

# ---------- 3. Settings (change things HERE, not in the logic) ----------
MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]   # first = main, then backups

# Prices in $ per 1M tokens (input, output incl. thinking), paid tier, Standard.
# Source: Gemini API pricing page, checked 2026-12-15.
# TODO: check the price of gemini-3.8-flash on the pricing page and fill it in!
PRICES = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.8-flash": (0.00, 0.00),    # ← TODO
}

RETRYABLE_CODES = {429, 500, 502, 503, 504}
MAX_RETRIES = 4


# ---------- 4. Functions ----------
def create_stream(user_input, last_id, model):
    """Start a streaming request. Retry temporary errors with backoff + jitter."""
    for attempt in range(MAX_RETRIES):                  # attempt = 0, 1, 2, 3
        try:
            return client.interactions.create(
                model=model,
                input=user_input,
                previous_interaction_id=last_id,
                stream=True,
            )
        except api_errors.APIError as e:
            # status_code exists only if the server answered (APIStatusError).
            # No answer at all (e.g. network problem) → None → also worth a retry.
            code = getattr(e, "status_code", None)
            is_retryable = code is None or code in RETRYABLE_CODES
            is_last_try = attempt == MAX_RETRIES - 1
            if not is_retryable or is_last_try:
                raise                                   # give up → pass the error on
            wait = 2 ** attempt + random.uniform(0, 1)  # 1, 2, 4 … seconds + jitter
            print(f"[{code}] Server busy. Retrying in {wait:.1f}s...")
            time.sleep(wait)


def create_stream_with_fallback(user_input, last_id):
    """Try each model in MODELS until one works."""
    for model in MODELS:
        try:
            return create_stream(user_input, last_id, model), model
        except api_errors.APIError as e:
            code = getattr(e, "status_code", None)
            print(f"[{model}] failed ({code}). Trying next model...")
    raise RuntimeError("All models failed")


def calculate_cost(model, input_tokens, output_tokens, thought_tokens):
    """Cost of one turn in $. Thinking tokens are billed as output."""
    input_price, output_price = PRICES[model]
    return (input_tokens * input_price
            + (output_tokens + thought_tokens) * output_price) / 1_000_000


# ---------- 5. Main chat loop ----------
last_id = None          # ID of the last COMPLETED turn (the "folder" pointer)
total_cost = 0

try:
    while True:
        user_input = input("You: ")
        if user_input.lower() in ["exit", "quit"]:
            break

        try:                                        # one turn – an error here must NOT crash the app
            stream, model = create_stream_with_fallback(user_input, last_id)

            new_id = None                           # temporary ID for THIS turn
            print("AI: ", end="")

            for event in stream:
                if event.event_type == "interaction.created":
                    new_id = event.interaction.id   # remember it, but don't trust it yet!

                elif event.event_type == "step.delta" and event.delta.type == "text":
                    print(event.delta.text, end="", flush=True)

                elif event.event_type == "error":
                    print(f"\n⚠️ Error during the answer: {event.error.message}")
                    break                           # stop reading this broken stream

                elif event.event_type == "interaction.completed":
                    last_id = new_id                # ✅ turn finished → now we save the ID

                    usage = event.interaction.usage
                    input_tokens = usage.total_input_tokens or 0
                    output_tokens = usage.total_output_tokens or 0
                    thought_tokens = usage.total_thought_tokens or 0

                    cost = calculate_cost(model, input_tokens, output_tokens, thought_tokens)
                    total_cost += cost
                    print(f"\n[{model} | in: {input_tokens} | out: {output_tokens} | "
                          f"thinking: {thought_tokens} | turn: ${cost:.6f} | total: ${total_cost:.6f}]")

            print()                                 # empty line between turns

        except (api_errors.APIError, RuntimeError) as e:
            print(f"\n⚠️ Sorry, something went wrong: {e}. Please try again.\n")
            continue                                # back to "You: " – no crash

except KeyboardInterrupt:                           # Control + C
    print("\nExiting...")

print("Bye! 👋")