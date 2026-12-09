from app.db.session import SessionLocal
from app.models import User
from app.services import workspace_context
from sqlalchemy import select
from tests.test_project_isolation import _project_with_scan
from tests.conftest import make_user


def test_every_assistant_sees_own_workspace_only(client, auth):
    _project_with_scan(client, auth, "alpha", "alpha_marker")
    other = make_user(client, "w@example.com")
    _project_with_scan(client, other, "secret-project", "zzz_marker")
    with SessionLocal() as db:
        me = db.scalars(select(User).where(User.email != "w@example.com")).first()
        text = workspace_context.build(db, me, "summarise the report for alpha")
    assert "alpha" in text and "Do NOT write code" in text
    assert "secret-project" not in text and "zzz_marker" not in text
