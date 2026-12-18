from datetime import date, datetime
from decimal import Decimal
from flask import Blueprint, jsonify, request, session
from app import db
from app.auth import login_required, role_required
from app.models import Division, Evaluation, Period, Program, Recommendation, User
from app.services.intelligence import analyze_program_evaluation
import csv
import io
from decimal import Decimal
from flask import Response, jsonify, request
from app.services.intelligence import analyze_program_evaluation, run_intelligence_engine

crud_bp = Blueprint("orbit_crud", __name__, url_prefix="/api")


def _parse_date(val):
    if not val:
        return None
    return date.fromisoformat(val)


# ---------- #2 PERIOD MANAGEMENT ----------
@crud_bp.get("/periods")
@login_required
def list_periods():
    periods = Period.query.order_by(Period.id.desc()).all()
    return jsonify([
        {
            "id": p.id,
            "nama_periode": p.nama_periode,
            "tahun_mulai": p.tahun_mulai,
            "tahun_selesai": p.tahun_selesai,
            "is_active": p.is_active,
        }
        for p in periods
    ])


@crud_bp.post("/periods")
@role_required("super_admin", "ketua", "sekre")
def create_period():
    data = request.get_json(force=True)
    p = Period(
        nama_periode=data["nama_periode"].strip(),
        tahun_mulai=int(data["tahun_mulai"]),
        tahun_selesai=int(data["tahun_selesai"]),
        is_active=bool(data.get("is_active", False)),
    )
    if p.is_active:
        Period.query.update({"is_active": False})
    db.session.add(p)
    db.session.commit()
    return jsonify({"id": p.id, "nama_periode": p.nama_periode, "is_active": p.is_active}), 201


@crud_bp.put("/periods/<int:period_id>")
@role_required("super_admin", "ketua", "sekre")
def update_period(period_id):
    p = Period.query.get_or_404(period_id)
    data = request.get_json(force=True)
    p.nama_periode = data.get("nama_periode", p.nama_periode)
    p.tahun_mulai = int(data.get("tahun_mulai", p.tahun_mulai))
    p.tahun_selesai = int(data.get("tahun_selesai", p.tahun_selesai))
    db.session.commit()
    return jsonify({"id": p.id, "nama_periode": p.nama_periode, "is_active": p.is_active})


@crud_bp.post("/periods/<int:period_id>/activate")
@role_required("super_admin", "ketua", "sekre")
def activate_period(period_id):
    p = Period.query.get_or_404(period_id)
    Period.query.update({"is_active": False})
    p.is_active = True
    db.session.commit()
    return jsonify({"message": "Periode aktif diperbarui", "active_period_id": p.id})


@crud_bp.delete("/periods/<int:period_id>")
@role_required("super_admin", "ketua", "sekre")
def delete_period(period_id):
    p = Period.query.get_or_404(period_id)
    db.session.delete(p)
    db.session.commit()
    return jsonify({"deleted_id": period_id})


# ---------- #3 DIVISION & MEMBER MANAGEMENT ----------
@crud_bp.get("/divisions")
@login_required
def list_divisions():
    divisions = Division.query.order_by(Division.id.asc()).all()
    return jsonify([
        {
            "id": d.id,
            "nama_divisi": d.nama_divisi,
            "deskripsi": d.deskripsi,
            "member_count": len(d.members),
        }
        for d in divisions
    ])


@crud_bp.post("/divisions")
@role_required("super_admin", "ketua", "sekre")
def create_division():
    data = request.get_json(force=True)
    d = Division(
        nama_divisi=data["nama_divisi"].strip(),
        deskripsi=data.get("deskripsi"),
    )
    db.session.add(d)
    db.session.commit()
    return jsonify({"id": d.id, "nama_divisi": d.nama_divisi}), 201


@crud_bp.put("/divisions/<int:division_id>")
@role_required("super_admin", "ketua", "sekre")
def update_division(division_id):
    d = Division.query.get_or_404(division_id)
    data = request.get_json(force=True)
    d.nama_divisi = data.get("nama_divisi", d.nama_divisi)
    d.deskripsi = data.get("deskripsi", d.deskripsi)
    db.session.commit()
    return jsonify({"id": d.id, "nama_divisi": d.nama_divisi, "deskripsi": d.deskripsi})


@crud_bp.delete("/divisions/<int:division_id>")
@role_required("super_admin", "ketua", "sekre")
def delete_division(division_id):
    d = Division.query.get_or_404(division_id)
    db.session.delete(d)
    db.session.commit()
    return jsonify({"deleted_id": division_id})


