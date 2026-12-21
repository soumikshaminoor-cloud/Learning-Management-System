"""Certificate eligibility, issuing and PDF rendering (ReportLab)."""
import io
import logging
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.urls import reverse
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from assessments.models import QuizAttempt
from enrollments.models import Enrollment
from enrollments.services import required_lessons_completed
from .models import Certificate

log = logging.getLogger(__name__)

NAVY, BLUE, CYAN, GRAY = HexColor("#101828"), HexColor("#2563EB"), HexColor("#06B6D4"), HexColor("#667085")


# ------------------------------------------------------------------ rules
def eligible_attempt(user, course):
    """Return (attempt, reason). `attempt` is the passing attempt a certificate may be issued for."""
    if not Enrollment.objects.filter(user=user, course=course).exists():
        return None, "The learner is not enrolled in this course."
    if not required_lessons_completed(user, course):
        return None, "Not all required lessons are completed."
    attempt = (QuizAttempt.objects.filter(user=user, quiz__course=course, is_passed=True)
               .order_by("-percentage", "-submitted_at").first())
    if attempt is None:
        return None, "The final quiz has not been passed."
    return attempt, ""


def verification_url(certificate_id, request=None):
    path = reverse("certificates:verify", args=[certificate_id])
    if settings.SITE_URL:
        return settings.SITE_URL + path
    if request is not None:
        return request.build_absolute_uri(path)
    return path


def signatory_name(course):
    if settings.CERTIFICATE_SIGNATORY_NAME:
        return settings.CERTIFICATE_SIGNATORY_NAME
    if course.instructor_id:
        return course.instructor.display_name
    admin = get_user_model().objects.filter(role="admin", is_active=True).order_by("date_joined").first()
    return admin.display_name if admin else "Authorized Administrator"


# --------------------------------------------------------------- issuing
def issue_certificate(attempt, request=None):
    """Create the certificate (once) for a passing attempt and render its PDF.
    Idempotent: returns the existing certificate when one has already been issued."""
    user, course = attempt.user, attempt.quiz.course
    ok_attempt, reason = eligible_attempt(user, course)
    if ok_attempt is None:
        raise PermissionError(reason)
    existing = Certificate.objects.filter(user=user, course=course).first()
    if existing:
        if not existing.pdf_file:
            render_into(existing, request)
        return existing
    try:
        with transaction.atomic():
            cert = Certificate.objects.create(user=user, course=course, quiz_attempt=ok_attempt)
            render_into(cert, request)  # failure here rolls the row back too
    except IntegrityError:  # a concurrent request won the race
        return Certificate.objects.get(user=user, course=course)
    from engagement.services import on_certificate_issued
    on_certificate_issued(cert)
    return cert


def render_into(certificate, request=None):
    pdf = build_pdf(certificate, verification_url(certificate.certificate_id, request))
    if certificate.pdf_file:
        certificate.pdf_file.delete(save=False)
    certificate.pdf_file.save(f"{certificate.certificate_id}.pdf", ContentFile(pdf), save=True)


# ------------------------------------------------------------------ PDF
def _fonts():
    """Standard Latin fonts, or a custom TTF (CERTIFICATE_FONT_PATH) for other scripts."""
    path = settings.CERTIFICATE_FONT_PATH
    if path and os.path.exists(path):
        if "DLMS-Custom" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("DLMS-Custom", path))
        return {"title": "DLMS-Custom", "name": "DLMS-Custom", "body": "DLMS-Custom", "bold": "DLMS-Custom"}
    return {"title": "Times-Bold", "name": "Times-BoldItalic", "body": "Helvetica", "bold": "Helvetica-Bold"}


def _fit(c, text, font, size, max_width, min_size=12):
    while size > min_size and c.stringWidth(text, font, size) > max_width:
        size -= 1
    return size


