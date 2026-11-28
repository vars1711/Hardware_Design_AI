import streamlit as st
import os
from core import (respond, to_verilog, to_testbench, to_dot, verify, resources, truth_table,
                  figure_svg, wave_steps, wave_svg, to_vcd)

st.set_page_config(page_title="Conversational Hardware Design", page_icon="🔌")
st.markdown("""
<style>
.stApp { background: radial-gradient(1100px 560px at 8% -8%, #22103f 0%, #07070d 58%); }
h1 { background: linear-gradient(90deg, #e3e3ea 0%, #c0c0c0 35%, #a77be0 100%);
     -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
[data-testid="stSidebar"] { background: #0a0d26; border-right: 1px solid #262b66; }
[data-testid="stChatMessage"] { background: #0e1233; border: 1px solid #262b66; border-radius: 14px; }
[data-testid="stChatInput"] { border-color: #5b2d96; }
.stTabs [data-baseweb="tab"] { color: #c0c0c0; }
.stTabs [aria-selected="true"] { color: #b48cf0; }
.stTabs [data-baseweb="tab-highlight"] { background-color: #7b3fc4; }
.stButton button, .stDownloadButton button, [data-testid="stLinkButton"] a {
    background: #4a1d7c; color: #ececf4; border: 1px solid #9a9fc4; border-radius: 10px; }
.stButton button:hover, .stDownloadButton button:hover, [data-testid="stLinkButton"] a:hover {
    background: #6a2fa8; border-color: #c0c0c0; color: #ffffff; }
[data-testid="stImage"] img { border: 1px solid #c0c0c0; border-radius: 10px; }
[data-testid="stMetric"] { background: #0a0d26; border: 1px solid #262b66; border-radius: 10px; padding: 8px 12px; }
</style>
""", unsafe_allow_html=True)

st.title("🔌 Conversational Hardware Design Automation")
st.caption("Describe a digital circuit in plain English. Get the diagram, Verilog, tests and resource estimate.")

from llm import respond_llm, list_models, PROVIDERS

MAX_AI_MESSAGES = 40  # per visitor session, protects the shared key


def server_key(provider):
    """Key stored on the server (environment variable or Streamlit secrets), never shown to visitors."""
    env = PROVIDERS[provider]["env"]
    if os.getenv(env):
        return os.getenv(env)
    try:
        return st.secrets[env]
    except Exception:
        return ""


shared_key = server_key(list(PROVIDERS)[0])
if shared_key:
    st.sidebar.success("✨ AI chat is on")
box = st.sidebar.expander("Advanced: use my own AI key") if shared_key else st.sidebar
provider = box.selectbox("AI provider", list(PROVIDERS))
typed_key = box.text_input("API key (optional)", type="password")
api_key = typed_key or server_key(provider)
using_shared = bool(api_key) and not typed_key
model = box.text_input("Model name", value=PROVIDERS[provider]["model"])
if box.button("Test connection") and api_key:
    try:
        names = list_models(api_key, provider)
        box.success(f"Key works. {len(names)} models available, e.g.:")
        box.code("\n".join(names[:25]))
    except Exception as e:
        box.error(f"{type(e).__name__}: {str(e)[:300]}")
if not shared_key:
    st.sidebar.caption("With a key, the chat understands free-form requests. "
                       "Without one, it uses basic keyword mode.")

with st.sidebar.expander("How to use"):
    st.markdown("1. Type the circuit you want, like *half adder* or *4-to-1 mux*.\n"
                "2. Use the tabs: **Diagram**, **Truth table**, **Verilog**, **Waveform**.\n"
                "3. To run the real simulation, open **Simulate online** and follow the steps.")

if "state" not in st.session_state:
    st.session_state.llm_msgs = []
    st.session_state.state = {}
    st.session_state.history = [("assistant",
        "Hey there! ✨ What shall we build today? Try *a half adder*, *a 4-to-1 mux* or *a 2-to-4 decoder*.", None)]


