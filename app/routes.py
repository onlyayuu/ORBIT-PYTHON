from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from app.auth import login_required
from app.models import Program, User

web_bp = Blueprint("orbit_web", __name__)
bp = Blueprint("orbit", __name__, url_prefix="/api")


@web_bp.get("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("orbit_web.dashboard_page"))
    return redirect(url_for("orbit_web.login_page"))


@web_bp.get("/login")
def login_page():
    return render_template("login.html")


@web_bp.get("/dashboard")
def dashboard_page():
    if not session.get("user_id"):
        return redirect(url_for("orbit_web.login_page"))
    return render_template("dashboard.html")


@bp.app_errorhandler(401)
def unauthorized(_err):
    return jsonify({"error": "Silakan login terlebih dahulu"}), 401


@bp.app_errorhandler(403)
def forbidden(_err):
    return jsonify({"error": "Akses ditolak untuk role ini"}), 403


@bp.get("/health")
def health():
    return {"status": "ok", "service": "ORBIT"}


@bp.post("/auth/login")
def login():
    data = request.get_json(force=True)
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    user = User.query.filter_by(username=username, is_active=True).first()
    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({"error": "Username atau password salah"}), 401

    session["user_id"] = user.id
    session["role"] = user.role
    return jsonify({
        "message": "Login berhasil",
        "user": {"id": user.id, "username": user.username, "role": user.role},
    })


@bp.post("/auth/logout")
@login_required
def logout():
    session.clear()
    return jsonify({"message": "Logout berhasil"})


@bp.get("/auth/me")
@login_required
def me():
    user = User.query.get_or_404(session["user_id"])
    return jsonify({
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "division_id": user.division_id,
    })


@bp.get("/programs")
@login_required
def list_programs():
    programs = Program.query.order_by(Program.id.desc()).all()
    return jsonify([
        {
            "id": p.id,
            "period_id": p.period_id,
            "division_id": p.division_id,
            "nama_program": p.nama_program,
            "status": p.status,
            "approval_status": p.approval_status,
            "period": p.period.nama_periode if p.period else None,
            "division": p.division.nama_divisi if p.division else None,
            "target_peserta": p.target_peserta,
            "anggaran_rencana": str(p.anggaran_rencana),
            "evaluations_count": len(p.evaluations),
        }
        for p in programs
    ])