def _wrap(c, text, font, size, max_width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if c.stringWidth(trial, font, size) <= max_width:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + [line] if line else lines


def _logo(c, x, y, s):
    """Vector shield logo; (x, y) is the bottom-left corner, s the height."""
    k = s / 64.0
    def pt(px, py):
        return x + px * k, y + (64 - py) * k
    def shield(inset, color):
        p = c.beginPath()
        p.moveTo(*pt(32, 4 + inset)); p.lineTo(*pt(56 - inset, 13 + inset)); p.lineTo(*pt(56 - inset, 30))
        p.curveTo(*pt(56 - inset, 44), *pt(46, 55), *pt(32, 60 - inset))
        p.curveTo(*pt(18, 55), *pt(8 + inset, 44), *pt(8 + inset, 30)); p.lineTo(*pt(8 + inset, 13 + inset)); p.close()
        c.setFillColor(color); c.drawPath(p, fill=1, stroke=0)
    shield(0, BLUE); shield(6, NAVY)
    c.setStrokeColor(white); c.setLineWidth(4 * k); c.setLineCap(1); c.setLineJoin(1)
    p = c.beginPath(); p.moveTo(*pt(26, 31)); p.lineTo(*pt(31, 36)); p.lineTo(*pt(40, 26)); c.drawPath(p, fill=0, stroke=1)


def build_pdf(certificate, verify_url):
    user, course, attempt = certificate.user, certificate.course, certificate.quiz_attempt
    f = _fonts()
    W, H = landscape(A4)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f"Certificate {certificate.certificate_id}")
    c.setAuthor(settings.PLATFORM_NAME)

    # frame
    c.setFillColor(HexColor("#F8FAFC")); c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setStrokeColor(NAVY); c.setLineWidth(4); c.rect(22, 22, W - 44, H - 44, fill=0, stroke=1)
    c.setStrokeColor(CYAN); c.setLineWidth(1.2); c.rect(30, 30, W - 60, H - 60, fill=0, stroke=1)
    c.setFillColor(NAVY); c.rect(30, H - 112, W - 60, 82, fill=1, stroke=0)

    # header: logo + platform name
    _logo(c, 52, H - 100, 58)
    c.setFillColor(white); c.setFont(f["bold"], 20); c.drawString(122, H - 68, settings.PLATFORM_NAME)
    c.setFillColor(CYAN); c.setFont(f["body"], 11); c.drawString(122, H - 86, "Cybersecurity Awareness Training")

    cx = W / 2
    c.setFillColor(NAVY); c.setFont(f["title"], 34); c.drawCentredString(cx, H - 168, "CERTIFICATE OF COMPLETION")
    c.setStrokeColor(CYAN); c.setLineWidth(2); c.line(cx - 90, H - 180, cx + 90, H - 180)

    c.setFillColor(GRAY); c.setFont(f["body"], 13); c.drawCentredString(cx, H - 210, "This is to certify that")
    name = user.get_full_name() or user.username
    size = _fit(c, name, f["name"], 38, W - 200)
    c.setFillColor(BLUE); c.setFont(f["name"], size); c.drawCentredString(cx, H - 255, name)
    nw = c.stringWidth(name, f["name"], size)
    c.setStrokeColor(GRAY); c.setLineWidth(0.6); c.line(cx - max(nw / 2, 140), H - 264, cx + max(nw / 2, 140), H - 264)

    c.setFillColor(GRAY); c.setFont(f["body"], 13)
    c.drawCentredString(cx, H - 290, "has successfully completed all required lessons of the course")
    c.setFillColor(NAVY)
    y = H - 322
    for line in _wrap(c, course.title, f["bold"], 22, W - 220)[:2]:
        c.setFont(f["bold"], 22); c.drawCentredString(cx, y, line); y -= 27

    c.setFillColor(GRAY); c.setFont(f["body"], 12.5)
    c.drawCentredString(cx, y - 8, f"and passed the final assessment with a score of {attempt.percentage:.0f}% "
                                   f"(pass mark {attempt.quiz.passing_percentage}%).")

    # footer: date + id | signature | QR
    base = 78
    c.setFillColor(NAVY); c.setFont(f["bold"], 10.5)
    c.drawString(60, base + 30, "Date of issue")
    c.setFont(f["body"], 11); c.drawString(60, base + 14, certificate.issue_date.strftime("%d %B %Y"))
    c.setFillColor(NAVY); c.setFont(f["bold"], 10.5); c.drawString(60, base - 6, "Certificate ID")
    c.setFont("Courier-Bold", 11); c.drawString(60, base - 22, certificate.certificate_id)

    c.setStrokeColor(NAVY); c.setLineWidth(0.8); c.line(cx - 110, base + 22, cx + 110, base + 22)
    c.setFillColor(NAVY); c.setFont(f["name"] if f["name"] != "DLMS-Custom" else f["bold"], 15)
    c.drawCentredString(cx, base + 30, signatory_name(course))
    c.setFont(f["body"], 10); c.setFillColor(GRAY)
    c.drawCentredString(cx, base + 8, "Authorized Administrator"); c.drawCentredString(cx, base - 5, settings.PLATFORM_NAME)

    qr_size = 84
    widget = QrCodeWidget(verify_url)
    x0, y0, x1, y1 = widget.getBounds()
    d = Drawing(qr_size, qr_size, transform=[qr_size / (x1 - x0), 0, 0, qr_size / (y1 - y0), 0, 0])
    d.add(widget)
    renderPDF.draw(d, c, W - 60 - qr_size, base - 20)
    c.setFillColor(GRAY); c.setFont(f["body"], 8.5)
    c.drawCentredString(W - 60 - qr_size / 2, base - 32, "Scan to verify")
    c.showPage()
    c.save()
    return buf.getvalue()