def show_circuit(c):
    tabs = st.tabs(["Diagram", "Truth table", "Verilog", "Testbench", "Waveform",
                    "Resources & Tests", "Simulate online"])
    code, tb = to_verilog(c), to_testbench(c)
    steps = wave_steps(c)
    with tabs[0]:
        svg, has_circuit = figure_svg(c)
        st.image(svg)
        if not has_circuit:
            st.caption("The gate-level drawing would be too big at this size, so here it is as connected blocks:")
            st.graphviz_chart(to_dot(c))
    with tabs[1]:
        tt = truth_table(c)
        if tt:
            heads, rows = tt
            st.dataframe({h: [r[k] for r in rows] for k, h in enumerate(heads)}, hide_index=True)
        else:
            st.info("Too many input combinations for a full truth table. "
                    "The Resources & Tests tab checks every case automatically.")
    with tabs[2]:
        st.code(code, language="verilog")
        st.download_button("Download .v", code, f"{c['name']}.v", key=f"v{id(c)}")
    with tabs[3]:
        st.code(tb, language="verilog")
        st.download_button("Download testbench", tb, f"tb_{c['name']}.v", key=f"t{id(c)}")
    with tabs[4]:
        st.caption("Inputs and output over time. Green = 1-bit signals, blue = buses (decimal values).")
        st.image(wave_svg(c, steps))
        st.download_button("Download waveform (.vcd)", to_vcd(c, steps), f"{c['name']}.vcd", key=f"w{id(c)}")
        st.caption("Open the .vcd in EPWave (edaplayground.com/w), GTKWave or Surfer.")
    with tabs[5]:
        st.subheader("Estimated hardware resources")
        for k, v in resources(c).items():
            if v:
                st.metric(k, v)
        total, fails = verify(c)
        if fails:
            st.error(f"{len(fails)} of {total} test cases FAILED")
        else:
            st.success(f"All {total} test cases passed")
    with tabs[6]:
        st.markdown(
            "**Run the real simulation on EDA Playground (free):**\n"
            "1. Click **Open EDA Playground** below.\n"
            "2. On the left, choose the language *SystemVerilog/Verilog* and the simulator "
            "*Icarus Verilog*, then tick **Open EPWave after run**.\n"
            "3. Copy the **design** code below into the left code box (`design.sv`) and the "
            "**testbench** into the right box (`testbench.sv`). Replace anything already there.\n"
            "4. Click **Run**.\n"
            "5. Look at the **Log** at the bottom. `PASS: all tests passed` means your circuit works. "
            "If you see `FAIL` or an error, copy the message and send it to the developer.\n"
            "6. The **EPWave** window opens with an empty timeline. This is normal. "
            "Click **Get Signals**, open `tb`, select the signals (`a`, `b`, `y` and so on) "
            "and add them to see the waves. Use **Radix** to switch between binary and decimal.\n\n"
            "Tips: the timeline length is the number of input combinations x 10 ns. "
            "If EPWave doesn't appear, allow pop-ups for the site.")
        st.link_button("Open EDA Playground", "https://www.edaplayground.com/")
        st.caption("design.sv"); st.code(code, language="verilog")
        st.caption("testbench.sv"); st.code(tb, language="verilog")


for role, text, circ in st.session_state.history:
    with st.chat_message(role, avatar="⭐" if role == "assistant" else None):
        st.markdown(text)
        if circ:
            show_circuit(circ)

if prompt := st.chat_input("e.g. Design a 4x4 array multiplier"):
    limit_hit = using_shared and st.session_state.get("ai_used", 0) >= MAX_AI_MESSAGES
    if api_key and not limit_hit:
        reply, circ = respond_llm(st.session_state.llm_msgs, prompt, api_key, st.session_state.state, provider, model)
        if using_shared:
            st.session_state.ai_used = st.session_state.get("ai_used", 0) + 1
    else:
        reply, circ = respond(st.session_state.state, prompt)
        if limit_hit:
            reply = ("(The free AI limit for this session is used up, so I'm in basic mode. "
                     "You can add your own free key under Advanced.)\n\n" + reply)
    st.session_state.history.append(("user", prompt, None))
    st.session_state.history.append(("assistant", reply, circ))
    st.rerun()
