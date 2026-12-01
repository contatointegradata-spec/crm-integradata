from app.jobs import worker


def test_worker_registers_contract_alerts_daily() -> None:
    assert worker.contract_alerts in worker.WorkerSettings.functions
    names = {job.name for job in worker.WorkerSettings.cron_jobs}
    assert "cron:contract_alerts" in names


def test_worker_delivers_webhooks_every_minute() -> None:
    assert worker.deliver_webhooks in worker.WorkerSettings.functions
    job = next(j for j in worker.WorkerSettings.cron_jobs if j.name == "cron:deliver_webhooks")
    assert job.minute is None and job.second == 0
