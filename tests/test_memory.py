from pi2x.memory import ProjectMemory


def test_memory_roundtrip_and_retrieval(tmp_path):
    memory=ProjectMemory(tmp_path)
    memory.remember("Architecture decision: use SQLite for durable local state", "decision", 5, ["database","architecture"])
    memory.remember("Reproduced bug: login route returns 500", "bug", 4, ["auth"])
    found=memory.retrieve("SQLite architecture", 5)
    assert found and "SQLite" in found[0]["content"]

def test_memory_redacts_common_secret_patterns(tmp_path):
    memory=ProjectMemory(tmp_path)
    record=memory.remember("api_key=supersecretvalue and sk-abcdefghijklmnop")
    assert "supersecretvalue" not in record["content"]
    assert "sk-abcdefghijklmnop" not in record["content"]

def test_checkpoint_atomic_roundtrip(tmp_path):
    memory=ProjectMemory(tmp_path)
    memory.checkpoint("session-1", {"next":"run tests","pending":["T-2"]})
    assert memory.resume("session-1") == {"next":"run tests","pending":["T-2"]}

def test_checkpoint_rejects_path_traversal(tmp_path):
    memory=ProjectMemory(tmp_path)
    try:
        memory.checkpoint("../outside", {})
    except ValueError:
        pass
    else:
        assert False, "unsafe session id accepted"
