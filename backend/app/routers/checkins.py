from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import Optional
from datetime import datetime, date
import os, re, io
from pydantic import BaseModel

from ..database import get_db
from ..models import (Checkin, CheckinStatus, Customer, Room, RoomStatus, Invoice, Setting, IDType)
from ..auth import get_current_user
from ..services.alert_service import trigger_checkin_alerts, trigger_checkout_alerts, get_setting

router = APIRouter(prefix="/api/checkins", tags=["checkins"])
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")


def validate_id_number(id_type: str, id_number: str) -> bool:
    patterns = {
        "aadhar": r"^\d{12}$",
        "driving_license": r"^[A-Z]{2}\d{2}[A-Z0-9]{11}$",
        "voter_id": r"^[A-Z]{3}\d{7}$",
        "passport": r"^[A-Z]\d{7}$",
        "pan": r"^[A-Z]{5}\d{4}[A-Z]$",
    }
    p = patterns.get(id_type)
    if not p:
        return True
    return bool(re.match(p, id_number.upper()))


def checkin_to_dict(ch: Checkin) -> dict:
    now = datetime.utcnow()
    nights_so_far = max(1, (now - ch.checkin_datetime).days)
    is_overdue = (
        ch.status == CheckinStatus.active and
        ch.expected_checkout is not None and
        ch.expected_checkout < now.date()
    )
    return {
        "id": ch.checkin_id,
        "checkin_id": ch.checkin_id,
        "customer_id": ch.customer_id,
        "customer": {
            "id": ch.customer.customer_id,
            "first_name": ch.customer.first_name,
            "last_name": ch.customer.last_name,
            "phone": ch.customer.phone,
            "email": ch.customer.email,
            "city": ch.customer.address,
            "id_type": str(ch.customer.id_type.value) if ch.customer.id_type else None,
            "id_number": ch.customer.id_number,
        } if ch.customer else None,
        "room_id": ch.room_id,
        "room_number": ch.room.room_number if ch.room else None,
        "room_type": str(ch.room.room_type.value) if ch.room and ch.room.room_type else None,
        "floor": ch.room.floor if ch.room else None,
        "check_in_date": ch.checkin_datetime.isoformat(),
        "checkin_datetime": ch.checkin_datetime.isoformat(),
        "expected_checkout": ch.expected_checkout.isoformat() if ch.expected_checkout else None,
        "actual_checkout": ch.actual_checkout.isoformat() if ch.actual_checkout else None,
        "adults": ch.members_count or 1,
        "children": 0,
        "members_count": ch.members_count,
        "deposit_amount": float(ch.deposit_amount),
        "tariff_per_night": float(ch.tariff_per_night),
        "nights": ch.total_nights or nights_so_far,
        "total_nights": ch.total_nights,
        "total_amount": float(ch.total_amount) if ch.total_amount else None,
        "discount_amount": float(ch.discount_amount) if ch.discount_amount else 0,
        "additional_charges": float(ch.additional_charges) if ch.additional_charges else 0,
        "gst_amount": float(ch.gst_amount) if ch.gst_amount else 0,
        "payment_mode": str(ch.payment_mode.value) if ch.payment_mode else None,
        "status": str(ch.status.value) if ch.status else "active",
        "is_overdue": is_overdue,
        "special_notes": ch.special_notes,
        "sms_alert_preference": "yes",
        "invoice_number": ch.invoice.invoice_number if ch.invoice else None,
        "created_at": ch.created_at.isoformat() if ch.created_at else None,
    }


