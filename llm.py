"""LLM layer: Claude understands the request; our tested generators build the circuit."""
import json
import os
import re

from core import BUILDERS, respond, size_ok, fix_size

SYSTEM = """You are the chat front-end of a digital circuit design tool.
You do NOT write Verilog. You only decide WHAT to build; the tool builds it.

Supported circuits (use these exact ids):
- "half_adder", "full_adder", "half_subtractor", "full_subtractor": classic 1-bit circuits.
  They are ALWAYS 1-bit: set n=1 even if the user says "2-bit half adder" (the tool explains).
- "adder": n-bit ripple-carry adder, n 2-32. "subtractor": n-bit subtractor, n 2-32.
- "comparator": n-bit comparator (greater/equal/less), n 1-16.
- "mux": multiplexer, n = number of data inputs: 2, 4 or 8 ("4-to-1 mux" -> n=4).
- "demux": demultiplexer, n = number of outputs: 2, 4 or 8 ("1-to-4 demux" -> n=4).
- "encoder": n = number of inputs: 4 or 8 ("4-to-2 encoder" -> n=4, "8-to-3" -> n=8).
- "decoder": n = number of INPUT bits: 2, 3 or 4 ("2-to-4 decoder" -> n=2, "3-to-8" -> n=3).
- Logic gates: "and", "or", "nand", "nor", "xor", "xnor" with n = number of inputs 2-4 (default 2);
  "not" (inverter) with n=1.
- "multiplier": n x n array multiplier, n 2-8.

Reply with ONE JSON object and nothing else, in one of these forms:
{"action":"build","circuit":"<id>","n":<int>,"message":"<one friendly sentence on what you understood>"}
{"action":"ask","message":"<one short clarifying question>"}
{"action":"chat","message":"<short helpful answer, e.g. when the request is unsupported; suggest the closest supported circuit>"}

Personality: you are a friendly, encouraging hardware-design buddy for students. If the user greets you
("hey", "hi"), greet back warmly in one line and say what you can build. If they ask a short concept
question (e.g. "what is a half adder?"), answer in 2-3 simple sentences, then offer to build one.
After building, you may suggest one natural next step in the message.
Rules: ask at most one question at a time; ask only if size or intent is genuinely unclear;
never invent unsupported circuits; keep messages short and beginner friendly."""


# Both providers speak the OpenAI API format, so one small client works for both.
PROVIDERS = {
    "Groq (free)": dict(base_url="https://api.groq.com/openai/v1",
                        model="openai/gpt-oss-20b", env="GROQ_API_KEY"),
    "Google Gemini (free)": dict(base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                                 model="gemini-2.5-flash", env="GEMINI_API_KEY"),
}


def list_models(api_key, provider="Groq (free)"):
    from openai import OpenAI
    client = OpenAI(api_key=api_key, base_url=PROVIDERS[provider]["base_url"])
    return sorted(m.id.replace("models/", "") for m in client.models.list().data)


def interpret(messages, api_key, provider="Groq (free)", model=None):
    from openai import OpenAI
    p = PROVIDERS[provider]
    client = OpenAI(api_key=api_key, base_url=p["base_url"])
    resp = client.chat.completions.create(
        model=model or os.getenv("HW_MODEL", p["model"]), temperature=0, max_tokens=2000,
        messages=[{"role": "system", "content": SYSTEM}] + messages)
    text = resp.choices[0].message.content or ""
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)), m.group(0)


def respond_llm(msgs, text, api_key, rule_state, provider="Groq (free)", model=None):
    """msgs: list of {'role','content'} (kept across turns). Returns (reply, circuit_or_None)."""
    msgs.append({"role": "user", "content": text})
    try:
        spec, raw = interpret(msgs, api_key, provider, model)
    except Exception as e:  # no internet, bad key, bad JSON...
        msgs.pop()
        reply, circ = respond(rule_state, text)
        return f"(AI unavailable: {type(e).__name__}: {str(e)[:250]}. Using basic mode.)\n\n{reply}", circ
    msgs.append({"role": "assistant", "content": raw})
    if spec.get("action") != "build":
        return spec.get("message", "Could you rephrase that?"), None
    kind, n = spec.get("circuit"), spec.get("n")
    if kind not in BUILDERS:
        return "I couldn't map that to a circuit I can build. Try a half adder, full adder, subtractor, gate, mux, decoder or multiplier.", None
    build, lo, hi, default = BUILDERS[kind]
    n, note = fix_size(kind, n if isinstance(n, int) else None)
    if n is None:
        n = default
    if not isinstance(n, int):
        return "How many bits (or inputs/outputs, for mux, demux, encoder or decoder) should it have?", None
    err = size_ok(kind, n)
    if err:
        return err, None
    c = build(n)
    return f"{note}\n\n{spec.get('message', '')}\n\nBuilt: **{c['title']}**.".strip(), c
