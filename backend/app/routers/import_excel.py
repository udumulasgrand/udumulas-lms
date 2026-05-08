from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
import io, re
from ..database import get_db
from ..models import Customer
from ..auth import get_current_user

router = APIRouter(prefix="/api/import", tags=["import"])

COLUMN_ALIASES = {
    "first_name": ["first name", "firstname", "fname", "given name", "first"],
    "last_name": ["last name", "lastname", "lname", "surname", "family name", "last"],
    "phone": ["phone", "mobile", "phone number", "contact", "cell", "mobile no"],
    "email": ["email", "email address", "e-mail", "mail"],
    "address": ["address", "full address", "residence", "addr"],
    "id_type": ["id type", "document type", "id proof type", "id_type"],
    "id_number": ["id number", "document number", "aadhar no", "dl no", "id_number"],
    "date_of_birth": ["dob", "date of birth", "birth date", "birthdate"],
    "gender": ["gender", "sex"],
    "nationality": ["nationality", "country"],
}


def fuzzy_match_column(header: str) -> Optional[str]:
    h = header.lower().strip()
    for field, aliases in COLUMN_ALIASES.items():
        if h in aliases or h == field:
            return field
    return None


@router.get("/template")
def download_template(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Generate and download a sample Excel template."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from fastapi import Response

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Customer Import Template"

    headers = [
        "First Name", "Last Name", "Phone", "Email", "Address",
        "ID Type", "ID Number", "Nationality", "Gender"
    ]
    
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1B2A4A")

    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill

    # Sample row
    ws.append(["John", "Doe", "9876543210", "john@example.com", "123 Street, City", 
               "aadhar", "123456789012", "Indian", "Male"])

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)

    return Response(
        content=stream.read(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=customer_import_template.xlsx"}
    )


@router.post("/preview")
async def preview_excel(file: UploadFile = File(...),
                        db: Session = Depends(get_db),
                        current_user=Depends(get_current_user)):
    """Preview first 5 rows and suggest column mapping."""
    ext = file.filename.split(".")[-1].lower()
    content = await file.read()

    try:
        import openpyxl
        if ext in ["xlsx", "xls"]:
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
        elif ext == "csv":
            import csv
            text = content.decode("utf-8-sig")
            reader = csv.reader(io.StringIO(text))
            rows = list(reader)
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format. Use .xlsx, .xls, or .csv")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not read file: {str(e)}")

    if not rows:
        raise HTTPException(status_code=400, detail="File is empty")

    headers = [str(h or "").strip() for h in rows[0]]
    preview_rows = [list(r) for r in rows[1:6]]

    # Auto-suggest mapping
    suggested_mapping = {}
    for idx, header in enumerate(headers):
        field = fuzzy_match_column(header)
        if field:
            suggested_mapping[field] = idx

    return {
        "headers": headers,
        "preview_rows": preview_rows,
        "suggested_mapping": suggested_mapping,
        "total_rows": len(rows) - 1,
    }


@router.post("/process")
async def process_import(
    file: UploadFile = File(...),
    mapping: str = "",  # JSON string of {field: column_index}
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    """Process and import customers from Excel/CSV."""
    import json
    ext = file.filename.split(".")[-1].lower()
    content = await file.read()

    try:
        if ext in ["xlsx", "xls"]:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
        elif ext == "csv":
            import csv
            text = content.decode("utf-8-sig")
            reader = csv.reader(io.StringIO(text))
            rows = list(reader)
        else:
            raise HTTPException(status_code=400, detail="Unsupported format")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Read error: {str(e)}")

    col_map = json.loads(mapping) if mapping else {}
    headers = [str(h or "").strip().lower() for h in rows[0]]

    # Auto-detect if no mapping provided
    if not col_map:
        for idx, header in enumerate(headers):
            field = fuzzy_match_column(header)
            if field:
                col_map[field] = idx

    imported = 0
    duplicates = 0
    errors = []

    for row_num, row in enumerate(rows[1:], 2):
        row = [str(v or "").strip() for v in row]

        def get_val(field):
            idx = col_map.get(field)
            if idx is not None and idx < len(row):
                return row[idx]
            return ""

        first_name = get_val("first_name")
        last_name = get_val("last_name")
        phone = get_val("phone")

        if not first_name or not last_name:
            errors.append({"row": row_num, "reason": "Missing required name fields", "data": row})
            continue

        if not phone:
            errors.append({"row": row_num, "reason": "Missing phone number", "data": row})
            continue

        # Clean phone
        phone = re.sub(r"\D", "", phone)[-10:]
        if len(phone) != 10:
            errors.append({"row": row_num, "reason": f"Invalid phone: {phone}", "data": row})
            continue

        # Check duplicate
        existing = db.query(Customer).filter(Customer.phone == phone).first()
        if existing:
            duplicates += 1
            continue

        # Get optional fields
        email = get_val("email") or None
        address = get_val("address") or None
        id_type = get_val("id_type") or "aadhar"
        id_number = get_val("id_number") or "000000000000"
        gender = get_val("gender") or None
        nationality = get_val("nationality") or "Indian"

        # Normalize id_type
        id_type_map = {
            "aadhar": "aadhar", "aadhaar": "aadhar",
            "driving license": "driving_license", "dl": "driving_license",
            "voter": "voter_id", "voter id": "voter_id",
            "passport": "passport", "pan": "pan", "pan card": "pan"
        }
        id_type = id_type_map.get(id_type.lower(), "aadhar")

        # Normalize gender: Male/M -> M, Female/F -> F, Other -> Other
        normalized_gender = None
        if gender:
            g = gender.strip().upper()
            if g.startswith("M"): normalized_gender = "M"
            elif g.startswith("F"): normalized_gender = "F"
            elif g.startswith("O"): normalized_gender = "Other"

        try:
            customer = Customer(
                first_name=first_name.title(),
                last_name=last_name.title(),
                phone=phone,
                email=email if email else None,
                address=address,
                id_type=id_type,
                id_number=id_number,
                nationality=nationality,
                gender=normalized_gender,
                imported_from_excel=True
            )
            db.add(customer)
            db.flush()
            imported += 1
        except Exception as e:
            errors.append({"row": row_num, "reason": str(e), "data": row})
            db.rollback()
            continue

    db.commit()

    return {
        "total_processed": len(rows) - 1,
        "imported": imported,
        "duplicates_skipped": duplicates,
        "errors": len(errors),
        "error_details": errors[:50],  # Limit error details
        "message": f"Import complete: {imported} imported, {duplicates} duplicates skipped, {len(errors)} errors"
    }