@router.get("")
def list_checkins(
    status: Optional[str] = "active",
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 15,
    limit: int = None,  # alias for page_size
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    per_page = limit or page_size
    query = db.query(Checkin)

    if status == "overdue":
        today = datetime.utcnow().date()
        query = query.filter(
            Checkin.status == CheckinStatus.active,
            Checkin.expected_checkout < today,
            Checkin.expected_checkout.isnot(None)
        )
    elif status and status != "all":
        query = query.filter(Checkin.status == status)

    if search:
        query = query.join(Checkin.customer).join(Checkin.room).filter(
            or_(
                Customer.first_name.ilike(f"%{search}%"),
                Customer.last_name.ilike(f"%{search}%"),
                Customer.phone.ilike(f"%{search}%"),
                Room.room_number.ilike(f"%{search}%"),
            )
        )

    total = query.count()
    items = query.order_by(Checkin.checkin_datetime.desc()).offset((page - 1) * per_page).limit(per_page).all()
    return {"total": total, "page": page, "checkins": [checkin_to_dict(c) for c in items]}


@router.post("")
async def create_checkin(
    first_name: str = Form(...),
    last_name: str = Form(...),
    phone: str = Form(...),
    room_id: int = Form(...),
    members_count: int = Form(1),
    deposit_amount: float = Form(0),
    id_type: str = Form(...),
    id_number: str = Form(...),
    expected_checkout: Optional[str] = Form(None),
    address: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    nationality: str = Form("Indian"),
    gender: Optional[str] = Form(None),
    special_notes: Optional[str] = Form(None),
    sms_alert_preference: str = Form("yes"),
    id_proof: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if not re.match(r"^\d{10}$", phone):
        raise HTTPException(status_code=400, detail="Phone must be exactly 10 digits")
    if not validate_id_number(id_type, id_number):
        raise HTTPException(status_code=400, detail=f"Invalid {id_type.replace('_', ' ')} number format")

    room = db.query(Room).filter(Room.room_id == room_id).with_for_update().first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    if room.status != RoomStatus.available:
        raise HTTPException(status_code=409, detail="Room is no longer available")

    customer = db.query(Customer).filter(Customer.phone == phone).first()
    is_new = customer is None

    if customer:
        if customer.blacklisted:
            raise HTTPException(status_code=403, detail=f"Guest is blacklisted: {customer.blacklist_reason}")
        customer.first_name = first_name
        customer.last_name = last_name
        if email:
            customer.email = email
        if address:
            customer.address = address
    else:
        customer = Customer(
            first_name=first_name, last_name=last_name, phone=phone,
            email=email, address=address, id_type=id_type, id_number=id_number,
            nationality=nationality, gender=gender
        )
        db.add(customer)
        db.flush()

    id_proof_path = customer.id_proof_path
    if id_proof and id_proof.filename:
        ext = os.path.splitext(id_proof.filename)[1].lower()
        if ext not in [".jpg", ".jpeg", ".png", ".pdf"]:
            raise HTTPException(status_code=400, detail="ID proof must be JPG, PNG, or PDF")
        content = await id_proof.read()
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File must be under 5MB")
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{first_name.upper()}_{last_name.upper()}_{ts}{ext}"
        save_path = os.path.join(UPLOAD_DIR, "id_proofs", filename)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        with open(save_path, "wb") as f:
            f.write(content)
        id_proof_path = f"id_proofs/{filename}"
        customer.id_proof_path = id_proof_path

    customer.id_type = id_type
    customer.id_number = id_number
    customer.total_visits = (customer.total_visits or 0) + 1

    # Lock-in tariff from current settings
    tariff_key = {"deluxe_ac": "tariff_deluxe_ac", "ac": "tariff_ac", "non_ac": "tariff_non_ac", "house": "tariff_house"}
    room_type_str = str(room.room_type.value) if room.room_type else "non_ac"
    tariff_setting_key = tariff_key.get(room_type_str, "tariff_non_ac")
    tariff_setting = db.query(Setting).filter(Setting.setting_key == tariff_setting_key).first()
    tariff = float(tariff_setting.setting_value) if tariff_setting else float(room.base_tariff)

    checkin = Checkin(
        customer_id=customer.customer_id,
        room_id=room_id,
        checkin_datetime=datetime.utcnow(),
        expected_checkout=date.fromisoformat(expected_checkout) if expected_checkout else None,
        members_count=members_count,
        deposit_amount=deposit_amount,
        tariff_per_night=tariff,
        status=CheckinStatus.active,
        special_notes=special_notes,
        checked_in_by=current_user.user_id,
    )
    db.add(checkin)
    room.status = RoomStatus.occupied
    db.commit()
    db.refresh(checkin)

    try:
        trigger_checkin_alerts(db, checkin, customer, room, sms_alert_preference)
    except Exception:
        pass

    return checkin_to_dict(checkin)


class CheckoutRequest(BaseModel):
    payment_mode: str = "cash"
    additional_charges: float = 0
    discount: float = 0
    deposit_refunded: float = 0


@router.post("/{checkin_id}/checkout")
@router.put("/{checkin_id}/checkout")
def process_checkout(
    checkin_id: int,
    body: Optional[CheckoutRequest] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if body is None:
        body = CheckoutRequest()

    checkin = db.query(Checkin).filter(Checkin.checkin_id == checkin_id).with_for_update().first()
    if not checkin:
        raise HTTPException(status_code=404, detail="Check-in not found")
    if checkin.status != CheckinStatus.active:
        raise HTTPException(status_code=400, detail="Check-in is not active")

    room = db.query(Room).filter(Room.room_id == checkin.room_id).first()
    customer = db.query(Customer).filter(Customer.customer_id == checkin.customer_id).first()

    checkout_time = datetime.utcnow()
    nights = max(1, (checkout_time.date() - checkin.checkin_datetime.date()).days)

    # GST calculation
    gst_enabled = get_setting(db, "gst_enabled", "false").lower() == "true"
    gst_rate = float(get_setting(db, "gst_rate", "12"))
    gst_threshold = float(get_setting(db, "gst_threshold", "1000"))

    room_charges = nights * float(checkin.tariff_per_night)
    additional = body.additional_charges or 0
    discount = body.discount or 0
    subtotal = room_charges + additional - discount
    gst_amount = 0.0
    if gst_enabled and float(checkin.tariff_per_night) > gst_threshold:
        gst_amount = round(subtotal * gst_rate / 100, 2)
    total_amount = round(subtotal + gst_amount, 2)

    date_str = checkout_time.strftime("%Y%m%d")
    invoice_count = db.query(Invoice).count() + 1
    invoice_number = f"INV-{date_str}-{invoice_count:04d}"

    invoice = Invoice(
        invoice_number=invoice_number,
        checkin_id=checkin_id,
        customer_id=customer.customer_id,
        room_id=room.room_id,
        checkin_datetime=checkin.checkin_datetime,
        checkout_datetime=checkout_time,
        nights=nights,
        tariff_per_night=checkin.tariff_per_night,
        room_charges=room_charges,
        deposit_paid=checkin.deposit_amount,
        deposit_refunded=body.deposit_refunded,
        additional_charges=additional,
        discount=discount,
        gst_amount=gst_amount,
        total_amount=total_amount,
        payment_mode=body.payment_mode,
    )
    db.add(invoice)

    checkin.status = CheckinStatus.checked_out
    checkin.actual_checkout = checkout_time
    checkin.total_nights = nights
    checkin.total_amount = total_amount
    checkin.additional_charges = additional
    checkin.discount_amount = discount
    checkin.gst_amount = gst_amount
    checkin.payment_mode = body.payment_mode
    checkin.checked_out_by = current_user.user_id

    room.status = RoomStatus.available
    db.commit()
    db.refresh(invoice)

    try:
        trigger_checkout_alerts(db, checkin, invoice, customer, room)
    except Exception:
        pass

    return {
        "id": checkin_id,
        "checkin_id": checkin_id,
        "invoice_id": invoice.invoice_id,
        "invoice_number": invoice_number,
        "nights": nights,
        "room_charges": room_charges,
        "additional_charges": additional,
        "gst_amount": gst_amount,
        "discount": discount,
        "total_amount": total_amount,
        "deposit_paid": float(checkin.deposit_amount),
        "deposit_refunded": body.deposit_refunded,
        "message": "Checkout successful",
    }


@router.get("/room/{room_id}/active")
def get_active_checkin_for_room(room_id: int, db: Session = Depends(get_db),
                                current_user=Depends(get_current_user)):
    checkin = db.query(Checkin).filter(
        Checkin.room_id == room_id,
        Checkin.status == CheckinStatus.active
    ).first()
    if not checkin:
        raise HTTPException(status_code=404, detail="No active check-in for this room")
    return checkin_to_dict(checkin)


@router.get("/{checkin_id}")
def get_checkin(checkin_id: int, db: Session = Depends(get_db),
                current_user=Depends(get_current_user)):
    checkin = db.query(Checkin).filter(Checkin.checkin_id == checkin_id).first()
    if not checkin:
        raise HTTPException(status_code=404, detail="Check-in not found")
    return checkin_to_dict(checkin)


@router.get("/{checkin_id}/invoice/pdf")
def get_invoice_pdf(checkin_id: int, db: Session = Depends(get_db),
                    current_user=Depends(get_current_user)):
    invoice = db.query(Invoice).filter(Invoice.checkin_id == checkin_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    checkin = db.query(Checkin).filter(Checkin.checkin_id == checkin_id).first()
    customer = checkin.customer if checkin else None
    room = checkin.room if checkin else None

    hotel_name = get_setting(db, "hotel_name", "Udumula's Grand")
    hotel_address = get_setting(db, "hotel_address", "")
    hotel_phone = get_setting(db, "hotel_phone", "")
    gstin = get_setting(db, "gst_number", get_setting(db, "gstin", ""))

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=20*mm, leftMargin=20*mm,
                                topMargin=20*mm, bottomMargin=20*mm)
        styles = getSampleStyleSheet()
        story = []

        story.append(Paragraph(hotel_name, ParagraphStyle(
            "title", fontSize=20, fontName="Helvetica-Bold",
            textColor=colors.HexColor("#1B2A4A"))))
        if hotel_address:
            story.append(Paragraph(hotel_address, styles["Normal"]))
        if hotel_phone:
            story.append(Paragraph(f"Tel: {hotel_phone}", styles["Normal"]))
        if gstin:
            story.append(Paragraph(f"GSTIN: {gstin}", styles["Normal"]))
        story.append(Spacer(1, 8*mm))

        story.append(Paragraph("<b>TAX INVOICE</b>", ParagraphStyle("h2", fontSize=14, fontName="Helvetica-Bold")))
        story.append(Paragraph(f"Invoice No: {invoice.invoice_number}", styles["Normal"]))
        story.append(Paragraph(f"Date: {invoice.checkout_datetime.strftime('%d %b %Y') if invoice.checkout_datetime else 'N/A'}", styles["Normal"]))
        story.append(Spacer(1, 5*mm))

        story.append(Paragraph("<b>Guest Details</b>", styles["Heading2"]))
        if customer:
            story.append(Paragraph(f"Name: {customer.first_name} {customer.last_name}", styles["Normal"]))
            story.append(Paragraph(f"Phone: {customer.phone}", styles["Normal"]))
            if customer.email:
                story.append(Paragraph(f"Email: {customer.email}", styles["Normal"]))
        story.append(Spacer(1, 5*mm))

        data = [
            ["Description", "Details", "Amount (₹)"],
            ["Room No.", room.room_number if room else "N/A", ""],
            ["Room Type", str(room.room_type.value).replace("_", " ").title() if room else "", ""],
            ["Check-in", invoice.checkin_datetime.strftime("%d %b %Y %H:%M") if invoice.checkin_datetime else "-", ""],
            ["Check-out", invoice.checkout_datetime.strftime("%d %b %Y %H:%M") if invoice.checkout_datetime else "-", ""],
            ["Nights", str(invoice.nights), ""],
            ["Tariff per night", f"₹{invoice.tariff_per_night:,.0f}", ""],
            ["Room Charges", "", f"₹{float(invoice.room_charges):,.2f}"],
        ]
        if invoice.additional_charges and float(invoice.additional_charges) > 0:
            data.append(["Additional Charges", "", f"₹{float(invoice.additional_charges):,.2f}"])
        if invoice.discount and float(invoice.discount) > 0:
            data.append(["Discount", "", f"-₹{float(invoice.discount):,.2f}"])
        if invoice.gst_amount and float(invoice.gst_amount) > 0:
            data.append(["GST", "", f"₹{float(invoice.gst_amount):,.2f}"])
        data.append(["TOTAL AMOUNT", "", f"₹{float(invoice.total_amount):,.2f}"])
        data.append(["Deposit Paid", "", f"₹{float(invoice.deposit_paid):,.2f}"])
        data.append(["Balance Due", "", f"₹{max(0, float(invoice.total_amount) - float(invoice.deposit_paid)):,.2f}"])

        tbl = Table(data, colWidths=[90*mm, 60*mm, 40*mm])
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B2A4A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, -3), (-1, -1), "Helvetica-Bold"),
            ("BACKGROUND", (0, -3), (-1, -1), colors.HexColor("#FFF9E6")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 6),
            ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ]))
        story.append(tbl)
        story.append(Spacer(1, 10*mm))
        story.append(Paragraph(
            "Thank you for staying with us. We look forward to welcoming you again!",
            ParagraphStyle("footer", fontSize=10, textColor=colors.grey)))

        doc.build(story)
        buf.seek(0)
        return StreamingResponse(
            buf, media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={invoice.invoice_number}.pdf"}
        )
    except ImportError:
        raise HTTPException(status_code=500, detail="reportlab not installed. Run: pip install reportlab")
