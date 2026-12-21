from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from common.decorators import admin_required, student_required
from .forms import GlossaryForm
from .models import GlossaryTerm, Notification, UserBadge, XPEvent
from . import services


@login_required
def notification_list(request):
    qs = Notification.objects.filter(user=request.user)
    if request.GET.get("filter") == "unread":
        qs = qs.filter(is_read=False)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "engagement/notifications.html", {"page": page, "filter": request.GET.get("filter", "")})


@login_required
def notification_open(request, pk):
    note = get_object_or_404(Notification, pk=pk, user=request.user)
    if not note.is_read:
        note.is_read = True
        note.save(update_fields=["is_read"])
    return redirect(note.link if note.link.startswith("/") else "engagement:notifications")


@login_required
@require_POST
def notification_read_all(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return redirect("engagement:notifications")


@login_required
def leaderboard(request):
    rows = list(services.leaderboard(20))
    return render(request, "engagement/leaderboard.html", {
        "rows": rows, "my_rank": services.rank_of(request.user), "my_xp": services.total_xp(request.user),
        "xp_rules": [("Complete a lesson", services.XP_LESSON), ("Pass a final quiz", services.XP_QUIZ_PASS),
                     ("Score 90% or more", services.XP_QUIZ_EXCELLENT),
                     ("Complete a course", services.XP_COURSE_COMPLETE)]})


@student_required
def achievements(request):
    earned = {b.code: b for b in UserBadge.objects.filter(user=request.user)}
    badges = [{"code": c, "name": n, "description": d, "icon": i, "earned": earned.get(c)}
              for c, (n, d, i) in services.BADGES.items()]
    xp = services.total_xp(request.user)
    history = XPEvent.objects.filter(user=request.user)[:15]
    return render(request, "engagement/achievements.html", {
        "badges": badges, "level": services.level_info(xp), "history": history,
        "rank": services.rank_of(request.user)})


def glossary(request):
    q = request.GET.get("q", "").strip()
    letter = request.GET.get("letter", "").upper()[:1]
    terms = GlossaryTerm.objects.all()
    if q:
        terms = terms.filter(Q(term__icontains=q) | Q(definition__icontains=q))
    if letter.isalpha():
        terms = terms.filter(term__istartswith=letter)
    letters = sorted({t[0].upper() for t in GlossaryTerm.objects.values_list("term", flat=True) if t})
    return render(request, "engagement/glossary.html", {"terms": terms, "q": q, "letter": letter, "letters": letters})


@admin_required
def glossary_manage(request):
    form = GlossaryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Term added.")
        return redirect("engagement:glossary_manage")
    q = request.GET.get("q", "").strip()
    terms = GlossaryTerm.objects.filter(Q(term__icontains=q) | Q(definition__icontains=q)) if q else GlossaryTerm.objects.all()
    page = Paginator(terms, 20).get_page(request.GET.get("page"))
    return render(request, "manage/glossary.html", {"form": form, "page": page, "q": q})


@admin_required
def glossary_edit(request, pk):
    term = get_object_or_404(GlossaryTerm, pk=pk)
    form = GlossaryForm(request.POST or None, instance=term)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Term updated.")
        return redirect("engagement:glossary_manage")
    return render(request, "manage/glossary_form.html", {"form": form, "term": term})


@admin_required
@require_POST
def glossary_delete(request, pk):
    get_object_or_404(GlossaryTerm, pk=pk).delete()
    messages.success(request, "Term deleted.")
    return redirect("engagement:glossary_manage")
