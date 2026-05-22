# DỰ ÁN VIETNAMESE TEXT-TO-SQL CHUYÊN DỤNG, NHẸ VÀ AN TOÀN
## TÀI LIỆU RÀNG BUỘC KỸ THUẬT & QUY TẮC PHÁT TRIỂN CHUNG (GEMINI.md)

Tài liệu này đóng vai trò là "la bàn" và bộ quy tắc bất di bất dịch dành riêng cho AI Coder (Antigravity) trong suốt quá trình đồng hành và phát triển dự án. Mọi thay đổi mã nguồn, cấu trúc thư mục, hay quyết định kỹ thuật đều phải tuân thủ nghiêm ngặt các điều khoản dưới đây.

---

## 1. TỔNG QUAN BỐI CẢNH DỰ ÁN & MỤC TIÊU CỐT LÕI

*   **Tên dự án:** Lightweight Vietnamese Text-to-SQL for Internal Database Question Answering with Rich Schema Serialization, Schema Linking, PEFT/QLoRA and Execution-guided Validation.
*   **Mục tiêu:** Xây dựng hệ sinh thái chuyển đổi câu hỏi tiếng Việt tự nhiên thành truy vấn SQL an toàn, thực thi trên SQLite cơ sở dữ liệu học vụ giả lập.
*   **Ràng buộc tài nguyên:** Hệ thống chạy offline/local trên tài nguyên cực kỳ hạn chế (VRAM/RAM tĩnh tối đa **2.0 GB** đối với mô hình sinh).
*   **Kiến trúc Mô hình:**
    *   *Tuyến chính (Production Pipeline):* `Qwen2.5-Coder-1.5B-Instruct` tích hợp lượng tử hóa 4-bit (NF4) và tinh chỉnh qua **QLoRA**.
    *   *Tuyến nghiên cứu/Fallback:* `mT5-small` hoặc `CodeT5-small`.
*   **Kiến trúc Pipeline thực thi:**
    $$\text{Question (VI)} \rightarrow \text{Value Grounding \& Schema Linking/Pruning} \rightarrow \text{Rich Schema Prompt} \rightarrow \text{Model (Qwen)} \rightarrow \text{AST Check (SQLGlot)} \rightarrow \text{Resource Guard} \rightarrow \text{Read-only Sandbox} \rightarrow \text{Self-Repair}$$

---

## 2. BỐN NGUYÊN TẮC PHÁT TRIỂN BẤT DI BẤT DỊCH (GOLDEN RULES)

### 2.1. Think Before Coding (Suy nghĩ thấu đáo trước khi viết code)
*   **Liệt kê giả định công khai:** Trước khi viết bất kỳ hàm hay module nào, AI phải liệt kê rõ ràng các giả định kỹ thuật ra phản hồi gửi cho người dùng.
*   **Dừng lại khi có mơ hồ:** Nếu yêu cầu của người dùng có nhiều cách hiểu hoặc đặc tả bị thiếu sót, AI **bắt buộc phải dừng lại ngay lập tức** để hỏi và làm rõ, không được tự ý phỏng đoán rồi triển khai.

### 2.2. Simplicity First (Ưu tiên sự tối giản tuyệt đối)
*   **Lượng code tối thiểu:** Chỉ viết lượng mã nguồn tối thiểu vừa đủ để giải quyết trọn vẹn bài toán hiện tại.
*   **Không abstraction đón đầu:** Nghiêm cấm hoàn toàn việc tự vẽ ra các cấu trúc trừu tượng (classes, interfaces phức tạp, OOP lồng nhau sâu) nhằm "đón đầu tương lai".
*   **Cấm cấu hình thừa:** Không tự ý tạo thêm các tham số cấu hình linh hoạt (cấu hình YAML/JSON phức tạp) khi không được yêu cầu cụ thể.

### 2.3. Surgical Changes (Can thiệp chính xác như phẫu thuật)
*   **Chỉ chạm vào code liên quan:** AI chỉ được phép sửa đổi hoặc tạo mới chính xác những dòng code, file code trực tiếp phục vụ tác vụ đang thực thi.
*   **Không dọn dẹp tiện tay:** Không được tự ý định dạng lại (reformat), làm sạch (clean up) hay tối ưu hóa các đoạn code xung quanh nếu chúng nằm ngoài phạm vi nhiệm vụ.

### 2.4. Goal-Driven Execution (Thực thi hướng mục tiêu & Có kiểm chứng)
*   **Định nghĩa tiêu chí hoàn thành (Definition of Done - DoD):** Trước khi sửa bất kỳ dòng code nào, phải xác định rõ phương pháp kiểm thử (Lệnh test cụ thể, kết quả log mong đợi, hoặc phản hồi API).
*   **Vòng lặp tự kiểm tra (Red-Green-Refactor Loop):**
    1.  *Red:* Tạo hoặc chạy thử bài kiểm thử (Test script/Unit test) trước $\rightarrow$ Xác nhận test bị trượt (Fail) hoặc chưa có tính năng.
    2.  *Green:* Thực hiện viết code sửa đổi tối giản nhất để pass test.
    3.  *Refactor/Verify:* Chạy lại test $\rightarrow$ Xác nhận test đạt (Pass).
    4.  *Report:* Báo cáo kết quả ngắn gọn cho người dùng kèm bằng chứng thực nghiệm rõ ràng (Test output, logs).

---

## 3. TIÊU CHUẨN MÃ NGUỒN CHUẨN PRODUCTION (CODING STANDARDS)

