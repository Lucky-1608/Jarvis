"""Validate the walkthrough, traceability totals and archived Git evidence."""

import ast
import hashlib
import re
import subprocess
from collections import Counter
from pathlib import Path


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args]).decode("utf8").replace("\r\n", "\n")


def verify() -> None:
    root = Path("JARVIS_FINAL_WALKTHROUGH.md")
    text = root.read_text("utf8")
    assert all(f'id="c{n}"' in text and f"(#c{n})" in text for n in range(1, 24))
    assert "POSTRESULT" not in text and "CLEANUPRESULT" not in text
    archived = re.findall(
        r"<details><summary>([^\n]+\.md)</summary>\n\n\x60{5}text\n(.*?)\n\x60{5}", text, re.S
    )
    assert len(archived) == len({name for name, _ in archived}) == 46
    for name, source in archived:
        original = git("show", "d632812:" + name).rstrip()
        assert "\n".join(line.rstrip() for line in original.splitlines()) == source, name
    paths = [Path(p) for p in git("ls-files", "*.md").splitlines() if Path(p).is_file()]
    for path in {*paths, root}:
        contents = path.read_text("utf8")
        if path == root:
            contents = re.sub(r"<details>.*?</details>", "", contents, flags=re.S)
        contents = re.sub(r"^\x60{3}.*?^\x60{3}", "", contents, flags=re.M | re.S)
        for link in re.findall(r"\]\(([^)]+)\)", contents):
            target = link.split("#", 1)[0].strip()
            if not target or ":" in target or target.startswith("/"):
                continue
            assert (path.parent / target).exists(), (path, target)
    current = text.split('id="c21"', 1)[1].split("### Earlier requirement")[0]
    trace = [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in current.splitlines()
        if line.startswith("| ")
    ][2:]
    assert len(trace) == len({row[0] for row in trace})
    assert all(len(row) == 7 for row in trace)
    # The manual scenario log and matrix must agree on both outcome and evidence.
    scenarios = [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in text.split('id="c21"', 1)[0].splitlines()
        if re.match(r"^\| E\d\d \|", line)
    ]
    matrix = {row[0]: row for row in trace}
    assert len(scenarios) == len({row[0] for row in scenarios}) == 40
    outcomes = {
        "PASS": {"VERIFIED_WORKING"},
        "FAIL": {"PARTIALLY_IMPLEMENTED", "BROKEN", "NOT_IMPLEMENTED"},
        "BLOCKED": {"BLOCKED_EXTERNAL_DEPENDENCY"},
    }
    for case in scenarios:
        row = matrix[case[0]]
        assert row[4] in outcomes[case[5]], case[0]
        assert row[6] == case[4], case[0]
    summary = Counter(row[4] for row in trace)
    inventory = text.split('id="c4"', 1)[1].split('id="c5"', 1)[0]
    assignments = {}
    expected = {}
    for line in inventory.splitlines():
        if not line.startswith("| "):
            continue
        fields = [s.strip() for s in line.split("|")[1:-1]]
        if len(fields) == 6 and "§" in fields[1]:
            assignments[fields[0]] = fields[1].split()[0]
        if len(fields) == 7 and fields[1].isdigit():
            expected[fields[0]] = list(map(int, fields[1:]))
    assert expected and sum(map(sum, expected.values())) == len(trace)
    statuses = (
        "VERIFIED_WORKING",
        "IMPLEMENTED_NOT_VERIFIED",
        "PARTIALLY_IMPLEMENTED",
        "BROKEN",
        "NOT_IMPLEMENTED",
        "BLOCKED_EXTERNAL_DEPENDENCY",
    )
    assert set(summary) <= set(statuses)
    for owner, amounts in expected.items():
        counts = Counter(row[4] for row in trace if assignments[row[1]] == owner)
        assert [counts[k] for k in statuses] == amounts, owner
    changes = Counter(row[5] for row in trace)
    assert set(changes) <= {"preserved", "new", "repaired"}
    assert (
        f"Preserved {changes['preserved']}, new {changes['new']}, repaired {changes['repaired']}."
        in text
    )
    passed = sum(case[5] == "PASS" for case in scenarios)
    assert f"Of 40 scenarios, {passed} passed" in text
    assert f"{passed} of 40 scoped scenarios" in Path("README.md").read_text("utf8")
    for status, count in summary.items():
        assert f"| {status} | {count} | {100 * count / len(trace):.2f}% |" in text
    assert f"| Total | {len(trace)} | 100% |" in text
    for prefix, total in [("T", 159), ("W", 30), ("E", 40)]:
        digits = 3 if prefix == "T" else 2
        source = text.split("### Historical record")[0]
        identifiers = set(re.findall(rf"^\| ({prefix}\d{{{digits}}}) ", source, re.M))
        assert len(identifiers) == total, (prefix, len(identifiers))
    assert Path("AGENTS.md").read_text("utf8") == git("show", "d632812:AGENTS.md")
    path = "jarvis/security/prompt_guard.py"
    guard = Path(path).read_text("utf8")
    # Only line wrapping changed. Check the original syntax tree and pin the formatted text.
    original = git("show", "d632812:" + path)
    assert ast.dump(ast.parse(guard)) == ast.dump(ast.parse(original))
    digest = hashlib.sha256(guard.encode()).hexdigest()
    assert digest == "5d0eff044edd75d804558fae44765a12be1402d5429d572f0a9e141511a17706"
    print("links, 23 chapters, 46 archived sources, agent instructions and prompt guard passed")
    print(len(trace), "unique checks", dict(summary))


if __name__ == "__main__":
    verify()