@crud_bp.get("/users")
@login_required
def list_users():
    users = User.query.order_by(User.id.asc()).all()
    return jsonify([
        {
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "role": u.role,
            "division_id": u.division_id,
            "is_active": u.is_active,
        }
        for u in users
    ])


@crud_bp.patch("/users/<int:user_id>/division")
@role_required("super_admin", "ketua", "sekre")
def assign_user_division(user_id):
    u = User.query.get_or_404(user_id)
    data = request.get_json(force=True)
    u.division_id = data.get("division_id")
    if "is_active" in data:
        u.is_active = bool(data["is_active"])
    db.session.commit()
    return jsonify({"id": u.id, "username": u.username, "division_id": u.division_id, "is_active": u.is_active})


# ---------- #4 PROGRAM MANAGEMENT & #5 APPROVAL SYSTEM ----------
@crud_bp.get("/programs/<int:program_id>")
@login_required
def get_program_detail(program_id):
    p = Program.query.get_or_404(program_id)
    latest_eval = (
        Evaluation.query.filter_by(program_id=p.id)
        .order_by(Evaluation.id.desc())
        .first()
    )
    recs = (
        Recommendation.query.filter_by(program_id=p.id)
        .order_by(Recommendation.id.desc())
        .all()
    )
    return jsonify({
        "id": p.id,
        "period_id": p.period_id,
        "division_id": p.division_id,
        "nama_program": p.nama_program,
        "deskripsi": p.deskripsi,
        "target_peserta": p.target_peserta,
        "anggaran_rencana": str(p.anggaran_rencana),
        "tanggal_mulai": p.tanggal_mulai.isoformat() if p.tanggal_mulai else None,
        "tanggal_selesai": p.tanggal_selesai.isoformat() if p.tanggal_selesai else None,
        "status": p.status,
        "approval_status": p.approval_status,
        "rejection_note": p.rejection_note,
        "latest_evaluation": (
            {
                "id": latest_eval.id,
                "realisasi_capaian": latest_eval.realisasi_capaian,
                "realisasi_anggaran": str(latest_eval.realisasi_anggaran),
                "kendala": latest_eval.kendala,
                "hasil_kegiatan": latest_eval.hasil_kegiatan,
            }
            if latest_eval
            else None
        ),
        "recommendations": [
            {
                "id": r.id,
                "category": r.category,
                "priority": r.priority,
                "summary": r.summary,
            }
            for r in recs
        ],
    })


@crud_bp.post("/programs")
@role_required("super_admin", "ketua", "sekre")
def create_program():
    data = request.get_json(force=True)
    prog = Program(
        period_id=int(data["period_id"]),
        division_id=int(data["division_id"]),
        nama_program=data["nama_program"].strip(),
        deskripsi=data.get("deskripsi"),
        target_peserta=int(data.get("target_peserta", 0)),
        anggaran_rencana=Decimal(str(data.get("anggaran_rencana", 0))),
        tanggal_mulai=_parse_date(data.get("tanggal_mulai")),
        tanggal_selesai=_parse_date(data.get("tanggal_selesai")),
        status=data.get("status", "Planned"),
        approval_status="Draft",
    )
    db.session.add(prog)
    db.session.commit()
    return jsonify({"id": prog.id, "nama_program": prog.nama_program, "approval_status": prog.approval_status}), 201


@crud_bp.put("/programs/<int:program_id>")
@role_required("super_admin", "ketua", "sekre")
def update_program(program_id):
    prog = Program.query.get_or_404(program_id)
    data = request.get_json(force=True)
    for field in ("nama_program", "deskripsi", "status"):
        if field in data:
            setattr(prog, field, data[field])
    if "target_peserta" in data:
        prog.target_peserta = int(data["target_peserta"])
    if "anggaran_rencana" in data:
        prog.anggaran_rencana = Decimal(str(data["anggaran_rencana"]))
    if "tanggal_mulai" in data:
        prog.tanggal_mulai = _parse_date(data["tanggal_mulai"])
    if "tanggal_selesai" in data:
        prog.tanggal_selesai = _parse_date(data["tanggal_selesai"])
    db.session.commit()
    return jsonify({"id": prog.id, "nama_program": prog.nama_program, "status": prog.status})


@crud_bp.delete("/programs/<int:program_id>")
@role_required("super_admin", "ketua", "sekre")
def delete_program(program_id):
    prog = Program.query.get_or_404(program_id)
    db.session.delete(prog)
    db.session.commit()
    return jsonify({"deleted_id": program_id})