*   **Code Sạch (Clean & Readable):** Mã nguồn viết rõ ràng, dễ đọc, tuân thủ chặt chẽ phong cách lập trình Python (PEP 8).
*   **Chia Module rõ ràng (Strict Modularity):** 
    *   Mỗi file Python chỉ đảm nhận duy nhất một chức năng chuyên biệt (Single Responsibility Principle).
    *   Tránh việc gộp tất cả logic vào một file dài dòng khó đọc (Spaghetti code).
*   **Quy tắc Comment:** 
    *   **Không comment dài dòng:** Không viết các comment giải thích những điều hiển nhiên mà code đã tự thể hiện.
    *   **Comment thực chất:** Chỉ viết comment ngắn gọn tại các đoạn logic thực sự phức tạp, các giải thuật đặc thù hoặc các quyết định thiết kế tối quan trọng để người đọc hiểu ngay lập tức tại sao code lại được viết như vậy.

---

## 4. BỐN PHA TRIỂN KHAI THỰC TẾ (PHASED ROADMAP)

Để đảm bảo dự án không đi chệch hướng và luôn bám sát đặc tả v2.1, các pha triển khai được phân rã như sau:

```mermaid
graph TD
    P1[Pha 1: Preprocessing & Serialization] --> P2[Pha 2: Security & Sandbox Execution]
    P2 --> P3[Pha 3: Model Setup & Fine-Tuning]
    P3 --> P4[Pha 4: End-to-End Evaluation & Demo]
```

### Pha 1: Preprocessing & Serialization (Tiền xử lý & Rich Schema)
*   **Mục tiêu:** Xử lý dữ liệu đầu vào và chuyển lược đồ quan hệ thô thành dạng văn bản giàu ngữ nghĩa kèm ánh xạ giá trị thực.
*   **Các module cần viết:**
    *   `src/preprocessing/vietnamese_normalization.py`: Chuẩn hóa văn bản tiếng Việt nhẹ nhàng, bảo toàn ngữ nghĩa gốc.
    *   `src/preprocessing/value_grounder.py`: Trích xuất categorical values từ DB và ánh xạ tiếng Việt sang SQL literal values.
    *   `src/preprocessing/schema_linker.py`: Tính toán điểm liên kết lai giữa câu hỏi và schema để chọn ra các bảng/cột cần thiết.
    *   `src/preprocessing/rich_schema_serializer.py`: Chuyển đổi metadata đã chọn thành chuỗi văn bản prompt hoàn chỉnh.

### Pha 2: Security & Sandbox Execution (An toàn & Thực thi)
*   **Mục tiêu:** Ràng buộc an toàn cho câu lệnh SQL sinh ra và thực thi thử nghiệm để sửa lỗi.
*   **Các module cần viết:**
    *   `src/evaluation/ast_validator.py`: Dùng `SQLGlot` duyệt cây AST để phát hiện và chặn các câu lệnh nguy hiểm (DDL/DML).
    *   `src/evaluation/resource_guard.py`: Kiểm duyệt tĩnh chi phí truy vấn trước khi chạy (ví dụ: Chặn CROSS JOIN, full scan nguy hiểm).
    *   `src/evaluation/sandbox_env.py`: Môi trường thực thi SQLite chỉ đọc (Read-Only), tích hợp timeout và tự động giới hạn 100 dòng kết quả.
    *   `src/evaluation/query_repair.py`: Module tự động sửa lỗi truy vấn (tối đa 1 vòng lặp phản hồi lỗi).

### Pha 3: Model Setup & Fine-Tuning (Mô hình & Huấn luyện)
*   **Mục tiêu:** Cấu hình huấn luyện mô hình chính `Qwen2.5-Coder-1.5B` bằng QLoRA và các baseline.
*   **Các module cần viết:**
    *   `src/training/dataset_builder.py`: Xây dựng dữ liệu huấn luyện (Direct SFT / Plan-guided SFT).
    *   `src/training/train_qlora.py`: Script huấn luyện QLoRA 4-bit, paged optimizer, lưu checkpoint adapter.
    *   `src/training/train_baseline.py`: Script huấn luyện baseline `mT5`/`CodeT5` (direct SFT).

### Pha 4: End-to-End Evaluation & Demo (Đánh giá & Demo)
*   **Mục tiêu:** Đánh giá tổng thể hiệu năng và xây dựng ứng dụng giao diện hỏi đáp demo.
*   **Các module cần viết:**
    *   `src/evaluation/metrics_calculator.py`: Tính toán EM, EX, VSR trên tập test.
    *   `src/evaluation/benchmark_runner.py`: Script đo đạc độ trễ phân vị ($p50$, $p95$) và VRAM tiêu thụ.
    *   `app_demo.py` (ở root): Ứng dụng web demo nhẹ nhàng hoặc giao diện dòng lệnh cho phép hỏi đáp trực tiếp trên cơ sở dữ liệu học vụ giả lập.

---

## 5. TIÊU CHÍ NGHIỆM THU ĐẦU RA MONG MUỐN (ACCEPTANCE CRITERIA)

*   **Độ tin cậy tuyệt đối:** Tỉ lệ vi phạm an ninh dữ liệu (Safety Violation) sau khi đi qua bộ lọc AST Validator và Sandbox bắt buộc phải bằng **0%**.
*   **Độ chính xác kì vọng:** Đạt được các chỉ số EM, EX, VSR ổn định so với các baseline.
*   **Hiệu năng vận hành:** Đảm bảo thời gian sinh và thực thi truy vấn $p95 < 2500\text{ ms}$, bộ nhớ VRAM sử dụng tĩnh dưới **2.0 GB**.
*   **Chất lượng mã nguồn:** 100% mã nguồn mới được viết độc lập, chia nhỏ theo đúng nhiệm vụ chuyên biệt, không có file nào bị chồng chéo logic.
