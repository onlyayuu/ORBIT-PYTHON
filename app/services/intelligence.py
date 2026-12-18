from collections import Counter
from decimal import Decimal


def _to_decimal(val):
    return Decimal(str(val or 0))


def analyze_program_evaluation(
    program,
    evaluation,
    history_evaluations=None,
    target_threshold_pct=70.0,
    budget_threshold_pct=100.0,
):
    """
    Mesin analisis berbasis evaluasi proker (bukan chatbot).
    Menggabungkan metrik evaluasi saat ini + catatan kendala + riwayat arsip proker yang sama.
    """
    history_evaluations = history_evaluations or []

    target = int(program.target_peserta or 0)
    realisasi = int(evaluation.realisasi_capaian or 0)
    rencana_anggaran = _to_decimal(program.anggaran_rencana)
    realisasi_anggaran = _to_decimal(evaluation.realisasi_anggaran)

    capaian_pct = round((realisasi / target) * 100, 2) if target > 0 else 0.0
    budget_variance = rencana_anggaran - realisasi_anggaran
    budget_usage_pct = (
        round(float((realisasi_anggaran / rencana_anggaran) * 100), 2)
        if rencana_anggaran > 0
        else 0.0
    )

    over_budget = rencana_anggaran > 0 and budget_usage_pct > float(budget_threshold_pct)
    under_delivery = target > 0 and capaian_pct < float(target_threshold_pct)

    # Deteksi pola berulang dari riwayat evaluasi periode sebelumnya
    recurring_under = False
    recurring_over = False
    for past_prog, past_ev in history_evaluations:
        past_target = int(past_prog.target_peserta or 0)
        past_plan = _to_decimal(past_prog.anggaran_rencana)
        past_real = _to_decimal(past_ev.realisasi_anggaran)
        if past_target > 0 and (int(past_ev.realisasi_capaian or 0) / past_target) * 100 < float(target_threshold_pct):
            recurring_under = True
        if past_plan > 0 and (float(past_real / past_plan) * 100) > float(budget_threshold_pct):
            recurring_over = True

    score = 100
    if target > 0:
        if capaian_pct < 50:
            score -= 35
        elif capaian_pct < float(target_threshold_pct):
            score -= 20
        elif capaian_pct < 85:
            score -= 8
    if rencana_anggaran > 0:
        if budget_usage_pct > 120:
            score -= 35
        elif over_budget:
            score -= 20
        elif budget_usage_pct > 95:
            score -= 5
    score = max(0, min(100, score))

    if over_budget and under_delivery:
        health_status = "CRITICAL"
    elif over_budget or under_delivery or score < 75:
        health_status = "WARNING"
    else:
        health_status = "HEALTHY"

    kendala_text = (evaluation.kendala or "").strip()
    kendala_lower = kendala_text.lower()

    recommendations = []

    if under_delivery:
        priority = "Critical" if recurring_under else "High"
        note = " (pola berulang di arsip)" if recurring_under else ""
        recommendations.append({
            "rule_code": "R-01",
            "category": "TARGET_REVISI",
            "priority": priority,
            "trigger": f"Capaian {capaian_pct}% < ambang {target_threshold_pct}%",
            "summary": (
                f"Kalibrasi target peserta{note} dan mulai publikasi H-21 sebelum eksekusi."
            ),
        })

    if over_budget:
        priority = "Critical" if recurring_over else "High"
        note = " (over-budget berulang di arsip)" if recurring_over else ""
        recommendations.append({
            "rule_code": "R-03",
            "category": "ANGGARAN",
            "priority": priority,
            "trigger": f"Serapan {budget_usage_pct}% > ambang {budget_threshold_pct}%",
            "summary": (
                f"Kunci batas RAB per pos & audit vendor{note}; "
                f"siapkan pos kontingensi 10%."
            ),
        })

    if any(k in kendala_lower for k in ("mepet", "telat", "jadwal", "mundur", "bentrok", "h-")):
        recommendations.append({
            "rule_code": "R-02",
            "category": "TIMELINE",
            "priority": "Medium",
            "trigger": f"Kendala jadwal/publikasi: {kendala_text}",
            "summary": "Sinkronkan jadwal dengan kalender akademik/UTS dan majukan checkpoint.",
        })

    if not recommendations:
        recommendations.append({
            "rule_code": "BASELINE",
            "category": "PERTAHANKAN",
            "priority": "Low",
            "trigger": f"Capaian {capaian_pct}% & anggaran {budget_usage_pct}%",
            "summary": "Pertahankan skema pelaksanaan dan jadikan acuan arsip periode berikutnya.",
        })

    suggested_target = (
        max(10, int(round(realisasi * 1.1))) if (under_delivery and realisasi > 0) else (target or 10)
    )
    if over_budget and realisasi_anggaran > 0:
        suggested_budget = int((realisasi_anggaran * Decimal("1.05")).quantize(Decimal("1")))
    else:
        suggested_budget = int(rencana_anggaran)

    return {
        "program_id": program.id,
        "evaluation_id": evaluation.id,
        "health_score": score,
        "health_status": health_status,
        "capaian_pct": capaian_pct,
        "budget_usage_pct": budget_usage_pct,
        "budget_variance": str(budget_variance),
        "over_budget": over_budget,
        "under_delivery": under_delivery,
        "recurring_pattern": {
            "under_delivery": recurring_under,
            "over_budget": recurring_over,
        },
        "recommendations": recommendations,
        "next_period_draft": {
            "nama_program": program.nama_program,
            "division_id": program.division_id,
            "target_peserta": suggested_target,
            "anggaran_rencana": suggested_budget,
            "basis_catatan": kendala_text or "Evaluasi periode sebelumnya",
        },
    }


