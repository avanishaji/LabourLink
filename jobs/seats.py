"""Seat counting (BR-13 and BR-14).

Job applications and engagements arrive in Phase 4. Until then no seat is
held by a worker, so the two functions below return 0. Phase 4 fills them in.
"""

from .models import JobVacancy

Status = JobVacancy.Status


def held_seats(vacancy):
    """Unexpired offers plus active and completed engagements."""
    return 0


def completed_seats(vacancy):
    return 0


def committed_seats(requirement, excluding=None):
    """Seats of one skill already promised, across every contractor."""
    total = 0
    vacancies = JobVacancy.objects.filter(requirement=requirement)
    if excluding:
        vacancies = vacancies.exclude(pk=excluding)
    for vacancy in vacancies:
        if vacancy.status == Status.OPEN:
            total += vacancy.openings
        elif vacancy.status == Status.CLOSED:
            total += held_seats(vacancy)
        else:
            total += completed_seats(vacancy)
    return total
