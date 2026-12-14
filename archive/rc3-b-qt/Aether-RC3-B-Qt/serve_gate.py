"""End-to-end test of the installed server launcher, including raw note bytes."""
from pathlib import Path
import hashlib, json, os, subprocess as sp, sys, tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "rc2-agent-api"))
from verify import Client, ref


def require(value, reason):
    if not value:
        raise ValueError(reason)


def run(output):
    os.umask(0o077)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    prefix = "1234567890" * 8
    suffix = "suffix"
    steps = []
    with tempfile.TemporaryDirectory(dir=output) as temp:
        folder = Path(temp)
        env = dict(PATH="/usr/bin:/bin", LANG="C.UTF-8", HOME=temp, TMPDIR=temp)
        proc = sp.Popen(["/usr/bin/python3", "-I", "-B", str(ROOT / "aether.py"), "serve"],
                        stdin=sp.PIPE, stdout=sp.PIPE, env=env, bufsize=0)
        try:
            client = Client(proc)
            tools = client.initialize()
            require(len(tools) == 10 and "aether_receipt" in tools, "Wrong catalog")
            box = ref(client.call("provision", task="Test the local server", op_id="bootstrap"))
            roots = list(folder.glob("aether-broker-*/fleet"))
            require(len(roots) == 1, "Not a single local broker")
            path = roots[0] / box["box_id"] / "home" / "work-note.txt"
            require(path.resolve() == path and path.is_relative_to(folder), "Wrong fixture root")

            def sample(expected, dirty, version, saved_value):
                state = client.call("observe", **box)
                require(state["text"] == expected, "Unexpected input position")
                require(state["dirty"] is dirty and state["saved_revision"] == version,
                        "Unexpected dirty flag or previous save number")
                if version or dirty:
                    require(state["status_text"].startswith("Unsaved" if dirty else "Saved"),
                            "Unexpected in-application status")
                require(not path.is_symlink(), "Unexpected link")
                raw = path.read_bytes() if path.is_file() else None
                expected_raw = (saved_value + "\n").encode() if saved_value is not None else None
                require(raw == expected_raw, "Unexpected actual file bytes")
                steps.append(dict(text=expected, dirty=dirty, saved_revision=version,
                                  status=state["status_text"],
                                  actual_sha256=hashlib.sha256(raw).hexdigest() if raw else None))
            sample("", False, 0, None)
            for n, text in enumerate((prefix, suffix)):
                value = prefix if n == 0 else prefix + suffix
                client.call("click", op_id="focus" + str(n), target="entry", **box)
                client.call("type", op_id="text" + str(n), text=text, **box)
                sample(value, True, n, prefix if n else None)
                saved = client.call("click", op_id="save" + str(n), target="button", **box)
                require(saved["receipt"]["state"] == "OBSERVED", "Save was not acknowledged")
                sample(value, False, n + 1, value)
        finally:
            proc.stdin.close()
            code = proc.wait(timeout=25)
            proc.stdout.close()
        require(code == 0 and not list(folder.iterdir()), "Unconfirmed EOF cleanup")
    evidence = dict(status="PASS_CLI_STDIO", steps=steps, cleanup=True, box=box,
                    expected_suffix_position=len(prefix),
                    suffix_position=steps[-1]["text"].index(suffix))
    (output / "report.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(evidence["status"])


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
