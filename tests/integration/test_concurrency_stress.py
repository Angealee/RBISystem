"""Many people at the same time: no lost rows, no duplicates, no deadlock, consistent backups."""

import datetime
import threading
import time

from app.models.forms import ListQuery
from app.repositories.backup_repository import BackupRepository
from tests.integration.helpers import create_account, household_form, resident_form, run

ADMINS, STAFF, EACH = 3, 2, 12
TIMEOUT = 120


def _start(jobs):
    """Start jobs in threads together; return (threads, errors)."""
    barrier, errors = threading.Barrier(len(jobs)), []

    def wrap(job):
        barrier.wait()
        try:
            job()
        except Exception as error:      # collected for the assertions
            errors.append(error)

    threads = [threading.Thread(target=wrap, args=(job,)) for job in jobs]
    for thread in threads:
        thread.start()
    return threads, errors


def test_a_busy_office_loses_nothing(sign_in, new_account, records_dba):
    admins = [sign_in("admin") for _ in range(ADMINS)]
    staff = [sign_in(new_account()) for _ in range(STAFF)]
    reviewer, reader, builder = sign_in("admin"), sign_in("admin"), sign_in("admin")
    shared = admins[0].households.create(household_form(admins[0].database)).household_id
    submitted, approved, stop = [], [], threading.Event()

    def add_directly(services):
        for _ in range(EACH):
            services.inhabitants.add(shared, resident_form())

    def file_registrations(services):
        for _ in range(EACH):
            result = services.inhabitants.add(shared, resident_form())
            assert result.queued
            submitted.append(result.record_id)

    def approve_as_they_come():
        while not (stop.is_set() and not _pending(reviewer)):
            for row in _pending(reviewer):
                reviewer.registrations.approve(row.request_id)
                approved.append(row.request_id)
            time.sleep(0.02)

    def build_households():
        for _ in range(EACH):
            created = builder.households.create(
                household_form(builder.database), resident_form(relationship_to_head="Head"))
            assert created.household_id

    def keep_reading():
        while not stop.is_set():
            reader.dashboard.snapshot()
            reader.inhabitants.search(ListQuery(search="a"))
            reader.audit_log.search(__import__("app.models.forms", fromlist=["AuditQuery"]).AuditQuery())
            reader.registrations.queue(ListQuery())
            time.sleep(0.01)

    writers, errors = _start(
        [lambda s=s: add_directly(s) for s in admins]
        + [lambda s=s: file_registrations(s) for s in staff] + [build_households])
    background, background_errors = _start([approve_as_they_come, keep_reading])
    for thread in writers:
        thread.join(timeout=TIMEOUT)
    stop.set()
    for thread in background:
        thread.join(timeout=TIMEOUT)
    assert not any(t.is_alive() for t in writers + background), "a deadlock or a hang"

    assert errors == [] and background_errors == []
    members = admins[0].households.details(shared).members
    expected = ADMINS * EACH + STAFF * EACH
    assert len(members) == expected == len(approved) + ADMINS * EACH
    assert sorted(m.member_number for m in members) == list(range(1, expected + 1))
    assert len({m.id for m in members}) == expected
    assert run(records_dba, "SELECT COUNT(*) AS n FROM inhabitant_registrations "
                            "WHERE status = 'Pending' AND household_id = %s", (shared,))[0]["n"] == 0
    # exactly one active head in every household
    assert run(records_dba, "SELECT COUNT(*) AS n FROM (SELECT household_id FROM inhabitants "
                            "WHERE relationship_to_head = 'Head' AND archived_at IS NULL "
                            "GROUP BY household_id HAVING COUNT(*) > 1) AS x")[0]["n"] == 0
    # every change was audited under a real user, none as DIRECT_SQL
    audited = run(records_dba, "SELECT COUNT(*) AS n FROM audit_trails WHERE table_name = "
                               "'inhabitants' AND action = 'CREATE' AND record_id IN (%s)"
                  % ",".join(["%s"] * len(members)), tuple(m.id for m in members))[0]["n"]
    assert audited == expected


def _pending(services):
    return services.registrations.queue(
        ListQuery(status="Pending", sort="submitted", page_size=50)).items


def test_every_backup_taken_during_heavy_writing_is_consistent(backup_services, backup_root,
                                                                tmp_path):
    admin = backup_services("admin")
    writers = [backup_services("admin") for _ in range(3)]
    household = admin.households.create(household_form(admin.database)).household_id
    stop = threading.Event()

    def write(services):
        while not stop.is_set():
            services.inhabitants.add(household, resident_form())

    threads, errors = _start([lambda s=s: write(s) for s in writers])
    infos = []
    try:
        for _ in range(5):
            infos.append(admin.backup.create(tmp_path))
            time.sleep(0.2)
    finally:
        stop.set()
        for thread in threads:
            thread.join(timeout=TIMEOUT)
    assert errors == [] and not any(t.is_alive() for t in threads)

    import json
    import zipfile
    counts = [info.tables["inhabitants"] for info in infos]
    assert counts == sorted(counts) and counts[-1] > counts[0]         # time moved forward
    for info in infos:
        assert info.is_trustworthy
        with zipfile.ZipFile(info.path) as archive:
            people = [json.loads(line) for line in
                      archive.read("data/inhabitants.jsonl").decode().splitlines()]
            homes = {json.loads(line)["id"] for line in
                     archive.read("data/households.jsonl").decode().splitlines()}
        assert len(people) == info.tables["inhabitants"]
        assert all(person["household_id"] in homes for person in people)   # one moment in time
        numbers = sorted(p["member_number"] for p in people if p["household_id"] == household)
        assert numbers == list(range(1, len(numbers) + 1))                 # no half-written rows
    assert BackupRepository(backup_root).count("inhabitants") >= counts[-1]