@crud_bp.post("/programs/<int:program_id>/submit")
@role_required("super_admin", "ketua", "sekre")
def submit_program(program_id):
    prog = Program.query.get_or_404(program_id)
    prog.approval_status = "Pending"
    prog.rejection_note = None
    db.session.commit()
    return jsonify({"id": prog.id, "approval_status": prog.approval_status})


@crud_bp.post("/programs/<int:program_id>/approve")
@role_required("super_admin", "ketua", "sekre")
def approve_program(program_id):
    prog = Program.query.get_or_404(program_id)
    prog.approval_status = "Approved"
    prog.approved_by = session.get("user_id")
    prog.approved_at = datetime.utcnow()
    prog.rejection_note = None
    db.session.commit()
    return jsonify({"id": prog.id, "approval_status": prog.approval_status})


@crud_bp.post("/programs/<int:program_id>/reject")
@role_required("super_admin", "ketua", "sekre")
def reject_program(program_id):
    prog = Program.query.get_or_404(program_id)
    data = request.get_json(force=True)
    prog.approval_status = "Rejected"
    prog.approved_by = session.get("user_id")
    prog.approved_at = datetime.utcnow()
    prog.rejection_note = (data.get("rejection_note") or "").strip() or "Perlu revisi"
    db.session.commit()
    return jsonify({"id": prog.id, "approval_status": prog.approval_status, "rejection_note": prog.rejection_note})


# ---------- #6 EVALUATION, #7 INTELLIGENCE & #8 RECOMMENDATION ----------
@crud_bp.get("/evaluations")
@login_required
def list_evaluations():
    evals = Evaluation.query.order_by(Evaluation.id.desc()).all()
    return jsonify([
        {
            "id": e.id,
            "program_id": e.program_id,
            "realisasi_capaian": e.realisasi_capaian,
            "realisasi_anggaran": str(e.realisasi_anggaran),
            "tanggal_terlaksana": e.tanggal_terlaksana.isoformat() if e.tanggal_terlaksana else None,
            "kendala": e.kendala,
            "hasil_kegiatan": e.hasil_kegiatan,
        }
        for e in evals
    ])


@crud_bp.post("/evaluations")
@role_required("super_admin", "ketua", "sekre")
def create_evaluation():
    data = request.get_json(force=True)
    prog = Program.query.get_or_404(int(data["program_id"]))

    ev = Evaluation(
        program_id=prog.id,
        realisasi_capaian=int(data.get("realisasi_capaian", 0)),
        realisasi_anggaran=Decimal(str(data.get("realisasi_anggaran", 0))),
        tanggal_terlaksana=_parse_date(data.get("tanggal_terlaksana")),
        kendala=data.get("kendala"),
        hasil_kegiatan=data.get("hasil_kegiatan"),
    )
    db.session.add(ev)
    db.session.add(ev)
    db.session.flush()

    history_rows = (
        db.session.query(Program, Evaluation)
        .join(Evaluation, Evaluation.program_id == Program.id)
        .filter(Program.nama_program == prog.nama_program, Program.id != prog.id)
        .all()
    )
    analysis = analyze_program_evaluation(prog, ev, history_evaluations=history_rows)
    Recommendation.query.filter_by(program_id=prog.id).delete()
    for item in analysis["recommendations"]:
        db.session.add(
            Recommendation(
                program_id=prog.id,
                category=item["category"],
                priority=item["priority"],
                summary=item["summary"],
            )
        )

    db.session.commit()
    return jsonify({"evaluation_id": ev.id, "intelligence": analysis}), 201


@crud_bp.delete("/evaluations/<int:evaluation_id>")
@role_required("super_admin", "ketua", "sekre")
def delete_evaluation(evaluation_id):
    ev = Evaluation.query.get_or_404(evaluation_id)
    db.session.delete(ev)
    db.session.commit()
    return jsonify({"deleted_id": evaluation_id})


@crud_bp.get("/programs/<int:program_id>/intelligence")
@login_required
def get_program_intelligence(program_id):
    prog = Program.query.get_or_404(program_id)
    ev = Evaluation.query.filter_by(program_id=prog.id).order_by(Evaluation.id.desc()).first()
    if not ev:
        return jsonify({"error": "Belum ada evaluasi untuk program ini"}), 404
    return jsonify(analyze_program_evaluation(prog, ev))


@crud_bp.get("/recommendations")
@login_required
def list_recommendations():
    period_id = request.args.get("period_id", type=int)
    recs = _recommendations_query(period_id).all()
    return jsonify([
        {
            "id": r.id,
            "program_id": r.program_id,
            "nama_program": r.program.nama_program if r.program else None,
            "category": r.category,
            "priority": r.priority,
            "summary": r.summary,
        }
        for r in recs
    ])


