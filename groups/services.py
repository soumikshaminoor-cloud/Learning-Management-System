from django.db import transaction

from enrollments.services import annotate_enrollments, enroll_user
from enrollments.models import Enrollment
from .models import Assignment


def _enroll_member(user, assignment):
    _, created = enroll_user(user, assignment.course, assigned_by=assignment.assigned_by)
    return created


@transaction.atomic
def create_assignment(group, course, actor, due_date=None, note=""):
    assignment = Assignment.objects.create(group=group, course=course, assigned_by=actor, due_date=due_date, note=note)
    for user in group.members.filter(is_active=True):
        _enroll_member(user, assignment)
    return assignment


@transaction.atomic
def add_members(group, users):
    """Add learners and enroll them in every course already assigned to the group."""
    added = 0
    assignments = list(group.assignments.select_related("course"))
    existing = set(group.members.values_list("pk", flat=True))
    for user in users:
        if user.pk in existing:
            continue
        group.members.add(user)
        added += 1
        for assignment in assignments:
            _enroll_member(user, assignment)
    return added


def due_dates_for_user(user):
    """{course_id: earliest due date} from the learner's group assignments."""
    result = {}
    for a in Assignment.objects.filter(group__members=user, due_date__isnull=False):
        if a.course_id not in result or a.due_date < result[a.course_id]:
            result[a.course_id] = a.due_date
    return result


def assignment_progress(assignment):
    """Annotated enrollments for the group's members in the assigned course."""
    enrollments = Enrollment.objects.filter(course=assignment.course, user__in=assignment.group.members.all()) \
        .select_related("user", "course")
    return annotate_enrollments(enrollments)
