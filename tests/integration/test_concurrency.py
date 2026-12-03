"""Two users working on the same records at the same moment."""

import threading

from app.core.exceptions import RbiError, ValidationError
from tests.integration.helpers import household_form, resident_form


def _together(*jobs):
    """Run the jobs in parallel threads; return the errors they raised."""
    barrier, errors = threading.Barrier(len(jobs)), []

    def run(job):
        barrier.wait()
        try:
            job()
        except Exception as error:  # collected for the assertion
            errors.append(error)

    threads = [threading.Thread(target=run, args=(job,)) for job in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads)
    return errors


def test_member_numbers_never_collide(sign_in):
    first, second = sign_in("admin"), sign_in("admin")
    household_id = first.households.create(household_form(first.database)).household_id

    def add_many(services):
        for _ in range(10):
            services.inhabitants.add(household_id, resident_form())

    errors = _together(lambda: add_many(first), lambda: add_many(second))

    assert errors == []
    numbers = [m.member_number for m in first.households.details(household_id).members]
    assert numbers == list(range(1, 21))


def test_only_one_of_two_simultaneous_heads_is_accepted(sign_in):
    first, second = sign_in("admin"), sign_in("admin")
    for _ in range(5):
        household_id = first.households.create(household_form(first.database)).household_id
        errors = _together(
            lambda: first.inhabitants.add(
                household_id, resident_form(relationship_to_head="Head")),
            lambda: second.inhabitants.add(
                household_id, resident_form(relationship_to_head="Head")),
        )
        assert len(errors) == 1 and isinstance(errors[0], ValidationError), errors
        assert len(first.households.details(household_id).members) == 1


def test_opposite_transfers_do_not_deadlock(sign_in):
    first, second = sign_in("admin"), sign_in("admin")
    left = first.households.create(household_form(first.database)).household_id
    right = first.households.create(household_form(first.database)).household_id
    one = first.inhabitants.add(left, resident_form()).record_id
    two = first.inhabitants.add(right, resident_form()).record_id

    def swing(services, record_id, homes):
        for turn in range(8):
            services.inhabitants.transfer(record_id, homes[turn % 2], "Daughter")

    errors = _together(
        lambda: swing(first, one, (right, left)),
        lambda: swing(second, two, (left, right)),
    )
    assert [e for e in errors if not isinstance(e, RbiError)] == []
    assert errors == []
    assert first.inhabitants.get(one).household_id == left
    assert first.inhabitants.get(two).household_id == right
