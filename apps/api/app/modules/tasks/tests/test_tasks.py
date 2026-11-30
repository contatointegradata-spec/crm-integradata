from datetime import date, timedelta

from httpx import AsyncClient

from app.core.clock import today_local
from app.modules.tasks.service import next_due

URL = "/api/v1/tasks"


def test_next_due_handles_month_ends() -> None:
    assert next_due(date(2026, 1, 31), "monthly") == date(2026, 2, 28)
    assert next_due(date(2026, 12, 15), "monthly") == date(2027, 1, 15)
    assert next_due(date(2028, 2, 29), "yearly") == date(2029, 2, 28)
    assert next_due(date(2026, 11, 30), "weekly") == date(2026, 12, 7)


async def test_crud_and_due_filters(logged_client: AsyncClient) -> None:
    today = today_local()
    contact = (await logged_client.post("/api/v1/contacts", json={"name": "Ana"})).json()
    for title, due in [
        ("Atrasada", today - timedelta(days=2)),
        ("Hoje", today),
        ("Amanhã", today + timedelta(days=1)),
        ("Sem prazo", None),
    ]:
        res = await logged_client.post(
            URL,
            json={
                "title": title,
                "due_date": due.isoformat() if due else None,
                "contact_id": contact["id"],
                "kind": "follow_up",
            },
        )
        assert res.status_code == 201, res.text

    all_open = (await logged_client.get(URL)).json()
    assert [t["title"] for t in all_open] == ["Atrasada", "Hoje", "Amanhã", "Sem prazo"]
    assert all_open[0]["is_overdue"] is True
    assert all_open[0]["assignee"]["name"] == "Admin"  # padrão: quem criou
    assert all_open[0]["contact"]["name"] == "Ana"

    def titles(res: object) -> list[str]:
        return [t["title"] for t in res.json()]  # type: ignore[attr-defined]

    assert titles(await logged_client.get(URL, params={"due": "overdue"})) == ["Atrasada"]
    assert titles(await logged_client.get(URL, params={"due": "today"})) == ["Hoje"]
    assert titles(await logged_client.get(URL, params={"due": "no_date"})) == ["Sem prazo"]
    assert len((await logged_client.get(URL, params={"contact_id": contact["id"]})).json()) == 4

    today_summary = (await logged_client.get("/api/v1/today")).json()
    assert today_summary["tasks_today"] == 1
    assert today_summary["tasks_overdue"] == 1
    assert today_summary["follow_ups_pending"] == 2
    assert today_summary["new_leads_7d"] == 1
    assert [t["title"] for t in today_summary["agenda"]] == ["Atrasada", "Hoje"]


async def test_complete_logs_timeline_and_recurs(logged_client: AsyncClient) -> None:
    contact = (await logged_client.post("/api/v1/contacts", json={"name": "Ana"})).json()
    due = today_local() - timedelta(days=10)
    task = (
        await logged_client.post(
            URL,
            json={
                "title": "Ligar",
                "kind": "call",
                "due_date": due.isoformat(),
                "recurrence": "weekly",
                "contact_id": contact["id"],
            },
        )
    ).json()
    res = await logged_client.post(f"{URL}/{task['id']}/complete")
    body = res.json()
    assert body["task"]["status"] == "done"
    # próxima ocorrência semanal a partir do prazo, já no futuro (pula as que passaram)
    next_date = date.fromisoformat(body["next_task"]["due_date"])
    assert next_date >= today_local()
    assert (next_date - due).days % 7 == 0

    timeline = (await logged_client.get(f"/api/v1/contacts/{contact['id']}/timeline")).json()
    assert timeline["items"][0]["subject"] == "Ligação concluída: Ligar"
    detail = (await logged_client.get(f"/api/v1/contacts/{contact['id']}")).json()
    assert detail["last_activity_at"] is not None

    done = (await logged_client.get(URL, params={"status": "done"})).json()
    assert [t["id"] for t in done] == [task["id"]]
    res = await logged_client.post(f"{URL}/{task['id']}/reopen")
    assert res.json()["status"] == "open"


async def test_recurring_requires_due_date_and_delete(logged_client: AsyncClient) -> None:
    res = await logged_client.post(URL, json={"title": "X", "recurrence": "daily"})
    assert res.status_code == 422
    task = (await logged_client.post(URL, json={"title": "X"})).json()
    res = await logged_client.patch(f"{URL}/{task['id']}", json={"status": "done"})
    assert res.json()["status"] == "done"
    assert (await logged_client.delete(f"{URL}/{task['id']}")).status_code == 204
    assert (await logged_client.get(f"{URL}/{task['id']}")).status_code == 404
    assert (await logged_client.post(f"{URL}/{task['id']}/restore")).status_code == 200
