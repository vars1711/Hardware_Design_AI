# Conversational Hardware Design Automation

Describe a circuit in plain English; get a diagram, Verilog, testbench,
resource estimate (full/half adders) and automatic verification.

## Run
    pip install -r requirements.txt
    python test_core.py      # checks adders 2-8 bit and multipliers 2-8 bit
    streamlit run app.py

## Files
- llm.py   - a free LLM (Groq or Gemini) understands free-form requests, then core.py builds the circuit
- schematic.py - draws the textbook block diagram and gate-level circuit (SVG)
- core.py  - chat parsing, circuit generators, Verilog/testbench output, verification, diagram
- app.py   - Streamlit chat interface
- test_core.py - quick correctness tests

## Optional: run the generated Verilog yourself
    iverilog -o sim adder_8bit.v tb_adder_8bit.v && vvp sim

## Free AI key (optional)
Groq: console.groq.com/keys  |  Gemini: aistudio.google.com/apikey
Paste it in the sidebar. No key = basic keyword mode.

## Circuits
half/full adder, half/full subtractor, logic gates (AND, OR, NOT, NAND, NOR, XOR, XNOR), encoder (4-to-2, 8-to-3),
decoder (2-to-4 ... 4-to-16), mux, demux, comparator, n-bit adder/subtractor, array multiplier

## Sharing
- Easiest: deploy on Streamlit Community Cloud and share the link.
- Friends with Python: send the folder, they double-click run_app.bat.
- Windows .exe: run build_exe.bat, then zip dist\HardwareDesignAI (first launch is slow, folder is large).
Each friend uses their own free Groq/Gemini key in the sidebar (or basic mode with no key). Never ship your own key.
