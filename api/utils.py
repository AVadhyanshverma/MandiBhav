def make_response(data=None, count=None, error=None):
    if error:
        return {"ok": False, "error": error}
    return {
        "ok": True,
        "data": data if data is not None else [],
        "count": count if count is not None else len(data) if data is not None else 0
    }