def _recommendations_query(period_id=None):
    query = (
        Recommendation.query
        .join(Program, Recommendation.program_id == Program.id)
        .join(Evaluation, Evaluation.program_id == Program.id)
    )
    if period_id:
        query = query.filter(Program.period_id == period_id)
    return query.distinct().order_by(Recommendation.id.desc())


# ---------- #9 DASHBOARD SUMMARY (1 DASHBOARD) ----------
@crud_bp.get("/dashboard")
@login_required
def dashboard_summary():
    period_id = request.args.get("period_id", type=int)
    active_period = Period.query.get(period_id) if period_id else Period.query.filter_by(is_active=True).first()

    query = Program.query
    if active_period:
        query = query.filter_by(period_id=active_period.id)
    programs = query.all()

    total_budget_plan = sum((Decimal(p.anggaran_rencana or 0) for p in programs), Decimal("0"))
    program_ids = [p.id for p in programs]
    evals = Evaluation.query.filter(Evaluation.program_id.in_(program_ids)).all() if program_ids else []
    total_budget_actual = sum((Decimal(e.realisasi_anggaran or 0) for e in evals), Decimal("0"))

    return jsonify({
        "period": active_period.nama_periode if active_period else None,
        "total_programs": len(programs),
        "approval_counts": {
            "Draft": sum(1 for p in programs if p.approval_status == "Draft"),
            "Pending": sum(1 for p in programs if p.approval_status == "Pending"),
            "Approved": sum(1 for p in programs if p.approval_status == "Approved"),
            "Rejected": sum(1 for p in programs if p.approval_status == "Rejected"),
        },
        "total_budget_plan": str(total_budget_plan),
        "total_budget_actual": str(total_budget_actual),
        "recommendations_count": (
            Recommendation.query.filter(Recommendation.program_id.in_(program_ids)).count()
            if program_ids
            else 0
        ),
    })

@crud_bp.get("/intelligence/summary")
@login_required
def intelligence_summary():
    period_id = request.args.get("period_id")
    target_th = float(request.args.get("target_threshold", 70))
    budget_th = float(request.args.get("budget_threshold", 100))

    q = (
        db.session.query(Program, Evaluation, Period, Division)
        .join(Evaluation, Evaluation.program_id == Program.id)
        .join(Period, Period.id == Program.period_id)
        .join(Division, Division.id == Program.division_id)
    )
    if period_id and period_id != "all":
        q = q.filter(Program.period_id == int(period_id))

    rows = [
        {
            "program": p,
            "evaluation": ev,
            "period_name": per.nama_periode,
            "division_name": div.nama_divisi,
        }
        for p, ev, per, div in q.all()
    ]

    return jsonify(
        run_intelligence_engine(
            rows,
            target_threshold_pct=target_th,
            budget_threshold_pct=budget_th,
        )
    )


@crud_bp.get("/recommendations/export.csv")
@login_required
def export_recommendations_csv():
    period_id = request.args.get("period_id", type=int)
    recs = _recommendations_query(period_id).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "program_id", "category", "priority", "summary"])
    for r in recs:
        writer.writerow([r.id, r.program_id, r.category, r.priority, r.summary])

    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=orbit_recommendations.csv"},
    )

@crud_bp.post("/evaluations/<int:eval_id>/generate-recommendation")
@role_required("super_admin", "ketua", "sekre")
def generate_evaluation_recommendation(eval_id):
    ev = Evaluation.query.get_or_404(eval_id)
    prog = Program.query.get_or_404(ev.program_id)

    history_rows = (
        db.session.query(Program, Evaluation)
        .join(Evaluation, Evaluation.program_id == Program.id)
        .filter(Program.nama_program == prog.nama_program, Program.id != prog.id)
        .all()
    )
    analysis = analyze_program_evaluation(prog, ev, history_evaluations=history_rows)

    Recommendation.query.filter_by(program_id=prog.id).delete()
    created = []
    for item in analysis["recommendations"]:
        rec = Recommendation(
            program_id=prog.id,
            category=item["category"],
            priority=item["priority"],
            summary=f"[{item.get('rule_code', 'EVAL')}] {item['trigger']} — {item['summary']}",
        )
        db.session.add(rec)
        db.session.flush()
        created.append({
            "id": rec.id,
            "program_id": rec.program_id,
            "category": rec.category,
            "priority": rec.priority,
            "summary": rec.summary,
        })

    db.session.commit()
    return jsonify({
        "evaluation_id": ev.id,
        "program_id": prog.id,
        "intelligence": analysis,
        "recommendations": created,
    }), 200