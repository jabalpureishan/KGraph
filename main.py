import subprocess
import sys
import os
from datetime import datetime


SCRIPTS = {
    "extract": "extract.py",
    "ttl_gen": "generate_ttl.py",
    "ttl_to_json": "ttl_to_json.py",
    "llm_chat": "chat_llm.py"   
}

DATA_DIR = "data"
OUTPUTS = {
    "extracted": "extracted_documents.json",
    "ttl": "documents.ttl",
    "graph": "graphology_graph.json"
}

# --- HELPER FUNCTION ---
def run_step(name, script):
    print(f"Running Step: {name} ({script}) ")
    if not os.path.exists(script):
        print(f"RROR: {script} not found.")
        sys.exit(1)

    result = subprocess.run([sys.executable, script], capture_output=True, text=True)
    print(result.stdout)
    if result.stderr:
        print("STDERR:\n", result.stderr)

    if result.returncode != 0:
        print(f"Step '{name}' failed\n")
        sys.exit(result.returncode)
    else:
        print(f"✅ Step '{name}' completed successfully\n")

# --- MAIN PIPELINE ---
def main():
    print(f"\n Starting Knowledge Graph Pipeline at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Working directory: {os.getcwd()}\n")


    run_step("Extract Documents", SCRIPTS["extract"])

    if os.path.exists(OUTPUTS["extracted"]):
        run_step("Generate TTL", SCRIPTS["ttl_gen"])
    else:
        print(f"Skipping TTL generation (no {OUTPUTS['extracted']} found).")


    if os.path.exists(OUTPUTS["ttl"]):
        run_step("Convert TTL to JSON (for Graph Visualizer)", SCRIPTS["ttl_to_json"])
    else:
        print(f"Skipping TTL-to-JSON (no {OUTPUTS['ttl']} found).")

    if os.path.exists(SCRIPTS["llm_chat"]):
        print("\n🧩 Launching LLM interface (interactive mode)...\n")
        os.system(f"{sys.executable} {SCRIPTS['llm_chat']}")
    else:
        print("LLM interface script not found. Skipping this step.")


    print("\n🎉 Pipeline completed successfully!\n")
    print(f"Outputs generated:\n"
          f" - Extracted JSON: {OUTPUTS['extracted']}\n"
          f" - TTL Graph: {OUTPUTS['ttl']}\n"
          f" - Graph JSON: {OUTPUTS['graph']}\n")


if __name__ == "__main__":
    main()
