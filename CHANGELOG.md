# Changelog

## 1.0.0 (2026-05-02)

- First public release
- Three rules: read on new session, write on "为我画像", report on "画像报告"
- Deduplication with semantic similarity audit (≥2/3 threshold)
- Frequency tracking: 首次 → 第N次 → 持续 → 消退
- Incremental state management via `.portrait_state.json`
- Session extraction and state management via `extract_session.py`
- Archive mechanism for long-term observation storage
- Evolution reports with新增/活跃/沉寂/矛盾 pattern analysis
