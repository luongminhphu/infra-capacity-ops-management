# Challenges — giả định chuyển policy ra NAS
## Gate 1 vòng 1 (BLOCK → sửa plan)
- F1 [Blocker] không nối unit → pool → Accepted: cột `disk_pool` additive trên outage_storage_unit (D2).
- F2 [Blocker] trừ ingest gộp khỏi tăng ròng → Accepted: growth × (1 − tỷ lệ logic) (D4).
- F3 [Major] hệ số dedup trung bình → Accepted: 1 cho non-MSDP, khoảng cho MSDP, coverage (D3). dedupRatio theo job → Deferred (chưa kiểm NBU thật).
- F4 [Major] không giải phóng ngay / bản sao nào → Accepted: giải phóng theo mốc, mặc định mọi pool ghi rõ (D5).
- F5 [Major] đếm đôi / sót → Accepted: khử (image, pool), hạn từng copy, khoá (nbuKey, policy), tham số lặp (D1, D2).
- F6 [Minor] owner scope → Accepted: không lọc (D1). F7 [Minor] bỏ jobs / build_summary_inputs → Accepted (D1, D6).
- Q1–Q3, A1–A3: kiểm trên NBU thật sau phát hành; ghi trong docs giới hạn.
- Gate 1 vòng 2 bỏ qua: mọi điểm theo đúng hướng Fable đề xuất.
