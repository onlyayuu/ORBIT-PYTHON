from dotenv import load_dotenv
load_dotenv()

from decimal import Decimal
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import Division, Evaluation, Period, Program, Recommendation, User

app = create_app()

with app.app_context():
    db.create_all()

    # 1. Akun utama (1 dashboard, akses penuh)
    admin = User.query.filter_by(username="admin").first()
    if not admin:
        admin = User(
            username="admin",
            email="admin.hima@orbit.local",
            role="super_admin",
            password_hash=generate_password_hash("OrbitAdmin123!"),
            is_active=True,
        )
        db.session.add(admin)

    # 2. 5 Divisi HIMA
    divisions_spec = [
        ("PSDM", "Pengembangan sumber daya & kaderisasi"),
        ("RISTEK", "Riset, teknologi & pengembangan teknis"),
        ("KOMINFO", "Publikasi, media, desain & dokumentasi"),
        ("EKSTERNAL", "Relasi kemitraan, delegasi & jejaring"),
        ("KWU", "Kewirausahaan, sponsor & kemandirian dana"),
    ]
    divisions = {}
    for nama, desk in divisions_spec:
        d = Division.query.filter_by(nama_divisi=nama).first()
        if not d:
            d = Division(nama_divisi=nama, deskripsi=desk)
            db.session.add(d)
            db.session.flush()
        divisions[nama] = d

    # 3. 3 Periode (2026/2027 aktif sebagai arsip terbaru)
    periods_spec = [
        ("2024/2025", 2024, 2025, False),
        ("2025/2026", 2025, 2026, False),
        ("2026/2027", 2026, 2027, True),
    ]
    periods = {}
    for nama, mulai, selesai, aktif in periods_spec:
        p = Period.query.filter_by(nama_periode=nama).first()
        if not p:
            p = Period(
                nama_periode=nama,
                tahun_mulai=mulai,
                tahun_selesai=selesai,
                is_active=aktif,
            )
            db.session.add(p)
            db.session.flush()
        periods[nama] = p

    # 4. 13 Program Kerja (PRK-01 s.d. PRK-13) + evaluasi bervariasi
    # tuple: (periode, divisi, nama_program, target_peserta, anggaran_rencana,
    #          approval_status, status, realisasi_capaian_or_None, realisasi_anggaran_or_None, kendala_or_None)
    programs_spec = [
        # 2024/2025
        ("2024/2025", "PSDM", "PRK-01 Kaderisasi Dasar SI", 100, 2500000, "Approved", "Done", 92, 2350000, "Aman, kehadiran stabil"),
        ("2024/2025", "RISTEK", "PRK-02 Workshop Git & Python", 70, 1500000, "Approved", "Done", 68, 1450000, "Materi padat, berjalan baik"),
        ("2024/2025", "KOMINFO", "PRK-03 Dokumentasi & Brand Kit", 50, 1200000, "Approved", "Done", 31, 1550000, "Publikasi mepet & revisi vendor telat"),
        ("2024/2025", "EKSTERNAL", "PRK-04 Studi Banding Kampus", 60, 3500000, "Approved", "Done", 57, 3400000, "Koordinasi bus lancar"),
        # 2025/2026
        ("2025/2026", "RISTEK", "PRK-05 Bootcamp Web & Flask", 90, 2200000, "Approved", "Done", 52, 2150000, "Publikasi kurang & jadwal bentrok UTS"),
        ("2025/2026", "EKSTERNAL", "PRK-06 Seminar Nasional SI", 150, 4000000, "Approved", "Done", 96, 4300000, "Promosi terlambat, overbudget konsumsi"),
        ("2025/2026", "KWU", "PRK-07 Bazar Kewirausahaan", 80, 1800000, "Approved", "Done", 50, 2250000, "Promosi H-2 & bentrok acara kampus"),
        ("2025/2026", "PSDM", "PRK-08 Upgrading Pengurus", 65, 2000000, "Approved", "Done", 63, 1900000, "Sedikit molor di sesi diskusi"),
        ("2025/2026", "KOMINFO", "PRK-09 Arsip Media Tahunan", 60, 1400000, "Approved", "Done", 56, 1380000, "Rapi sesuai jadwal"),
        # 2026/2027 (aktif)
        ("2026/2027", "PSDM", "PRK-10 Onboarding Anggota", 85, 2400000, "Pending", "Planned", None, None, None),
        ("2026/2027", "RISTEK", "PRK-11 Klinik Basis Data & SQL", 75, 1600000, "Approved", "Done", 51, 1620000, "Publikasi terlambat di grup angkatan"),
        ("2026/2027", "KOMINFO", "PRK-12 Jurnal & Katalog Arsip", 60, 1300000, "Draft", "Planned", None, None, None),
        ("2026/2027", "KWU", "PRK-13 Kemitraan & Sponsor Kit", 40, 1500000, "Draft", "Planned", None, None, None),
    ]

    for p_name, d_name, title, target, plan, app_st, st, cap, real_b, kendala in programs_spec:
        period = periods[p_name]
        division = divisions[d_name]
        prog = Program.query.filter_by(period_id=period.id, nama_program=title).first()
        if not prog:
            prog = Program(
                period_id=period.id,
                division_id=division.id,
                nama_program=title,
                target_peserta=target,
                anggaran_rencana=Decimal(str(plan)),
                approval_status=app_st,
                status=st,
            )
            db.session.add(prog)
            db.session.flush()

            if cap is not None and real_b is not None:
                ev = Evaluation(
                    program_id=prog.id,
                    realisasi_capaian=cap,
                    realisasi_anggaran=Decimal(str(real_b)),
                    kendala=kendala,
                    hasil_kegiatan="Tercatat pada arsip periode",
                )
                db.session.add(ev)

                ratio = (cap / target) * 100 if target else 0
                if ratio < 70 or real_b > plan:
                    cat = "TARGET_REVISI" if ratio < 70 else "ANGGARAN"
                    db.session.add(
                        Recommendation(
                            program_id=prog.id,
                            category=cat,
                            priority="High",
                            summary=(
                                f"[{p_name}] {title}: capaian {ratio:.1f}%, "
                                f"realisasi RAB Rp {real_b:,} (rencana Rp {plan:,})."
                            ),
                        )
                    )

    db.session.commit()
    print("Seed ORBIT 3 periode, 5 divisi, dan 13 proker selesai.")