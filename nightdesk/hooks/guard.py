"""PreToolUse hook: keeps Claude away from the risk wall, STOP.flag, hidden data and approvals.
It stops mistakes and shortcuts. It is not a sandbox against a hostile program."""
import json, re, sys

x = json.load(sys.stdin); tool, inp = x.get("tool_name", ""), x.get("tool_input", {})
text = " ".join(str(inp.get(k, "")) for k in ("command", "file_path", "path", "notebook_path"))
why = None
if tool in ("Write", "Edit", "NotebookEdit"):
    if re.search(r"nightdesk/(risk|hooks)/|STOP\.flag|approvals\.json|holdout_ledger\.json|winners\.csv|trials\.csv|\.claude/settings", text):
        why = "this file is locked: limits, locks and test records are changed by Rene only"
elif tool == "Bash":
    if re.search(r"paper_engine\s+approve", text): why = "only Rene approves a strategy"
    elif re.search(r"STOP\.flag", text) and re.search(r"\b(rm|mv|unlink|truncate|find)\b|remove\(|unlink\(|git\s+clean", text): why = "only Rene removes STOP.flag"
    elif re.search(r"(nightdesk/(risk|hooks)/|approvals\.json|holdout_ledger\.json|winners\.csv|trials\.csv)", text) and re.search(r"\b(rm|mv|cp|tee|truncate)\b|sed\s+-i|>>?\s*\S*(risk/|hooks/|approvals|holdout|winners|trials)|write_text|open\([^)]*['\"][wa]", text):
        why = "this file is locked: limits, locks and test records are changed by Rene only"
    elif re.search(r"\.parquet|read_parquet|hidden\s*=\s*True", text): why = "price history is read only through nightdesk.backtest, so the hidden 25% stays hidden"
elif tool == "Read" and re.search(r"\.env\b|\.parquet", text): why = "secrets and raw price history are not readable"
if why:
    print(f"BLOCKED: {why}", file=sys.stderr); sys.exit(2)
