from datetime import datetime
from app import db

ProgramStatusEnum = db.Enum(
    "Planned",
    "Ongoing",
    "Done",
    name="program_status_enum",
)


class Period(db.Model):
    __tablename__ = "periods"

    id = db.Column(db.Integer, primary_key=True)
    nama_periode = db.Column(db.String(50), nullable=False)
    tahun_mulai = db.Column(db.Integer, nullable=False)
    tahun_selesai = db.Column(db.Integer, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    programs = db.relationship("Program", back_populates="period", cascade="all, delete-orphan")


class Division(db.Model):
    __tablename__ = "divisions"

    id = db.Column(db.Integer, primary_key=True)
    nama_divisi = db.Column(db.String(100), nullable=False)
    deskripsi = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    programs = db.relationship("Program", back_populates="division", cascade="all, delete-orphan")
    members = db.relationship("User", back_populates="division")


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    division_id = db.Column(db.Integer, db.ForeignKey("divisions.id", ondelete="SET NULL"), nullable=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="sekre")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    division = db.relationship("Division", back_populates="members")


class Program(db.Model):
    __tablename__ = "programs"

    id = db.Column(db.Integer, primary_key=True)
    period_id = db.Column(db.Integer, db.ForeignKey("periods.id", ondelete="CASCADE"), nullable=False)
    division_id = db.Column(db.Integer, db.ForeignKey("divisions.id", ondelete="CASCADE"), nullable=False)
    approved_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    nama_program = db.Column(db.String(150), nullable=False)
    deskripsi = db.Column(db.Text, nullable=True)
    target_peserta = db.Column(db.Integer, nullable=False, default=0)
    anggaran_rencana = db.Column(db.Numeric(15, 2), nullable=False, default=0)
    tanggal_mulai = db.Column(db.Date, nullable=True)
    tanggal_selesai = db.Column(db.Date, nullable=True)
    status = db.Column(ProgramStatusEnum, nullable=False, default="Planned")
    approval_status = db.Column(db.String(20), nullable=False, default="Draft")
    rejection_note = db.Column(db.Text, nullable=True)
    approved_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    period = db.relationship("Period", back_populates="programs")
    division = db.relationship("Division", back_populates="programs")
    approver = db.relationship("User", foreign_keys=[approved_by])
    evaluations = db.relationship("Evaluation", back_populates="program", cascade="all, delete-orphan")
    recommendations = db.relationship("Recommendation", back_populates="program", cascade="all, delete-orphan")


class Evaluation(db.Model):
    __tablename__ = "evaluations"

    id = db.Column(db.Integer, primary_key=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    realisasi_capaian = db.Column(db.Integer, nullable=False, default=0)
    realisasi_anggaran = db.Column(db.Numeric(15, 2), nullable=False, default=0)
    tanggal_terlaksana = db.Column(db.Date, nullable=True)
    kendala = db.Column(db.Text, nullable=True)
    hasil_kegiatan = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    program = db.relationship("Program", back_populates="evaluations")


class Recommendation(db.Model):
    __tablename__ = "recommendations"

    id = db.Column(db.Integer, primary_key=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    priority = db.Column(db.String(20), nullable=False, default="Medium")
    summary = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    program = db.relationship("Program", back_populates="recommendations")