def run_intelligence_engine(
    records,
    target_threshold_pct=70.0,
    budget_threshold_pct=100.0,
):
    """
    Menjalankan 4 aturan deteksi pola (R-01 s.d. R-04) atas kumpulan (Program, Evaluation, Period, Division).
    """
    keywords = ("publikasi", "promosi", "bentrok", "telat", "mepet", "vendor", "konsumsi")
    keyword_counts = Counter()

    r01_items = []
    r02_items = []
    r03_items = []
    per_program_bars = []
    period_stats = {}

    for row in records:
        prog = row["program"]
        ev = row["evaluation"]
        period_name = row.get("period_name") or "-"
        div_name = row.get("division_name") or "-"

        target = int(prog.target_peserta or 0)
        realisasi = int(ev.realisasi_capaian or 0)
        plan_b = _to_decimal(prog.anggaran_rencana)
        real_b = _to_decimal(ev.realisasi_anggaran)

        capaian_pct = round((realisasi / target) * 100, 1) if target > 0 else 0.0
        usage_pct = round(float((real_b / plan_b) * 100), 1) if plan_b > 0 else 0.0
        kendala = (ev.kendala or "").strip()
        kendala_l = kendala.lower()

        is_under = target > 0 and capaian_pct < float(target_threshold_pct)
        is_over = plan_b > 0 and usage_pct > float(budget_threshold_pct)
        has_delay = any(k in kendala_l for k in ("mepet", "telat", "mundur", "bentrok", "h-"))

        per_program_bars.append({
            "program_id": prog.id,
            "nama_program": prog.nama_program,
            "period_name": period_name,
            "division_name": div_name,
            "capaian_pct": capaian_pct,
            "budget_usage_pct": usage_pct,
            "below_threshold": is_under,
            "over_budget": is_over,
        })

        if is_under:
            r01_items.append({
                "program_id": prog.id,
                "nama_program": prog.nama_program,
                "period_name": period_name,
                "division_name": div_name,
                "capaian_pct": capaian_pct,
            })

        if has_delay:
            r02_items.append({
                "program_id": prog.id,
                "nama_program": prog.nama_program,
                "period_name": period_name,
                "division_name": div_name,
                "kendala": kendala,
            })

        if is_over:
            r03_items.append({
                "program_id": prog.id,
                "nama_program": prog.nama_program,
                "period_name": period_name,
                "division_name": div_name,
                "budget_usage_pct": usage_pct,
            })

        for kw in keywords:
            if kw in kendala_l:
                keyword_counts[kw] += 1

        bucket = period_stats.setdefault(
            period_name,
            {"period": period_name, "count": 0, "sum_capaian": 0.0, "sum_usage": 0.0, "under_count": 0, "delay_count": 0},
        )
        bucket["count"] += 1
        bucket["sum_capaian"] += capaian_pct
        bucket["sum_usage"] += usage_pct
        if is_under:
            bucket["under_count"] += 1
        if has_delay:
            bucket["delay_count"] += 1

    period_summary = []
    for p_name, b in sorted(period_stats.items()):
        c = b["count"] or 1
        period_summary.append({
            "period": p_name,
            "evaluations_count": b["count"],
            "avg_capaian_pct": round(b["sum_capaian"] / c, 1),
            "avg_budget_usage_pct": round(b["sum_usage"] / c, 1),
            "under_threshold_count": b["under_count"],
            "delay_count": b["delay_count"],
        })

    r04_keywords = [
        {"keyword": kw, "count": cnt}
        for kw, cnt in keyword_counts.most_common()
        if cnt >= 2
    ]

    rules = [
        {
            "code": "R-01",
            "name": "Partisipasi Di Bawah Ambang",
            "priority": "Tinggi",
            "triggered": len(r01_items) > 0,
            "count": len(r01_items),
            "evidence": r01_items,
            "action": f"Mulai publikasi H-21 dan kalibrasi target peserta (< {target_threshold_pct}%).",
        },
        {
            "code": "R-02",
            "name": "Pola Keterlambatan Jadwal",
            "priority": "Sedang",
            "triggered": len(r02_items) > 0,
            "count": len(r02_items),
            "evidence": r02_items,
            "action": "Sinkronkan timeline dengan kalender akademik/UTS dan tetapkan checkpoint mingguan.",
        },
        {
            "code": "R-03",
            "name": "Pembengkakan Anggaran (Overbudget)",
            "priority": "Tinggi",
            "triggered": len(r03_items) > 0,
            "count": len(r03_items),
            "evidence": r03_items,
            "action": f"Kunci batas RAB per pos (> {budget_threshold_pct}%) dan audit vendor lebih awal.",
        },
        {
            "code": "R-04",
            "name": "Pola Teks Kendala Berulang",
            "priority": "Sedang",
            "triggered": len(r04_keywords) > 0,
            "count": len(r04_keywords),
            "evidence": r04_keywords,
            "action": "Standarkan SOP publikasi, koordinasi sponsor, dan cadangan jadwal.",
        },
    ]

    smart_recommendations = [
        {
            "code": "REC-01",
            "rule_code": "R-01",
            "priority": "Tinggi" if r01_items else "Rendah",
            "title": "Optimasi Rekrutmen & Publikasi Target Peserta",
            "action": "Sebarkan teaser H-21, pecah kanal per angkatan, dan sesuaikan target dengan kapasitas historis.",
            "evidence_count": len(r01_items),
        },
        {
            "code": "REC-02",
            "rule_code": "R-02",
            "priority": "Sedang" if r02_items else "Rendah",
            "title": "Disiplin Timeline & Mitigasi Bentrok Jadwal",
            "action": "Lock tanggal proposal 4 minggu sebelum hari-H dan cek bentrok UTS/UAS.",
            "evidence_count": len(r02_items),
        },
        {
            "code": "REC-03",
            "rule_code": "R-03",
            "priority": "Tinggi" if r03_items else "Rendah",
            "title": "Kontrol RAB & Kontingensi Anggaran",
            "action": "Terapkan batas persetujuan revisi anggaran dan siapkan pos kontingensi 10%.",
            "evidence_count": len(r03_items),
        },
        {
            "code": "REC-04",
            "rule_code": "R-04",
            "priority": "Sedang" if r04_keywords else "Rendah",
            "title": "SOP Evaluasi Berbasis Arsip Lintas Periode",
            "action": "Wajibkan lampiran kendala terstruktur di tiap penutupan proker sebagai bahan draft tahun depan.",
            "evidence_count": len(r04_keywords),
        },
    ]

    return {
        "thresholds": {
            "target_threshold_pct": float(target_threshold_pct),
            "budget_threshold_pct": float(budget_threshold_pct),
        },
        "bars": per_program_bars,
        "period_summary": period_summary,
        "rules": rules,
        "smart_recommendations": smart_recommendations,
    }