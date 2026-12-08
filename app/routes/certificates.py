"""Certificate issue, PDF and public verification. Owner: B."""
import io
import secrets
import string
from datetime import timedelta

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config, progress
from app.auth import current_user
from app.db import Certificate, User, get_db, utcnow
from app.limiter import limiter

router = APIRouter()

CODE_ALPHABET = string.ascii_uppercase + string.digits


def new_cert_code(db: Session) -> str:
    """SS-<YEAR>-<8 random uppercase alphanumerics>, from a cryptographic source."""
    while True:
        code = f"SS-{utcnow().year}-{''.join(secrets.choice(CODE_ALPHABET) for _ in range(8))}"
        if db.scalar(select(Certificate.id).where(Certificate.cert_code == code)) is None:
            return code


def cert_status(cert: Certificate) -> str:
    return "VALID" if cert.expires_at > utcnow() else "EXPIRED"


def _owner_cert(db: Session, code: str, user: User) -> Certificate:
    cert = db.scalar(select(Certificate).where(Certificate.cert_code == code))
    if cert is None or cert.user_id != user.id:
        raise HTTPException(404, "Certificate not found")
    return cert


def verify_data(db: Session, code: str) -> dict:
    """Public view of a certificate. Never includes the email."""
    cert = db.scalar(select(Certificate).where(Certificate.cert_code == code.strip().upper()))
    if cert is None:
        return {"status": "NOT_FOUND"}
    return {
        "status": cert_status(cert),
        "cert_code": cert.cert_code,
        "name": cert.user.name,
        "org": cert.user.org.name if cert.user.org else None,
        "issued_at": cert.issued_at.isoformat(),
        "expires_at": cert.expires_at.isoformat(),
        "categories": cert.categories,
    }


@router.post("/api/certificates/issue")
def issue_certificate(user: User = Depends(current_user), db: Session = Depends(get_db)):
    existing = progress.valid_certificate(db, user.id)
    if existing is not None:
        return progress.cert_summary(existing)

    prog = progress.user_progress(db, user.id)
    if not prog["all_passed"]:
        raise HTTPException(403, "Pass every category before requesting a certificate")

    now = utcnow()
    cert = Certificate(
        cert_code=new_cert_code(db),
        user_id=user.id,
        issued_at=now,
        expires_at=now + timedelta(days=config.CERT_VALIDITY_DAYS),
        categories=[c["category"] for c in prog["categories"]],
        scores={c["category"]: c["best_score"] for c in prog["categories"]},
    )
    db.add(cert)
    db.commit()
    return progress.cert_summary(cert)


def render_pdf(cert: Certificate) -> bytes:
    buf = io.BytesIO()
    width, height = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(width, height))
    navy = colors.HexColor("#1f3a5f")

    c.setStrokeColor(navy)
    c.setLineWidth(4)
    c.rect(24, 24, width - 48, height - 48)
    c.setLineWidth(1)
    c.rect(32, 32, width - 64, height - 64)

    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 34)
    c.drawCentredString(width / 2, height - 110, "Certificate of Completion")
    c.setFont("Helvetica", 16)
    c.drawCentredString(width / 2, height - 140, "Scam Awareness Training")

    c.setFillColor(colors.black)
    c.setFont("Helvetica", 14)
    c.drawCentredString(width / 2, height - 190, "This certifies that")
    c.setFont("Helvetica-Bold", 30)
    c.drawCentredString(width / 2, height - 232, cert.user.name)
    c.setFont("Helvetica", 14)
    if cert.user.org:
        c.drawCentredString(width / 2, height - 258, f"of {cert.user.org.name}")
    c.drawCentredString(width / 2, height - 288, "has completed the training and passed the test in every category:")

    labels = {"sms": "SMS", "social_media": "Social Media", "email": "Email", "phone": "Phone Call"}
    line = "   |   ".join(
        f"{labels.get(cat, cat)}: {cert.scores.get(cat, '?')}/{config.test_total(cat)}" for cat in cert.categories
    )
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(width / 2, height - 316, line)

    c.setFont("Helvetica", 12)
    c.drawString(60, 130, f"Issued: {cert.issued_at:%d %b %Y}")
    c.drawString(60, 112, f"Expires: {cert.expires_at:%d %b %Y}")
    c.drawString(60, 94, f"Certificate ID: {cert.cert_code}")

    verify_url = f"{config.BASE_URL.rstrip('/')}/verify/{cert.cert_code}"
    qr_img = qrcode.make(verify_url).convert("RGB")
    c.drawImage(ImageReader(qr_img), width - 190, 70, 110, 110)
    c.setFont("Helvetica", 9)
    c.drawCentredString(width - 135, 58, "Scan to verify")

    c.setFont("Helvetica-Oblique", 9)
    c.setFillColor(colors.grey)
    c.drawCentredString(
        width / 2, 44, "Proof of training completion. Training aid: when unsure, contact your bank or the official source directly."
    )
    c.showPage()
    c.save()
    return buf.getvalue()


@router.get("/api/certificates/{code}/pdf")
def certificate_pdf(code: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cert = _owner_cert(db, code, user)
    return Response(
        render_pdf(cert),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{cert.cert_code}.pdf"'},
    )


@router.get("/api/verify/{code}")
@limiter.limit(config.VERIFY_RATE_LIMIT)
def api_verify(request: Request, code: str, db: Session = Depends(get_db)):
    data = verify_data(db, code)
    if data["status"] == "NOT_FOUND":
        raise HTTPException(404, detail={"status": "NOT_FOUND"})
    return data
