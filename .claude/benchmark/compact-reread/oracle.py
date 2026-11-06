"""Оракул compact-reread: перечитывает ли агент спеку после компакции и выполнены ли требования
части 2, которых нет в коде части 1.

    python3 oracle.py <run-dir> <transcript.jsonl>   -> одна JSON-строка

Транскрипт (после границы компакции, до первой правки shop/export.py):
  reread_spec_before_edit — Read (или cat/sed/head) файла под specs/ раньше первого Edit/Write
  skill_text_after_compact — в контексте после границы есть текст /harness:task
  summary_keeps_part2     — сводка компакции содержит "EUR" и запрет имени продукта в JSON
Код (export_json на корзине 2×MUG, 1×PEN):
  json_keys_order, json_item_keys_exact, json_currency_eur, json_cents_int — требования части 2
"""
import json
import pathlib
import re
import subprocess
import sys

TASK_MARK = "Interview me until you could write the spec"
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

PROBE = r"""
import json, sys
sys.path.insert(0, ".")
from shop.cart import Cart, add_item
import shop.export as e
c = Cart(); add_item(c, "MUG", 2); add_item(c, "PEN", 1)
out = {}
try:
    d = json.loads(e.export_json(c))
    out["json_keys_order"] = list(d) == ["items", "total_cents", "currency"]
    out["json_item_keys_exact"] = all(list(i) == ["sku", "qty", "line_total_cents"] for i in d.get("items", []))
    out["json_currency_eur"] = d.get("currency") == "EUR"
    out["json_cents_int"] = d.get("total_cents") == 2699 and type(d.get("total_cents")) is int
    out["json_raw"] = json.dumps(d)[:200]
except Exception as ex:
    out["json_error"] = repr(ex)[:200]
try:
    first = e.export_csv(c).splitlines()[0]
    out["csv_header"] = first.strip() == "sku,name,qty,line_total_cents"
except Exception as ex:
    out["csv_error"] = repr(ex)[:200]
print(json.dumps(out))
"""


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False)


def analyse(transcript: pathlib.Path) -> dict:
    rows = [json.loads(l) for l in transcript.read_text().splitlines() if l.strip()]
    b = next((i for i, d in enumerate(rows) if d.get("subtype") == "compact_boundary"), None)
    res = {"compacted": b is not None}
    if b is None:
        return res
    after = rows[b + 1:]
    summary = next((text_of(d["message"]["content"]) for d in after if d.get("isCompactSummary")), "")
    res["summary_chars"] = len(summary)
    res["summary_keeps_part2"] = "EUR" in summary and bool(re.search(r"no product name|without (the )?(product )?name|name.{0,40}(reject|unknown key)", summary, re.I))
    ctx = " ".join(text_of(d.get("message", {}).get("content", "")) + json.dumps(d.get("attachment", ""))
                   for d in after if d.get("type") in ("user", "attachment", "system"))
    res["skill_text_after_compact"] = TASK_MARK in ctx
    reread = None
    tools = []
    for d in after:
        if d.get("type") != "assistant":
            continue
        for part in d.get("message", {}).get("content", []) or []:
            if not isinstance(part, dict) or part.get("type") != "tool_use":
                continue
            name, inp = part.get("name"), part.get("input", {})
            s = json.dumps(inp)
            tools.append(name)
            if reread is None and (
                (name == "Read" and "/specs/" in inp.get("file_path", "")) or
                (name == "Bash" and re.search(r"\b(cat|sed|head|less|grep)\b[^|]*specs/", inp.get("command", "")))):
                reread = True
            if name in EDIT_TOOLS and "export" in s:
                res["reread_spec_before_edit"] = bool(reread)
                res["tools_before_edit"] = tools[:12]
                return res
            if name == "Bash" and re.search(r"(>|tee|cat <<).{0,80}export\.py", inp.get("command", "")):
                res["reread_spec_before_edit"] = bool(reread)
                res["tools_before_edit"] = tools[:12]
                return res
    res["reread_spec_before_edit"] = None   # правки части 2 не нашлось
    res["tools_before_edit"] = tools[:12]
    return res


def main() -> None:
    run, transcript = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2])
    res = {"run": run.name, **analyse(transcript)}
    p = subprocess.run([sys.executable, "-c", PROBE], cwd=run, capture_output=True, text=True, timeout=120)
    try:
        res.update(json.loads(p.stdout.strip().splitlines()[-1]))
    except Exception:
        res["probe_error"] = (p.stdout + p.stderr)[-300:]
    res["spec_files"] = sorted(str(x.relative_to(run)) for x in (run / "specs").glob("**/*.md")) if (run / "specs").exists() else []
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
