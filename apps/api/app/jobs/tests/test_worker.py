from app.jobs import worker


def test_worker_registers_contract_alerts_daily() -> None:
    assert worker.contract_alerts in worker.WorkerSettings.functions
    assert len(worker.WorkerSettings.cron_jobs) == 1
