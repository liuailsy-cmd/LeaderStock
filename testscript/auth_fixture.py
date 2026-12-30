"""Authenticated requests for temporary test profiles only."""
from tools.server.api.auth import COOKIE
from database.paths import USERS


def session_headers(app,name="local"):
    store = app.state.accounts
    assert store.path.parent.resolve()!=USERS.parent.resolve()
    path = store.code_file(name)
    token = store.authenticate(name,"temporary-test-password",path.read_text() if path.exists() else "")
    assert token
    return {"Cookie":f"{COOKIE}={token}"}
