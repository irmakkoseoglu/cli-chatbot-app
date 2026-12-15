# Gemini CLI Chat

A terminal chatbot built on the **Gemini Interactions API**, designed to explore what it takes to make a simple LLM app **reliable, measurable and cost-aware**: streaming, conversation memory, per-turn token and cost tracking, retries with exponential backoff, and model fallback.

## Features

- **Streaming responses**: text is printed token by token as it arrives, to keep the time to first token (TTFT) low.
- **Conversation memory**: multi-turn context via server-side state (`previous_interaction_id`).
- **Token and cost tracking**: input, output and thinking tokens per turn, with the cost of each turn and a running total.
- **Retry with exponential backoff and jitter**: temporary errors (429, 5xx, network errors) are retried automatically.
- **Model fallback**: if the primary model keeps failing, the app switches to a backup model.
- **Graceful failure**: API errors never crash the session, and `Ctrl+C` exits cleanly.

## Demo

```text
You: hi i am irmak
AI: Hi Irmak! It's nice to meet you. How are you doing today? Is there anything I can help you with?
Usage: 6 in | 27 out | 0 thought tokens| turn: $0.000069, total: $0.000069
You: yes 
AI: What's on your mind? How can I help you today?
Usage: 37 in | 14 out | 0 thought tokens| turn: $0.000046, total: $0.000115
You: what is my name 
AI: Your name is Irmak! You told me just a moment ago. 😊
Usage: 57 in | 15 out | 0 thought tokens| turn: $0.000055, total: $0.000170
You: c^C
Exiting...
```

## Setup

Requires Python 3.11+ and a Gemini API key from [Google AI Studio](https://aistudio.google.com/).

```bash
git clone https://github.com/irmakkoseoglu/cli-chatbot-app.git
cd cli-chatbot-app
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project folder:

```text
GEMINI_API_KEY=your-key-here
```

> `.env` is listed in `.gitignore`. Never commit your API key.

## Usage

```bash
python3 cli_chat_app.py
```

Type a message and press Enter. Type `exit` or `quit`, or press `Ctrl+C`, to leave.

Models and prices are set at the top of `cli_chat_app.py` (`MODELS`, `PRICES`).

## Design decisions

- **Gemini Interactions API.** It is Google's default API for new projects, and its free tier made it a good choice for learning and experiments.
- **Commit the conversation ID only on `interaction.completed`.** The ID arrives at the start of the stream, but a stream can break halfway. Saving it only after the turn completes means the next message never builds on a broken, half-finished turn.
- **Retry only temporary errors.** 429 (rate limit), 5xx (server overloaded or unavailable) and network errors are worth retrying. 4xx errors like 404 (wrong model name) or 401 (invalid key) are not: retrying sends the same bad request again. Backoff waits 1s, 2s, 4s… plus random jitter, so many clients do not retry at the same moment.
- **Fallback after retries.** When a model fails even after all retries, the next model in `MODELS` takes over. Prices are stored per model, so cost tracking stays correct after a fallback.
- **Cost tracking must never break the chat.** A missing price only shows a warning and counts as $0: a metric failing should not take down the main feature.
- **Inspect errors instead of guessing.** The Interactions API raises its own error classes (`APIError` → `APIStatusError` → `NotFoundError`, with a `status_code` field). I found them by inspecting a real exception (`type(e).__mro__`, `dir(e)`), after a test with a mock had passed on a wrong assumption.

## What I measured

All numbers are from my own runs on the free tier (December 2026).

- **Thinking tokens dominate cost.** A one-sentence answer used 37 output tokens but 471 thinking tokens. Thinking tokens are billed at the output price. Lowering `thinking_level` brought thinking to 0 tokens for a simple question, with a similar answer.
- **History grows like a snowball.** Server-side state does not remove history: the model still reads the whole conversation every turn. In one chat, input tokens grew 2 → 17 → 37 → 56 → 158 → 287 over six short messages. With a thinking model, earlier thinking tokens were also sent again as input (16 + 41 + 471 = 528 tokens from turn 1, plus 7 new tokens = 535 input tokens in turn 2).
- **Latency: TTFT vs. total time.** The same prompt took 32.7s to the first token and 160.6s in total with `gemini-3.8-flash`, versus 2.3s and 37.0s with `gemini-3.5-flash-lite`. Measuring both shows where time is spent: waiting and thinking before the first token, generation speed after it.
- **Models can hallucinate about themselves.** Asked why it was not thinking, the model claimed it was "thinking", while the usage data showed 0 thinking tokens. Logs, not the model's description of itself, are the source of truth.

## Limitations and next steps

- Error classes come from an internal SDK module (`google.genai._interactions_errors`) and may change in future SDK versions.
- Conversation history is stored on Google's servers (server-side state). For sensitive data, the history should be managed locally.
- No history trimming or summarization, so long chats become slower and more expensive.
- Prices are hard-coded and must be updated by hand when providers change them.
- Next steps: support other providers (e.g. Claude) and a local model behind one interface, add unit tests, and trim or summarize long histories.
