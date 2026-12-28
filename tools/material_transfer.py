"""Receive one pinned material through an assigned worker's existing LogicAtlas MCP client."""
import base64
import hashlib
from pathlib import Path
import re
import shutil
import tempfile


def download(call, card, url, sha256, size, destination, *, max_refresh=8):
    """Call takes (tool_name, arguments) and returns the mcp_work result dict."""
    if not (re.fullmatch(r"/api/task-files/f_[a-f0-9]{32}", url)
            and re.fullmatch(r"[a-f0-9]{64}", sha256) and type(size) is int and size > 0):
        raise ValueError("pin a stored attachment, SHA-256 and exact byte count")
    target = Path(destination)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    refreshes = 0

    def request(name, fields, *, can_refresh=False):
        result = call(name, {"id": card, **fields})
        if result.get("ok") is not True:
            status = result.get("error", {}).get("status")
            if status == 409 and can_refresh:
                return None
            raise ValueError(f"{name} failed ({status})")
        return result

    def locate():
        meta = request("task_work_get", {"view": "items"})
        hits = [a for a in meta["attachments"] if a.get("url") == url]
        if meta["id"] != card or not meta["rev"] or len(hits) != 1:
            raise ValueError("material removed, replaced or ambiguous")
        return dict(index=hits[0]["index"], rev=meta["rev"]), hits[0]["name"]

    locator, label = locate()

    def current(name, fields):
        nonlocal locator, refreshes
        while True:
            result = request(name, {**locator, **fields}, can_refresh=True)
            if result is not None:
                return result
            if refreshes >= max_refresh:
                raise ValueError("material revision refresh limit reached")
            updated, new_label = locate()
            if updated["rev"] == locator["rev"] or new_label != label:
                raise ValueError("unresolved conflict or renamed material")
            locator = updated
            refreshes += 1

    digest = hashlib.sha256()
    retries = 0
    page = {"view": "file"}
    with tempfile.TemporaryFile(dir=target.parent) as staged:
        while staged.tell() < size:
            # A response can arrive without a page receipt. Discard its bytes.
            # Repeat that same offset once, with the last acknowledged proof.
            for attempt in range(2):
                row = current("task_work_get", page)
                if (row["id"] != card or row["name"] != label or row["size"] != size
                        or row["sha256"] != sha256 or row["offset"] != staged.tell()):
                    raise ValueError("material identity or offset mismatch")
                proof = row.get("download_proof")
                if isinstance(proof, str) and proof.strip():
                    break
                if attempt or retries >= 3:
                    raise ValueError(f"missing material page proof at byte {staged.tell()}")
                retries += 1
            data = base64.b64decode(row["content_base64"], validate=True)
            end = staged.tell() + len(data)
            if not data or end > size or row["next_offset"] != (end if end < size else None):
                raise ValueError("invalid material page boundary")
            staged.write(data)
            digest.update(data)
            page.update(offset=end, proof=proof)
        if digest.hexdigest() != sha256:
            raise ValueError("material SHA-256 mismatch")
        staged.seek(0)
        with target.open("xb") as out:
            shutil.copyfileobj(staged, out)
    current("task_file_confirm", {"stage": "downloaded", "revision": sha256, "proof": page["proof"]})
    return {"size": size, "sha256": sha256, "refreshes": refreshes, "page_retries": retries}
