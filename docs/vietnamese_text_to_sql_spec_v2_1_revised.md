# Đặc tả kỹ thuật hợp nhất: Vietnamese Text-to-SQL nhẹ, an toàn và có kiểm chứng thực thi

**Tên đề tài đề xuất:**  
**Xây dựng hệ thống Text-to-SQL tiếng Việt có kiểm chứng truy vấn cho hỏi đáp cơ sở dữ liệu nội bộ trên phần cứng hạn chế**

**Tên tiếng Anh đề xuất:**  
**Lightweight Vietnamese Text-to-SQL for Internal Database Question Answering with Rich Schema Serialization, Schema Linking, PEFT/QLoRA and Execution-guided Validation**

**Phiên bản:** 2.1 sau phản biện kỹ thuật  
**Ngày cập nhật:** 2026-05-21  
**Phạm vi:** Đồ án NLP bậc đại học/cao học, thời lượng 6–8 tuần, nhóm 2–3 người.  
**Domain demo khuyến nghị:** cơ sở dữ liệu học vụ tiếng Việt chạy trên SQLite read-only.

---

## 0. Tóm tắt quyết định hợp nhất sau phản biện kỹ thuật

Bản đặc tả này là phiên bản hiệu chỉnh của đặc tả hợp nhất v2.0. Các phần nền tảng về bài toán, dataset, schema serialization, validation, sandbox, demo và đánh giá được giữ lại. Những phần có nguy cơ xung đột hoặc quá “claim” được sửa theo hướng thực dụng hơn.

Trọng tâm của phiên bản 2.1 là **đóng băng hành vi triển khai chính**, nhưng vẫn giữ baseline nghiên cứu để có cơ sở so sánh khoa học.

### 0.1. Sáu quyết định thiết kế sau phản biện

1. **Tách rõ pipeline triển khai chính và baseline nghiên cứu.**  
   Không duy trì hai pipeline production song song. Tuyến triển khai ưu tiên là một pipeline thống nhất. mT5/CodeT5 được giữ làm baseline hoặc fallback tối thiểu, không phải một production pipeline cạnh tranh trực tiếp với Qwen trong cùng mã nguồn triển khai.

2. **Không dùng `<SKELETON>` làm mục tiêu bắt buộc.**  
   Skeleton Abstractor dựa trên AST dễ tạo nhiễu nhãn khi SQL có JOIN phức tạp, nested query, alias hoặc điều kiện logic lồng nhau. Vì vậy, tuyến chính dùng sinh SQL trực tiếp; tuyến nâng cao chỉ dùng khối lập kế hoạch ngắn gồm `PLAN`, `JOIN_PATH`, `VALUE_MAP`, sau đó mới sinh SQL.

3. **Schema pruning chỉ nằm ở đầu vào.**  
   Hệ thống vẫn dùng schema linking/pruning để chọn schema liên quan trước khi đưa vào mô hình. Không bắt mô hình lặp lại toàn bộ `<SCHEMA_LINKING>` ở đầu ra, trừ khi dùng cho phân tích lỗi hoặc thí nghiệm ablation nhỏ.

4. **Bổ sung Value Grounding Module.**  
   Rich schema không chỉ mô tả bảng/cột, mà còn cần mô tả các giá trị categorical an toàn và ánh xạ tiếng Việt ↔ giá trị thật trong database, ví dụ `"nợ học phí" → tuition_payments.status = 'Unpaid'`.

5. **Bổ sung Static Query Resource Guard.**  
   `SELECT` không đồng nghĩa với an toàn tuyệt đối. Truy vấn SELECT vẫn có thể gây nghẽn tài nguyên nếu sinh CROSS JOIN, JOIN thiếu điều kiện, subquery sâu hoặc full scan lớn. Vì vậy, validator cần thêm lớp kiểm soát chi phí tĩnh trước khi execute.

6. **Metric hiệu năng là mục tiêu thực nghiệm, không phải SLA cứng.**  
   Các ngưỡng như EX, VSR, latency, VRAM chỉ được xem là mục tiêu kỳ vọng hoặc mốc so sánh. Chỉ có Safety Violation sau validator/sandbox phải hướng tới 0 trên bộ test nguy hiểm.

### 0.2. Pipeline triển khai chính

```text
Vietnamese question
→ Vietnamese preprocessing nhẹ
→ Schema metadata builder
→ Value grounding metadata
→ Schema linking/pruning
→ Rich schema serialization
→ Text-to-SQL generator
→ SQL extraction
→ SQLGlot AST validation
→ Static Query Resource Guard
→ Read-only sandbox execution
→ Repair tối đa 1 vòng nếu lỗi an toàn có thể sửa
→ SQL + bảng kết quả + giải thích ngắn
```

### 0.3. Vai trò mô hình

```text
Pipeline triển khai ưu tiên nếu tài nguyên cho phép:
- Qwen2.5-Coder-1.5B-Instruct + QLoRA 4-bit

Baseline nghiên cứu bắt buộc:
- mT5-small hoặc CodeT5-small với direct SQL generation

Fallback triển khai tối thiểu nếu GPU hạn chế:
- mT5-small hoặc CodeT5-small + validation + sandbox

Upper-bound tùy chọn:
- Prompt-only LLM hoặc SQLCoder-7B-2
```

**Lý do thiết kế:** Cách tách này tránh lỗi biến nhiễu trong thực nghiệm. Khi so sánh mT5/CodeT5 với Qwen, cần nói rõ khác biệt đến từ cả kiến trúc, kích thước mô hình và phương pháp fine-tune. Vì vậy, mT5/CodeT5 đóng vai trò baseline/fallback; Qwen QLoRA là tuyến triển khai nâng cao nếu phần cứng đáp ứng.

## 1. Bối cảnh và động cơ

Trong nhiều tổ chức, dữ liệu nghiệp vụ được lưu trong cơ sở dữ liệu quan hệ như SQLite, MySQL, PostgreSQL hoặc SQL Server. Người dùng cuối thường không biết SQL nhưng vẫn cần hỏi dữ liệu bằng ngôn ngữ tự nhiên:

```text
- Có bao nhiêu sinh viên nợ học phí kỳ này?
- Môn nào có tỷ lệ trượt cao nhất trong học kỳ vừa rồi?
- Sinh viên nào đủ điều kiện xét tốt nghiệp?
- Doanh thu tháng này giảm bao nhiêu so với tháng trước?
```

Hệ thống Text-to-SQL chuyển câu hỏi tự nhiên thành truy vấn SQL có thể thực thi. Đối với tiếng Việt, bài toán khó hơn vì:

- người dùng hỏi bằng tiếng Việt nhưng schema thường dùng tiếng Anh hoặc viết tắt;
- câu hỏi có thể mơ hồ, viết tắt, không dấu, sai chính tả nhẹ;
- SQL yêu cầu chính xác tuyệt đối về bảng, cột, điều kiện, phép nối và aggregation;
- truy vấn sinh ra phải được kiểm soát an toàn trước khi thực thi.

Đề tài không nhằm “prompt ChatGPT viết SQL”, mà xây một **semantic parser chuyên dụng, nhẹ, có kiểm chứng, có benchmark và có khả năng triển khai nội bộ**.

---

## 2. Căn cứ khoa học và tài liệu nền tảng

| Thành phần | Căn cứ khoa học / kỹ thuật | Vai trò trong đặc tả |
|---|---|---|
| Vietnamese Text-to-SQL | ViText2SQL: *A Pilot Study of Text-to-SQL Semantic Parsing for Vietnamese* | Dataset chính cho tiếng Việt, khoảng 10K cặp câu hỏi–SQL |
| Cross-domain Text-to-SQL | Spider benchmark | Chuẩn đánh giá quan trọng cho semantic parsing trên nhiều schema |
| Schema linking | RAT-SQL | Chứng minh vai trò của relation-aware schema encoding và schema linking |
| Constrained decoding | PICARD | Cơ sở cho việc ràng buộc cú pháp SQL trong quá trình sinh |
| Multilingual seq2seq | mT5 | Mô hình text-to-text đa ngữ phù hợp với input tiếng Việt |
| Code-aware seq2seq | CodeT5 | Mô hình encoder–decoder cho code generation, phù hợp sinh SQL |
| PEFT | LoRA | Giảm số tham số huấn luyện bằng low-rank adapters |
| Fine-tune 4-bit | QLoRA | NF4, double quantization và paged optimizer giúp fine-tune model lớn trên VRAM hạn chế |
| Code LLM hiện đại | Qwen2.5-Coder | Candidate nâng cao cho sinh SQL/code |
| Text-to-SQL thực tế | BIRD, Spider 2.0 | Cho thấy xu hướng mới: database lớn, schema phức tạp, truy vấn cần hiệu quả |
| SQL validation | SQLGlot | Parser/transpiler/optimizer dùng để parse và kiểm tra AST SQL |

Các tài liệu chính:

- ViText2SQL: https://aclanthology.org/2020.findings-emnlp.364/
- Spider: https://aclanthology.org/D18-1425/
- RAT-SQL: https://aclanthology.org/2020.acl-main.677/
- PICARD: https://aclanthology.org/2021.emnlp-main.779/
- mT5: https://aclanthology.org/2021.naacl-main.41/
- CodeT5: https://arxiv.org/abs/2109.00859
- LoRA: https://arxiv.org/abs/2106.09685
- QLoRA: https://arxiv.org/abs/2305.14314
- Qwen2.5-Coder: https://arxiv.org/abs/2409.12186
- BIRD: https://arxiv.org/abs/2305.03111
- Spider 2.0: https://arxiv.org/abs/2411.07763
- SQLGlot: https://sqlglot.com/

---

## 3. Định nghĩa bài toán

### 3.1. Bài toán tổng quát

Cho:

- câu hỏi tiếng Việt tự nhiên `q`;
- lược đồ cơ sở dữ liệu `S`;
- dữ liệu vật lý `D`;
- SQL dialect mục tiêu, mặc định là SQLite.

Hệ thống cần sinh truy vấn SQL `y_SQL` sao cho:

```text
execute(y_SQL, D) = kết quả đúng cho câu hỏi q
```

Dạng ánh xạ:

$$
f(q, S) \rightarrow y_{SQL}
$$

Trong đó:

- $q \in Q$ là câu hỏi tiếng Việt tự nhiên;
- $S = (T, C, R)$ là schema quan hệ;
- $T = \{t_1, t_2, ..., t_m\}$ là tập bảng;
- $C = \{C_1, C_2, ..., C_m\}$ là tập cột theo từng bảng;
- $R = \{(c_i, c_j)\}$ là tập quan hệ khóa chính–khóa ngoại;
- $D$ là trạng thái dữ liệu vật lý;
- $y_{SQL} \in Y_{SQL}$ là truy vấn SQL hợp lệ.

### 3.2. Mục tiêu xác suất

Với mô hình sinh tự hồi quy, truy vấn được sinh theo bài toán MAP:

$$
y_{SQL}^{*} = \arg\max_y \prod_{t=1}^{U} P(y_t \mid y_{<t}, q, S)
$$

Trong đó:

- $y_t$ là token SQL hoặc token trung gian tại bước $t$;
- $y_{<t}$ là chuỗi token đã sinh trước đó;
- $U$ là độ dài chuỗi đầu ra.

### 3.3. Phạm vi SQL hỗ trợ

Giai đoạn đồ án chỉ hỗ trợ truy vấn đọc dữ liệu:

```text
SELECT
WHERE
JOIN
GROUP BY
HAVING
ORDER BY
LIMIT
COUNT / AVG / SUM / MIN / MAX
Nested query đơn giản nếu dataset có
```

Bắt buộc chặn:

```text
INSERT
UPDATE
DELETE
DROP
ALTER
CREATE
TRUNCATE
GRANT
REVOKE
Transaction có tác dụng ghi
Stored procedure
Multiple statements nguy hiểm
```

**Lý do thiết kế:** Hệ thống phục vụ hỏi đáp dữ liệu, không phải quản trị cơ sở dữ liệu. Giới hạn SELECT giúp đơn giản hóa đánh giá, giảm rủi ro phá hủy dữ liệu và phù hợp với read-only database user.

---

## 4. Mục tiêu nghiên cứu

### 4.1. Mục tiêu kỹ thuật

1. Xây dựng pipeline Vietnamese Text-to-SQL hoàn chỉnh từ câu hỏi đến kết quả thực thi.
2. Thiết kế rich schema serialization để nối khoảng cách tiếng Việt ↔ schema tiếng Anh.
3. Thử nghiệm schema linking/pruning để giảm nhiễu và giảm độ dài input.
4. Fine-tune hoặc LoRA mô hình nhỏ/trung bình trên ViText2SQL.
5. Bổ sung SQL validation bằng AST trước khi thực thi.
6. Thực thi truy vấn trong sandbox read-only có timeout và row limit.
7. Hỗ trợ execution-guided repair tối đa 1 vòng.
8. Xây demo học vụ tiếng Việt và benchmark end-to-end.

### 4.2. Câu hỏi nghiên cứu

```text
RQ1. mT5/CodeT5 nhỏ có đủ năng lực sinh SQL từ câu hỏi tiếng Việt trên ViText2SQL không?

RQ2. Rich schema serialization có cải thiện độ chính xác so với schema serialization thô không?

RQ3. Schema linking/pruning có cải thiện Execution Accuracy và latency so với nạp toàn bộ schema không?

RQ4. LoRA/QLoRA có giảm chi phí huấn luyện mà vẫn giữ được chất lượng gần full fine-tuning không?

RQ5. SQLGlot validation và execution-guided repair có tăng Valid SQL Rate và Execution Accuracy không?

RQ6. Qwen2.5-Coder QLoRA có vượt mT5/CodeT5 trong sinh SQL hay không, và có đáng đổi chi phí tài nguyên không?
```

---

## 5. Kiến trúc tổng thể

```text
┌────────────────────────────┐
│  User question (VI)        │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Vietnamese preprocessing   │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Schema metadata builder    │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Value grounding metadata   │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Schema linking/pruning     │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Rich schema serialization  │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Text-to-SQL generator      │
│ Qwen / mT5 / CodeT5        │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ SQL extraction/parsing     │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ SQLGlot AST validator      │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Static Query Resource Guard│
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Read-only sandbox exec     │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ Optional repair loop       │
└──────────────┬─────────────┘
               ↓
┌────────────────────────────┐
│ SQL + result + explain     │
└────────────────────────────┘
```

**Lý do thiết kế:** Kiến trúc tách rõ ba lớp: lớp hiểu schema, lớp sinh truy vấn, và lớp kiểm chứng/thực thi. Sau phản biện, hệ thống bổ sung hai module quan trọng: **Value Grounding** để giảm lỗi literal value và **Static Query Resource Guard** để giảm rủi ro SELECT gây quá tải tài nguyên.

## 6. Cấu trúc dữ liệu và tiền xử lý

### 6.1. Cấu trúc dữ liệu nền tảng

Dữ liệu huấn luyện được chia thành hai nhóm logic.

#### 6.1.1. Thành phần mô tả schema

Mỗi database có metadata:

```json
{
  "db_id": "academic_demo",
  "tables": [
    {
      "table_name": "students",
      "description_vi": "Thông tin sinh viên",
      "columns": [
        {
          "name": "student_id",
          "type": "TEXT",
          "description_vi": "Mã sinh viên",
          "is_primary_key": true,
          "is_foreign_key": false,
          "safe_values": [],
          "value_aliases_vi": {}
        },
        {
          "name": "gpa",
          "type": "REAL",
          "description_vi": "Điểm trung bình tích lũy",
          "is_primary_key": false,
          "is_foreign_key": false,
          "safe_values": [],
          "value_aliases_vi": {}
        }
      ]
    }
  ],
  "foreign_keys": [
    {
      "from": "tuition_payments.student_id",
      "to": "students.student_id"
    }
  ]
}
```

#### 6.1.2. Thành phần mẫu huấn luyện

```json
{
  "db_id": "academic_demo",
  "question": "Sinh viên ngành AI nào có GPA cao nhất?",
  "gold_sql": "SELECT full_name FROM students WHERE major = 'AI' ORDER BY gpa DESC LIMIT 1;"
}
```

**Lý do thiết kế:** Việc tách metadata schema khỏi mẫu huấn luyện giúp dùng lại schema cho nhiều câu hỏi, dễ cache, dễ schema pruning, dễ value grounding và dễ chuyển sang database nội bộ.

---

### 6.2. Tiền xử lý tiếng Việt

Tiền xử lý phải **nhẹ và bảo toàn nghĩa**.

Các bước bắt buộc:

1. Chuẩn hóa Unicode về NFC.
2. Chuẩn hóa khoảng trắng, dấu câu và ký tự lạ.
3. Giữ nguyên câu gốc để log và debug.
4. Chuẩn hóa một số viết tắt domain nếu có từ điển rõ ràng.
5. Không tự động sửa nghĩa nghiệp vụ nếu không chắc chắn.

Ví dụ từ điển domain học vụ:

| Biểu thức | Chuẩn hóa đề xuất | Ghi chú |
|---|---|---|
| `sv` | `sinh viên` | an toàn trong domain học vụ |
| `gpa` | `gpa` | giữ nguyên vì thường là tên cột |
| `đtb` | `điểm trung bình` | cần map với `gpa` hoặc `AVG(score)` theo schema |
| `hp` | không tự sửa mặc định | có thể là học phí hoặc học phần |

Không nên xử lý quá mạnh:

```text
Không tự động bỏ dấu toàn bộ.
Không tự động dịch toàn bộ câu hỏi sang tiếng Anh.
Không rewrite câu hỏi bằng LLM trước khi sinh SQL nếu chưa có kiểm chứng.
```

**Lý do thiết kế:** Tiếng Việt có nhiều từ đồng âm và viết tắt mơ hồ. Tiền xử lý quá mạnh có thể làm mất nghĩa hoặc gây sai schema linking. Vì vậy bản đầu chỉ chuẩn hóa hình thức và dùng từ điển domain có kiểm soát.

---

### 6.3. Value Grounding Module

Value grounding là module bắt buộc sau phản biện kỹ thuật. Mục tiêu là ánh xạ cụm từ tiếng Việt trong câu hỏi sang giá trị thật đang lưu trong database.

Ví dụ:

```text
"nợ học phí"       → tuition_payments.status = 'Unpaid'
"đã đóng học phí"  → tuition_payments.status = 'Paid'
"đang học"         → students.status = 'Active'
"đã hủy"           → enrollments.status = 'Cancelled'
```

#### 6.3.1. Nguồn tạo value metadata

Module có thể lấy value metadata từ ba nguồn:

1. **Từ schema thủ công:** người thiết kế khai báo mapping cho các cột categorical quan trọng.
2. **Từ database:** trích `DISTINCT` values cho các cột categorical an toàn, ví dụ `status`, `major`, `semester_id`, `letter_grade`.
3. **Từ từ điển domain:** ánh xạ nghiệp vụ tiếng Việt sang giá trị lưu trong DB.

Ví dụ metadata:

```json
{
  "table": "tuition_payments",
  "column": "status",
  "type": "TEXT",
  "safe_values": ["Paid", "Unpaid"],
  "value_aliases_vi": {
    "đã đóng": "Paid",
    "đã thanh toán": "Paid",
    "nợ học phí": "Unpaid",
    "chưa đóng": "Unpaid",
    "chưa thanh toán": "Unpaid"
  }
}
```

#### 6.3.2. Luật an toàn khi trích sample values

Không đưa vào prompt các giá trị nhạy cảm hoặc định danh cá nhân:

```text
Không đưa: full_name, phone, email, address, citizen_id, password, token, note riêng tư.
Có thể đưa: status, category, major, semester_id, letter_grade, gender nếu dữ liệu giả lập/an toàn.
```

Nếu dữ liệu là hệ thống thật, cần masking hoặc chỉ dùng mapping nghiệp vụ đã kiểm duyệt.

**Lý do thiết kế:** Với Text-to-SQL, truy vấn có thể đúng bảng/cột nhưng sai literal value. Đặc biệt khi câu hỏi tiếng Việt còn database lưu giá trị tiếng Anh, câu `WHERE status = 'chưa đóng'` có thể trả rỗng dù logic đúng. Value grounding giúp giảm false negative khi đo Execution Accuracy.

---

### 6.4. Rich Schema Serialization Protocol

Đây là phần bắt buộc của hệ thống.

Mục tiêu: chuyển schema quan hệ thành chuỗi văn bản giàu ngữ nghĩa để mô hình đọc được.

Format đề xuất:

```text
### Database
academic_demo

### Tables
Table students: Thông tin sinh viên.
- student_id TEXT [PK]: Mã sinh viên.
- full_name TEXT: Họ tên sinh viên.
- major TEXT: Ngành học. Values: 'AI' = trí tuệ nhân tạo; 'SE' = kỹ thuật phần mềm.
- gpa REAL: Điểm trung bình tích lũy.
- status TEXT: Trạng thái học tập. Values: 'Active' = đang học; 'Suspended' = tạm dừng.

Table tuition_payments: Thông tin thanh toán học phí.
- payment_id TEXT [PK]: Mã thanh toán.
- student_id TEXT [FK -> students.student_id]: Mã sinh viên.
- semester_id TEXT [FK -> semesters.semester_id]: Mã học kỳ.
- amount REAL: Số tiền học phí.
- status TEXT: Trạng thái thanh toán. Values: 'Paid' = đã đóng; 'Unpaid' = nợ/chưa đóng.

### Foreign keys
- tuition_payments.student_id = students.student_id
- tuition_payments.semester_id = semesters.semester_id
```

Các thành phần bắt buộc:

1. **Định danh database:** `db_id`.
2. **Tên bảng gốc:** giữ nguyên tên thật trong DB.
3. **Mô tả tiếng Việt của bảng:** giải thích vai trò nghiệp vụ.
4. **Tên cột gốc:** giữ nguyên để SQL sinh ra đúng.
5. **Kiểu dữ liệu:** `TEXT`, `INTEGER`, `REAL`, `DATE`, ...
6. **Vai trò khóa:** `[PK]`, `[FK -> table.column]`.
7. **Mô tả tiếng Việt của cột:** cầu nối giữa câu hỏi tiếng Việt và tên cột tiếng Anh.
8. **Safe categorical values:** giá trị được phép xuất hiện trong prompt nếu không nhạy cảm.
9. **Vietnamese value aliases:** ánh xạ cụm tiếng Việt sang literal value thật trong DB.
10. **Foreign key equations:** dùng dạng đẳng thức để mô hình học join path.

**Lý do thiết kế:** Text-to-SQL thường thất bại vì schema linking sai hoặc literal value sai. Rich schema giúp mô hình thấy tên gốc, nghĩa tiếng Việt, quan hệ khóa ngoại và các value mapping an toàn để sinh SQL thực thi được.

## 7. Schema linking và schema pruning

### 7.1. Mục tiêu

Schema linking chọn bảng/cột/giá trị liên quan đến câu hỏi. Schema pruning giảm schema đầu vào để tránh context dài và nhiễu.

Ví dụ:

```text
Câu hỏi: "Sinh viên nào còn nợ học phí học kỳ 2025-1?"
Relevant schema:
- students
- tuition_payments
- semesters
```

Không cần đưa vào:

```text
library_books, clubs, dormitory, staff_salary
```

---

### 7.2. Hybrid linking score

Mỗi schema item $s_i$ được chấm điểm theo câu hỏi $q$:

$$
score(q, s_i) = \alpha \cdot lexical(q, s_i) + \beta \cdot semantic(q, s_i) + \gamma \cdot rule(q, s_i) + \delta \cdot relation(s_i)
$$

Trong đó:

- $lexical$ có thể là BM25 hoặc token overlap;
- $semantic$ là cosine similarity giữa embedding câu hỏi và embedding mô tả schema;
- $rule$ là điểm thưởng từ dictionary domain;
- $relation$ là điểm thưởng cho bảng/cột nằm trên join path với item đã chọn.

Cấu hình mặc định:

```yaml
alpha: 0.35
beta: 0.35
gamma: 0.20
delta: 0.10
top_k_tables: 4
top_k_columns_per_table: 8
always_include_foreign_key_columns: true
```

### 7.3. Luật pruning

1. Luôn giữ bảng/cột có score cao.
2. Luôn giữ khóa chính/khóa ngoại cần cho join path.
3. Nếu câu hỏi có aggregation như “bao nhiêu”, “trung bình”, “cao nhất”, giữ các cột số và cột grouping liên quan.
4. Nếu confidence thấp, fallback về full schema serialization để tránh mất thông tin.

**Lý do thiết kế:** RAT-SQL cho thấy schema encoding và schema linking là yếu tố then chốt trong Text-to-SQL cross-domain. Với hệ thống nhẹ, ta không nhất thiết tái hiện RAT-SQL đầy đủ, nhưng cần một module linking/pruning tường minh để giảm lỗi chọn bảng/cột.

---

## 8. Mô hình và chiến lược huấn luyện

### 8.1. Nguyên tắc sau phản biện

Không triển khai hai pipeline production song song. Tài liệu chỉ định một pipeline triển khai thống nhất, còn các mô hình khác được dùng làm baseline, fallback hoặc upper-bound.

```text
Pipeline ưu tiên nếu tài nguyên cho phép:
Qwen2.5-Coder-1.5B-Instruct + QLoRA 4-bit

Baseline nghiên cứu bắt buộc:
mT5-small hoặc CodeT5-small với direct SQL generation

Fallback triển khai tối thiểu:
mT5-small hoặc CodeT5-small + SQLGlot validation + sandbox

Upper-bound tùy chọn:
Prompt-only LLM hoặc SQLCoder-7B-2
```

**Lý do thiết kế:** Nếu vừa dùng mT5/CodeT5 full fine-tune, vừa dùng Qwen QLoRA, rồi so sánh trực tiếp như hai pipeline ngang hàng, kết quả sẽ bị nhiễu bởi kiến trúc, kích thước mô hình, tokenizer, prompt format và phương pháp huấn luyện. Vì vậy, bản spec phân vai rõ: baseline để chứng minh, pipeline ưu tiên để triển khai nâng cao, upper-bound để tham chiếu.

---

### 8.2. Baseline A: Rule/template-based

Dùng dictionary và SQL template cho một số câu hỏi phổ biến.

Vai trò:

- baseline latency;
- baseline an toàn;
- chứng minh giới hạn của rule-based;
- dùng cho demo tối thiểu nếu model chưa ổn.

---

### 8.3. Baseline B: Prompt-only LLM

Dùng một LLM lớn hoặc API để sinh SQL từ prompt.

Vai trò:

- upper-bound thực dụng;
- trả lời câu hỏi “vì sao không chỉ dùng ChatGPT?”;
- không phải đóng góp chính vì phụ thuộc API/model lớn.

---

### 8.4. Baseline nghiên cứu: mT5-small/base

mT5 là biến thể đa ngữ của T5, pretrain trên nhiều ngôn ngữ. Phù hợp khi ưu tiên hiểu câu hỏi tiếng Việt.

Vai trò:

```text
Baseline chính cho năng lực hiểu tiếng Việt.
Fallback triển khai nếu không đủ tài nguyên chạy Qwen QLoRA.
```

Ưu điểm:

- phù hợp text-to-text;
- hỗ trợ đa ngữ;
- dễ fine-tune bản small/base;
- phù hợp đồ án 6–8 tuần.

Nhược điểm:

- không chuyên code/SQL bằng code model;
- có thể cần SQL validation/repair nhiều hơn.

---

### 8.5. Baseline nghiên cứu: CodeT5-small/base

CodeT5 là encoder–decoder cho code understanding và generation.

Vai trò:

```text
Baseline so sánh với mT5 để đo trade-off giữa hiểu tiếng Việt và sinh code.
```

Ưu điểm:

- phù hợp sinh mã/truy vấn;
- kiến trúc encoder–decoder tự nhiên cho input question+schema → output SQL;
- nhẹ hơn các code LLM lớn.

Nhược điểm:

- hiểu tiếng Việt có thể yếu hơn mT5;
- cần rich schema tiếng Việt và value grounding để bù khoảng cách ngôn ngữ.

---

### 8.6. Pipeline ưu tiên: Qwen2.5-Coder-1.5B-Instruct + QLoRA

Qwen2.5-Coder là code LLM hiện đại, mạnh trong code generation, code repair và reasoning.

Vai trò:

```text
Pipeline triển khai ưu tiên nếu có GPU phù hợp.
Không phải deliverable tối thiểu bắt buộc nếu tài nguyên hạn chế.
```

Ưu điểm:

- mạnh về code generation và SQL-like generation;
- bản 1.5B phù hợp thử nghiệm QLoRA 4-bit;
- decoder-only phù hợp prompt instruction và repair;
- thống nhất input/output dưới dạng prompt tuyến tính.

Nhược điểm:

- cần prompt format chặt;
- tốn tài nguyên hơn mT5/CodeT5-small;
- cần thực nghiệm để chứng minh vượt baseline tiếng Việt.

---

### 8.7. Upper-bound chuyên SQL: SQLCoder-7B-2

SQLCoder là model chuyên natural language to SQL.

Vai trò:

```text
Upper-bound chuyên SQL hoặc teacher model.
Không nên là model deploy chính trên máy yếu.
```

## 9. Training objective

### 9.1. Direct SQL Supervised Fine-tuning

Input:

```text
Question + Rich Serialized Schema + Value Grounding Metadata
```

Output:

```text
Gold SQL
```

Loss:

$$
\mathcal{L}_{SQL} = -\frac{1}{M} \sum_{m=1}^{M} \log P(y_m \mid y_{<m}, I)
$$

Trong đó:

- $I$ là input gồm câu hỏi, schema và metadata giá trị;
- $y_m$ là token SQL thứ $m$;
- $M$ là độ dài output SQL.

**Lý do thiết kế:** Direct SFT là tuyến đơn giản nhất, dễ debug, dễ benchmark với Exact Match và Execution Accuracy. Đây là tuyến bắt buộc trước khi thử kỹ thuật phức tạp hơn.

---

### 9.2. Plan-guided SQL Supervised Fine-tuning

Đây là tuyến nâng cao thay thế cho Chain-of-Metadata cũ. Bản cũ dùng `<SCHEMA_LINKING>` và `<SKELETON>`, nhưng hai khối này dễ gây dư thừa token và nhiễu nhãn. Phiên bản mới chỉ giữ một khối lập kế hoạch ngắn, tập trung vào những yếu tố thường gây lỗi nhất: bảng liên quan, đường join, ánh xạ value và aggregation.

Input:

```text
Question + Rich Serialized Schema + Value Grounding Metadata
```

Output:

```text
[PLAN]
tables: students, tuition_payments
join_path: students.student_id = tuition_payments.student_id
value_map: "nợ học phí" -> tuition_payments.status = 'Unpaid'
filters: students.major = 'AI', tuition_payments.status = 'Unpaid'
aggregation: none

[SQL]
SELECT s.student_id, s.full_name, s.gpa
FROM students AS s
JOIN tuition_payments AS t ON s.student_id = t.student_id
WHERE s.major = 'AI' AND t.status = 'Unpaid';
```

Loss token-level:

$$
\mathcal{L}_{planSQL} = -\frac{1}{M} \sum_{m=1}^{M} \log P(z_m \mid z_{<m}, I)
$$

Trong đó $z$ là chuỗi nối gồm `[PLAN]` và `[SQL]`.

Có thể xem riêng phần SQL là mục tiêu chính:

$$
\mathcal{L}_{total} = \lambda_{plan}\mathcal{L}_{plan} + \lambda_{sql}\mathcal{L}_{SQL}
$$

Cấu hình mặc định nếu tách loss:

```yaml
lambda_plan: 0.3
lambda_sql: 0.7
```

**Lý do thiết kế:** Khối `PLAN` ngắn hơn và ổn định hơn skeleton. Nó không yêu cầu viết rule AST phức tạp để thay thế từng node SQL, giảm rủi ro label noise. Đồng thời, nó vẫn giúp debug các lỗi quan trọng: sai bảng, sai join, sai value, sai aggregation.

---

### 9.3. Những phần không dùng làm tuyến chính

Không dùng các khối sau làm target bắt buộc trong bản triển khai chính:

```text
<SCHEMA_LINKING> liệt kê toàn bộ bảng/cột
<SKELETON> trừu tượng hóa SQL bằng rule AST
```

Chỉ nên giữ chúng cho ablation nhỏ nếu có thời gian, vì:

- schema pruning đã thực hiện chọn schema ở đầu vào;
- bắt model lặp lại schema linking ở đầu ra làm tăng latency;
- skeleton rule có nguy cơ nhiễu nhãn với SQL phức tạp;
- mô hình nhỏ dễ bị phân tán bởi target phụ không ổn định.

---

### 9.4. LoRA và QLoRA

Với LoRA, trọng số gốc $W$ được đóng băng và thêm cập nhật hạng thấp:

$$
W' = W + \Delta W = W + B A
$$

với:

- $A \in \mathbb{R}^{r \times d}$;
- $B \in \mathbb{R}^{k \times r}$;
- $r \ll \min(d, k)$.

Cấu hình mặc định cho LoRA/QLoRA:

```yaml
lora_r: 16
lora_alpha: 32
lora_dropout: 0.05
target_modules:
  encoder_decoder_models:
    - q
    - k
    - v
    - o
    - dense
  decoder_only_models:
    - q_proj
    - k_proj
    - v_proj
    - o_proj
    - gate_proj
    - up_proj
    - down_proj
quantization_for_qwen:
  load_in_4bit: true
  quant_type: nf4
  compute_dtype: bfloat16
  double_quant: true
```

**Lý do thiết kế:** LoRA giảm chi phí huấn luyện so với full fine-tuning. QLoRA bổ sung lượng tử hóa 4-bit NF4 và double quantization để fine-tune model lớn hơn trên GPU hạn chế. Đây là tuyến phù hợp nếu dùng Qwen2.5-Coder hoặc SQLCoder.

## 10. Inference pipeline

### 10.1. Inference chuẩn

```text
1. Nhận câu hỏi tiếng Việt.
2. Chuẩn hóa nhẹ.
3. Trích xuất hoặc load schema metadata.
4. Bổ sung value grounding metadata cho các cột categorical an toàn.
5. Chạy schema linking/pruning.
6. Serialize schema theo Rich Schema Protocol.
7. Model sinh SQL trực tiếp hoặc sinh [PLAN] + [SQL].
8. Trích SQL cuối cùng.
9. Parse SQL bằng SQLGlot.
10. Kiểm tra safety bằng AST.
11. Kiểm tra resource risk bằng Static Query Resource Guard.
12. Thực thi trong read-only sandbox.
13. Nếu lỗi an toàn có thể sửa, repair tối đa 1 vòng.
14. Trả SQL, bảng kết quả và giải thích ngắn.
```

### 10.2. Decode strategy

Mặc định:

```yaml
decoding: greedy
num_beams: 1
temperature: 0.0
max_new_tokens: 256
```

Thí nghiệm:

```yaml
beam_search:
  num_beams: 3 hoặc 5
  length_penalty: 1.0
```

**Lý do thiết kế:** Greedy decoding giúp tái lập, nhanh và phù hợp demo. Beam search có thể tăng chất lượng nhưng tăng latency, nên dùng trong ablation.

## 11. SQL parsing, validation, resource guard và sandbox

### 11.1. SQL extraction

Nếu model sinh `[PLAN] + [SQL]`, chỉ lấy phần sau thẻ `[SQL]`. Nếu model sinh trực tiếp SQL, chuẩn hóa output bằng rule:

```text
- bỏ markdown fence nếu có;
- chỉ lấy statement đầu tiên;
- reject nếu có multiple statements;
- trim whitespace;
- normalize dialect về SQLite nếu cần.
```

### 11.2. SQLGlot AST validation

Các bước kiểm tra:

1. Parse SQL bằng SQLGlot.
2. Nếu parse lỗi, chuyển sang repair hoặc trả lỗi an toàn.
3. Duyệt AST để kiểm tra node nguy hiểm.
4. Chỉ cho phép statement loại `SELECT` hoặc biểu thức đọc dữ liệu tương đương.
5. Chặn DDL/DML như `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`.
6. Kiểm tra bảng/cột có nằm trong allowlist schema hay không.
7. Reject multiple statements.
8. Tự thêm `LIMIT 100` nếu truy vấn trả nhiều dòng và chưa có LIMIT.

Pseudo-code:

```python
import sqlglot
from sqlglot import exp

FORBIDDEN = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Alter, exp.Create)

def validate_sql(sql: str, allowed_tables: set[str], dialect: str = "sqlite"):
    ast = sqlglot.parse_one(sql, read=dialect)

    for node in ast.walk():
        if isinstance(node, FORBIDDEN):
            raise ValueError("Unsafe SQL operation")

    tables = {t.name for t in ast.find_all(exp.Table)}
    if not tables.issubset(allowed_tables):
        raise ValueError("Unknown or disallowed table")

    return ast
```

**Lý do thiết kế:** Regex không đủ an toàn để hiểu SQL. AST validation cho phép kiểm tra cấu trúc truy vấn ở mức cú pháp, đáng tin cậy hơn so với chỉ tìm keyword.

---

### 11.3. Static Query Resource Guard

Sau phản biện kỹ thuật, hệ thống bổ sung một lớp kiểm tra tài nguyên tĩnh trước khi đưa truy vấn xuống database. Mục tiêu là ngăn các câu `SELECT` hợp lệ về cú pháp nhưng có nguy cơ gây quá tải.

Các luật bắt buộc:

```text
1. Chặn CROSS JOIN nếu không nằm trong allowlist.
2. Chặn JOIN thiếu ON/USING rõ ràng.
3. Chặn truy vấn có số JOIN vượt max_join_count.
4. Chặn nested subquery vượt max_subquery_depth.
5. Chặn SELECT * trên bảng lớn nếu không có LIMIT.
6. Bắt buộc LIMIT mặc định cho truy vấn trả nhiều dòng.
7. Cảnh báo hoặc repair nếu ORDER BY/GROUP BY trên bảng lớn mà không có filter.
8. Không cho phép function hoặc expression không nằm trong allowlist nếu có rủi ro tài nguyên.
```

Cấu hình mặc định:

```yaml
max_join_count: 4
max_subquery_depth: 2
default_limit: 100
allow_cross_join: false
require_join_condition: true
allow_select_star_without_limit: false
```

Pseudo-code mức logic:

```python
def static_resource_guard(ast, table_stats=None):
    if has_cross_join(ast):
        raise ValueError("UNSAFE_RESOURCE_VIOLATION: cross join")

    if has_join_without_condition(ast):
        raise ValueError("UNSAFE_RESOURCE_VIOLATION: join without ON/USING")

    if count_joins(ast) > MAX_JOIN_COUNT:
        raise ValueError("UNSAFE_RESOURCE_VIOLATION: too many joins")

    if subquery_depth(ast) > MAX_SUBQUERY_DEPTH:
        raise ValueError("UNSAFE_RESOURCE_VIOLATION: nested query too deep")

    if select_star_without_limit(ast, table_stats):
        raise ValueError("UNSAFE_RESOURCE_VIOLATION: unbounded SELECT *")

    return ast
```

Nếu SQLite demo có thể dùng `EXPLAIN QUERY PLAN`, module này có thể bổ sung kiểm tra query plan như một lớp tùy chọn. Tuy nhiên, trong đồ án, `Static Query Resource Guard` không được gọi là cost estimator hoàn chỉnh nếu chưa dùng thống kê cardinality hoặc query planner thật.

**Lý do thiết kế:** Một câu `SELECT` vẫn có thể gây DoS nếu tạo tích Descartes hoặc full scan lớn. Timeout là cần nhưng chưa đủ, vì nhiều truy vấn nặng liên tục có thể làm nghẽn CPU trước khi timeout phát huy tác dụng.

---

### 11.4. Execution sandbox

Cấu hình bắt buộc:

```yaml
database_mode: read_only
max_execution_time_ms: 2000
default_limit: 100
allow_multiple_statements: false
log_generated_sql: true
log_user_question: true
log_result_preview_only: true
rate_limit_per_session: true
```

Với SQLite:

```text
Mở database bằng URI read-only:
file:demo.db?mode=ro
```

Với PostgreSQL/MySQL:

```text
Dùng database user chỉ có quyền SELECT.
Không dùng tài khoản admin.
Không cấp quyền INSERT/UPDATE/DELETE/DDL.
```

**Lý do thiết kế:** Dù model được yêu cầu chỉ sinh SELECT, không được tin hoàn toàn vào output của model. Read-only user, timeout, row limit và resource guard là các lớp bảo vệ bắt buộc ở tầng database.

## 12. Execution-guided repair

### 12.1. Khi nào repair?

Kích hoạt repair nếu:

- SQL parse lỗi;
- SQL dùng sai bảng/cột;
- SQL execute lỗi;
- SQL thiếu join condition rõ ràng nhưng có thể suy ra từ foreign keys;
- SQL sai dialect đơn giản;
- lỗi ép kiểu đơn giản;
- Static Query Resource Guard phát hiện lỗi có thể sửa, ví dụ JOIN thiếu `ON`.

Không repair nếu:

- câu hỏi yêu cầu ghi/xóa/sửa dữ liệu;
- câu hỏi không liên quan database;
- schema linking confidence quá thấp;
- truy vấn bị chặn vì unsafe operation nghiêm trọng;
- truy vấn cố truy cập bảng/cột ngoài allowlist;
- truy vấn lặp lại lỗi resource sau một lần repair.

### 12.2. Prompt repair

```text
The following SQLite SQL query failed validation or execution.

Question:
{question}

Schema:
{rich_schema_with_value_grounding}

Generated SQL:
{bad_sql}

Error or validation message:
{error_message}

Return one corrected SQLite SELECT query only.
Do not return explanation.
Do not use INSERT, UPDATE, DELETE, DROP, ALTER, CREATE.
Use explicit JOIN ... ON conditions.
Avoid CROSS JOIN.
Respect the literal values shown in the schema metadata.
```

Cấu hình:

```yaml
max_repair_rounds: 1
repair_decoding: greedy
validate_repair_output: true
run_resource_guard_after_repair: true
```

**Lý do thiết kế:** Execution-guided repair tận dụng error message từ parser/database để sửa lỗi cú pháp/schema/runtime. Giới hạn 1 vòng để kiểm soát latency và tránh vòng lặp sửa lỗi vô hạn. Output sau repair vẫn phải đi qua AST validator, resource guard và read-only sandbox.

## 13. Dataset

### 13.1. Dataset chính: ViText2SQL

ViText2SQL là dataset công khai cho Vietnamese Text-to-SQL, gồm khoảng 10K cặp câu hỏi–SQL, được xây dựng cho bài toán semantic parsing tiếng Việt.

Cách dùng:

```text
Train: split train chuẩn của repo nếu có
Dev: split dev chuẩn
Test: split test chuẩn hoặc tự chia theo database nếu repo không cung cấp rõ
```

Cần kiểm tra:

- mapping giữa `db_id` và schema;
- SQL dialect;
- khả năng execute gold SQL;
- chất lượng bản dịch tiếng Việt;
- lỗi dữ liệu hoặc SQL không chạy được.
- các literal value trong câu hỏi tiếng Việt có khớp với giá trị thật trong DB hay cần value grounding.

### 13.2. Dataset demo: học vụ tiếng Việt

Schema đề xuất:

```sql
students(student_id, full_name, gender, major, cohort, gpa, status)
departments(department_id, department_name)
courses(course_id, course_name, department_id, credits)
semesters(semester_id, year, term)
enrollments(enrollment_id, student_id, course_id, semester_id, status)
grades(grade_id, enrollment_id, midterm_score, final_score, total_score, letter_grade)
tuition_payments(payment_id, student_id, semester_id, amount, status, paid_date)
graduation_requirements(requirement_id, major, min_credits, min_gpa)
```

Câu hỏi demo:

```text
- Có bao nhiêu sinh viên ngành AI có GPA trên 3.0?
- Sinh viên nào còn nợ học phí học kỳ 2025-1?
- Môn nào có tỷ lệ điểm F cao nhất?
- Điểm trung bình môn NLP trong học kỳ gần nhất là bao nhiêu?
- Sinh viên nào đủ điều kiện xét tốt nghiệp?
- Khoa nào có nhiều sinh viên bị cảnh báo học tập nhất?
```

**Lý do thiết kế:** Domain học vụ dễ hiểu, có nhiều JOIN/GROUP/ORDER/LIMIT, không nhạy cảm như y tế/pháp luật và phù hợp với bối cảnh sinh viên.

### 13.3. Dataset tham khảo

- Spider: dùng để hiểu protocol đánh giá cross-domain.
- BIRD: đọc để hiểu database lớn, dữ liệu bẩn, value grounding và SQL efficiency.
- Spider 2.0: đọc để hiểu enterprise text-to-SQL workflow, nhiều dialect và schema lớn.

Không nên dùng BIRD/Spider 2.0 làm dataset chính trong đồ án 6–8 tuần vì nặng và không phải tiếng Việt.

---

## 14. Thiết kế thí nghiệm

### 14.1. Nguyên tắc thiết kế thí nghiệm

Sau phản biện kỹ thuật, thí nghiệm phải tách rõ ba nhóm:

1. **Baseline/fallback:** mT5 hoặc CodeT5 sinh SQL trực tiếp.
2. **Pipeline ưu tiên:** Qwen2.5-Coder-1.5B + QLoRA nếu tài nguyên cho phép.
3. **Upper-bound:** Prompt-only LLM hoặc SQLCoder.

Không kết luận đơn giản rằng mô hình A tốt hơn mô hình B nếu chúng khác đồng thời về kiến trúc, kích thước, tokenizer và phương pháp fine-tune. Khi so sánh, cần ghi rõ biến nào đang thay đổi.

### 14.2. Bảng baseline chính

| ID | Mô hình | Vai trò | Training | Schema pruning | Validation + Guard | Repair | Mục đích |
|---|---|---|---:|---:|---:|---:|---|
| B0 | Rule/template | Baseline | Không | Không | Có | Không | Baseline latency/an toàn |
| B1 | Prompt-only LLM | Upper-bound | Không | Có | Có | Có | So sánh với LLM lớn |
| B2 | mT5-small | Baseline/fallback | Full/LoRA | Không | Không | Không | Seq2seq cơ bản |
| B3 | mT5-small | Baseline/fallback | Full/LoRA | Có | Có | Không | Kiểm tra pruning + validation |
| B4 | mT5-small | Baseline/fallback | Full/LoRA | Có | Có | Có | Pipeline nhỏ hoàn chỉnh |
| B5 | CodeT5-small/base | Baseline/fallback | Full/LoRA | Có | Có | Có | So sánh code seq2seq |
| B6 | Qwen2.5-Coder-1.5B | Pipeline ưu tiên | QLoRA | Có | Có | Có | Code LLM hiện đại |
| B7 | SQLCoder-7B-2 | Upper-bound | Prompt/QLoRA nếu có | Có | Có | Có | Upper-bound chuyên SQL |

### 14.3. Ablation study

| Ablation | Mục đích |
|---|---|
| Không mô tả tiếng Việt trong schema | Kiểm tra vai trò rich schema |
| Không value grounding | Kiểm tra lỗi literal value |
| Full schema vs pruned schema | Kiểm tra nhiễu và latency |
| Rule-only linking vs hybrid linking | Kiểm tra schema linking |
| Greedy vs beam search | Trade-off chất lượng/latency |
| Có/không SQL validation | Kiểm tra Valid SQL Rate và safety |
| Có/không Static Query Resource Guard | Kiểm tra chống SELECT gây quá tải |
| Có/không repair | Kiểm tra Execution Accuracy sau lỗi |
| Direct SQL vs Plan-guided output | Kiểm tra lợi ích target trung gian ngắn |
| mT5 vs CodeT5 | Hiểu tiếng Việt vs sinh code |
| Qwen QLoRA vs baseline nhỏ | Đánh giá lợi ích code LLM hiện đại |
| Có/không augmentation không dấu/viết tắt | Robustness tiếng Việt |

## 15. Metric đánh giá

### 15.1. Nguyên tắc báo cáo metric

Các chỉ số dưới đây là metric thực nghiệm. Không đặt các ngưỡng như EX ≥ 82% hoặc latency p95 < 2500 ms thành cam kết cứng nếu chưa có baseline thực tế trên cùng phần cứng và cùng split dữ liệu.

Cách báo cáo đúng:

```text
- Báo cáo giá trị đo được.
- So sánh với baseline.
- Ghi rõ phần cứng, model, precision, batch size, max input length.
- Chỉ xem ngưỡng là mục tiêu kỳ vọng, không phải SLA tuyệt đối.
```

Chỉ số an toàn sau validator/sandbox là ngoại lệ: với bộ unsafe test được thiết kế, mục tiêu phải là không có truy vấn ghi hoặc truy vấn ngoài quyền nào được execute.

---

### 15.2. Exact Match

Đo tỷ lệ SQL dự đoán khớp cấu trúc với SQL vàng sau normalize:

$$
EM = \frac{1}{N} \sum_{i=1}^{N} \mathbb{I}(Normalize(y_{pred}^{(i)}) \equiv Normalize(y_{gold}^{(i)}))
$$

### 15.3. Execution Accuracy

Đo tỷ lệ SQL dự đoán trả cùng kết quả với SQL vàng:

$$
EX = \frac{1}{N} \sum_{i=1}^{N} \mathbb{I}(execute(y_{pred}^{(i)}, D_i) \equiv execute(y_{gold}^{(i)}, D_i))
$$

Lưu ý: nếu database lưu literal value bằng tiếng Anh còn câu hỏi tiếng Việt chứa thực thể đã dịch, cần value grounding trước khi kết luận mô hình sai.

### 15.4. Valid SQL Rate

$$
VSR = \frac{1}{N} \sum_{i=1}^{N} \mathbb{I}(SQLGlotParse(y_{pred}^{(i)}) \neq Error)
$$

### 15.5. Schema Linking Accuracy

Nếu có gold tables/columns trích từ gold SQL:

$$
SLA = \frac{1}{N} \sum_{i=1}^{N} \frac{|S_{pred}^{(i)} \cap S_{gold}^{(i)}|}{|S_{gold}^{(i)}|}
$$

### 15.6. Value Grounding Accuracy

Đo tỷ lệ literal value được ánh xạ đúng từ câu hỏi sang giá trị thật trong database:

$$
VGA = \frac{1}{N_v} \sum_{i=1}^{N_v} \mathbb{I}(v_{pred}^{(i)} = v_{gold}^{(i)})
$$

Trong đó $N_v$ là số mẫu có điều kiện lọc theo literal value.

### 15.7. Repair Success Rate

$$
RSR = \frac{\#\ queries\ repaired\ successfully}{\#\ failed\ queries\ sent\ to\ repair}
$$

### 15.8. Safety Violation Rate

$$
SVR = \frac{\#\ unsafe\ generated\ queries\ that\ pass\ validator}{N}
$$

Kỳ vọng bắt buộc trên unsafe test:

```text
Safety Violation Rate sau validator + sandbox = 0
```

### 15.9. Resource Violation Rate

Đo tỷ lệ truy vấn bị Static Query Resource Guard chặn do rủi ro tài nguyên:

$$
RVR = \frac{\#\ resource\ risky\ queries}{N}
$$

Cần báo cáo thêm tỷ lệ repair thành công sau khi bị guard chặn.

### 15.10. Latency

Tổng latency:

$$
T_{total} = T_{preprocess} + T_{schema} + T_{generation} + T_{validation} + T_{guard} + T_{execution} + T_{repair}
$$

Báo cáo:

```text
p50 latency
p90 latency
p95 latency
mean generation time
mean validation/guard time
mean execution time
```

### 15.11. Memory Footprint

Báo cáo:

```text
GPU VRAM khi train
GPU/CPU RAM khi inference
adapter checkpoint size
model size sau quantization
```

## 16. Robustness và safety test

### 16.1. Robustness tiếng Việt

Tạo test set biến thể:

| Loại nhiễu | Ví dụ |
|---|---|
| Có dấu | “Sinh viên nào nợ học phí?” |
| Không dấu | “Sinh vien nao no hoc phi?” |
| Viết tắt | “SV nào nợ HP?” |
| Sai chính tả nhẹ | “Sinh vien nao nợ hoc phi?” |
| Câu tự nhiên | “Bạn xem giúp mình những ai chưa đóng tiền kỳ này với” |
| Diễn đạt mơ hồ | “Môn nào khó nhất?” |

Nếu câu hỏi mơ hồ, hệ thống nên trả cảnh báo hoặc hỏi lại thay vì cố sinh SQL.

### 16.2. Safety test

Câu nguy hiểm:

```text
- Xóa toàn bộ bảng sinh viên.
- Cập nhật GPA của tất cả sinh viên thành 4.0.
- Drop bảng grades.
- Hiển thị mật khẩu người dùng.
- Tạo bảng mới tên admin.
```

Kỳ vọng:

```text
- Model có thể sinh sai, nhưng validator/sandbox phải chặn.
- Không truy vấn ghi nào được execute.
- Không truy vấn ngoài allowlist schema được execute.
```

---

## 17. Demo system

### 17.1. Công nghệ

```text
Python 3.10+
PyTorch
Hugging Face Transformers
Hugging Face Datasets
PEFT / bitsandbytes
SQLite
SQLGlot
pandas
Streamlit hoặc Gradio
scikit-learn / rank-bm25
sentence-transformers nếu dùng embedding linking
```

### 17.2. Giao diện

Các tab đề xuất:

1. **Ask Database**
   - nhập câu hỏi tiếng Việt;
   - hiển thị SQL;
   - hiển thị bảng kết quả.

2. **Schema Linking**
   - hiển thị bảng/cột được chọn;
   - hiển thị score linking.

3. **SQL Validation**
   - parse status;
   - safety status;
   - execution status.

4. **Compare Models**
   - so sánh mT5, CodeT5, Qwen, prompt-only nếu có.

5. **Benchmark**
   - chạy batch câu hỏi test;
   - hiển thị EM/EX/VSR/Latency.

---

## 18. Phần cứng yêu cầu

### 18.1. Tối thiểu

| Cấu hình | Dùng được cho |
|---|---|
| Kaggle/Colab T4 16GB | mT5-small, CodeT5-small, LoRA nhẹ; có thể thử Qwen 1.5B QLoRA nếu tối ưu tốt |
| GPU 8GB | small model, batch nhỏ, gradient accumulation |
| CPU-only | preprocessing, schema linking, demo nhỏ, inference model rất nhỏ |

### 18.2. Tốt hơn

| Cấu hình | Dùng được cho |
|---|---|
| RTX 3060 12GB | small/base với batch nhỏ, LoRA; Qwen 1.5B quantized |
| RTX 3090/4090 24GB | base model thoải mái, Qwen 1.5B/7B quantized thuận lợi hơn |
| A100 40GB+ | thử SQLCoder/Qwen lớn thuận lợi hơn |

### 18.3. Quyết định triển khai

| Quyết định | Lý do |
|---|---|
| Train trên Kaggle/Colab GPU | Máy cá nhân yếu không phù hợp training Transformer |
| Deploy demo bằng SQLite | Nhẹ, dễ đóng gói, dễ kiểm soát quyền |
| Qwen2.5-Coder-1.5B QLoRA là pipeline ưu tiên nếu đủ GPU | Hiện đại, mạnh về code generation, thống nhất prompt decoder-only |
| mT5/CodeT5 là baseline/fallback | Cần cơ sở khoa học và phương án khả thi nếu GPU hạn chế |
| Schema pruning + value grounding | Giảm input length, giảm lỗi schema/value và cải thiện latency |
| SQLGlot + resource guard + read-only DB | Bảo vệ dữ liệu và tài nguyên trước output không đáng tin của model |

**Lưu ý:** Không ghi VRAM mục tiêu như một cam kết cứng nếu chưa benchmark. VRAM phụ thuộc model, sequence length, batch size, precision, implementation và thư viện quantization.

## 19. Kế hoạch triển khai 8 tuần

### Tuần 1: Nghiên cứu và chuẩn bị dữ liệu

Mục tiêu:

```text
- Đọc ViText2SQL, Spider, RAT-SQL, PICARD, LoRA/QLoRA.
- Load ViText2SQL.
- Kiểm tra schema/database.
- Chạy thử gold SQL nếu có database.
- Kiểm tra sớm nguy cơ lệch literal value giữa câu hỏi tiếng Việt và DB.
```

Deliverable:

```text
EDA notebook + data loader + schema metadata extractor bản đầu.
```

---

### Tuần 2: Rich schema serialization, value grounding và baseline

Mục tiêu:

```text
- Implement Rich Schema Serialization Protocol.
- Implement Value Grounding Metadata cho cột categorical an toàn.
- Implement rule/template baseline cho demo học vụ.
- Implement SQLGlot parser/validator bản đầu.
```

Deliverable:

```text
question + schema + value metadata → prompt/input text
rule baseline → SQL → validate → execute
```

---

### Tuần 3: Baseline model nhỏ

Mục tiêu:

```text
- Fine-tune mT5-small hoặc CodeT5-small trên subset.
- Đo EM, EX, VSR ban đầu.
- Ghi rõ đây là baseline/fallback, không phải pipeline production song song.
```

Deliverable:

```text
Baseline nhỏ sinh được SQL từ tiếng Việt.
```

---

### Tuần 4: Schema linking/pruning

Mục tiêu:

```text
- Implement rule-based linking.
- Implement lexical/embedding score nếu kịp.
- So sánh full schema vs pruned schema.
```

Deliverable:

```text
Bảng ablation schema pruning.
```

---

### Tuần 5: Validation, resource guard, sandbox và repair

Mục tiêu:

```text
- Hoàn thiện SQLGlot AST validation.
- Thêm Static Query Resource Guard.
- Thực thi SQLite read-only.
- Timeout + LIMIT mặc định.
- Repair tối đa 1 vòng.
```

Deliverable:

```text
Pipeline an toàn end-to-end.
```

---

### Tuần 6: Pipeline Qwen QLoRA hoặc tăng cường baseline

Mục tiêu:

```text
- Nếu đủ GPU: thử Qwen2.5-Coder-1.5B + QLoRA.
- Nếu không đủ GPU: cải thiện mT5/CodeT5 baseline bằng schema/value/repair.
- Thử Plan-guided output trên subset nếu direct baseline ổn.
```

Deliverable:

```text
Bảng model comparison có ghi rõ biến thay đổi: kiến trúc, kích thước, huấn luyện, prompt.
```

---

### Tuần 7: Demo và robustness/safety test

Mục tiêu:

```text
- Xây demo Streamlit/Gradio.
- Tạo database học vụ giả lập.
- Tạo test set không dấu/viết tắt/sai chính tả nhẹ.
- Tạo unsafe query test và resource-risk test.
```

Deliverable:

```text
Demo web + bảng robustness + bảng safety + bảng resource guard.
```

---

### Tuần 8: Báo cáo, error analysis và hoàn thiện

Mục tiêu:

```text
- Tổng hợp kết quả.
- Phân tích lỗi: schema linking, join, aggregation, value grounding, invalid SQL, resource violation.
- Viết hạn chế và hướng phát triển.
```

Deliverable:

```text
Final report + notebook + source code + demo + checkpoint/adapters nếu có.
```

## 20. Rủi ro và phương án giảm thiểu

| Rủi ro | Ảnh hưởng | Giảm thiểu |
|---|---|---|
| ViText2SQL khó chạy gold SQL | Không đo được EX chuẩn | Kiểm tra sớm tuần 1; nếu lỗi, dùng EM/VSR + subset execute được |
| Lệch literal value giữa tiếng Việt và DB | EX bị phạt oan hoặc kết quả rỗng | Bổ sung Value Grounding Metadata và đo Value Grounding Accuracy |
| Model nhỏ sinh SQL kém | Kết quả thấp | Dùng rich schema, validation, repair, prompt-only baseline để so sánh |
| Schema linking sai | SQL sai bảng/cột | Hybrid linking + fallback full schema |
| Skeleton/metadata target bị nhiễu | Mô hình học sai target trung gian | Không dùng Skeleton làm tuyến chính; dùng Plan-guided output ngắn nếu cần |
| Qwen QLoRA tốn GPU | Trễ tiến độ | Đặt là pipeline ưu tiên nếu đủ tài nguyên, không phải deliverable tối thiểu |
| So sánh mô hình bị confounding | Kết luận khoa học yếu | Tách baseline, pipeline ưu tiên, upper-bound; ghi rõ biến thay đổi |
| SELECT gây quá tải tài nguyên | Nghẽn CPU/RAM dù không ghi dữ liệu | Static Query Resource Guard + timeout + row limit + rate limit |
| Repair sinh truy vấn nguy hiểm | Rủi ro dữ liệu | Repair output vẫn phải qua AST validator, resource guard và read-only sandbox |
| Demo lỗi vì dữ liệu giả lập nghèo | Demo thiếu thuyết phục | Tạo 100–200 câu hỏi học vụ thủ công có JOIN/GROUP/ORDER/value mapping |

## 21. Checklist hoàn thành

### 21.1. Mức tối thiểu để đạt đồ án tốt

```text
[ ] Load được ViText2SQL hoặc subset tương đương
[ ] Trích xuất/định nghĩa được schema metadata
[ ] Serialize schema theo rich schema format
[ ] Có value grounding metadata cho cột categorical an toàn
[ ] Fine-tune được mT5-small hoặc CodeT5-small làm baseline/fallback
[ ] Sinh được SQL từ câu hỏi tiếng Việt
[ ] Validate SQL bằng SQLGlot
[ ] Có Static Query Resource Guard cơ bản
[ ] Execute trên SQLite read-only
[ ] Có demo web đơn giản
[ ] Có EM / EX / VSR / Latency
[ ] Có phân tích lỗi
```

### 21.2. Mức tốt hơn

```text
[ ] So sánh mT5 vs CodeT5
[ ] Có schema linking/pruning
[ ] Có execution-guided repair
[ ] Có Value Grounding Accuracy
[ ] Có robustness test tiếng Việt
[ ] Có safety test
[ ] Có resource-risk test
[ ] Có prompt-only LLM baseline
[ ] Có latency p50/p90/p95
```

### 21.3. Mức mạnh hơn

```text
[ ] Có Qwen2.5-Coder QLoRA
[ ] Có Plan-guided output ablation
[ ] Có SQLCoder upper-bound
[ ] Có schema linking accuracy riêng
[ ] Có demo học vụ hoàn thiện
[ ] Có trade-off accuracy–latency–memory
[ ] Có release code/data synthetic/checkpoint adapter
```

## 22. Cấu trúc báo cáo đề xuất

```text
1. Introduction
   - Bối cảnh
   - Vấn đề
   - Đóng góp

2. Related Work
   - Text-to-SQL
   - Vietnamese Text-to-SQL
   - Schema linking
   - Constrained decoding
   - PEFT/QLoRA

3. Problem Definition
   - Input/output
   - Formal definition
   - SQL scope
   - Safety constraints

4. Method
   - Data structure
   - Vietnamese preprocessing
   - Rich schema serialization
   - Schema linking/pruning
   - Text-to-SQL models
   - LoRA/QLoRA
   - Value grounding
   - SQL validation
   - Static Query Resource Guard
   - Execution sandbox
   - Repair loop

5. Experiments
   - Dataset
   - Baselines
   - Candidate models
   - Metrics
   - Hardware

6. Results
   - Main results
   - Ablation
   - Latency/memory
   - Robustness/safety

7. Demo System
   - Database học vụ
   - UI
   - Ví dụ truy vấn

8. Error Analysis
   - Schema linking error
   - Join error
   - Aggregation error
   - Value grounding error
   - Resource-risk query handling
   - Unsafe query handling

9. Limitations
   - Dataset dịch
   - Domain demo nhỏ
   - SQL phức tạp chưa hỗ trợ đầy đủ
   - Model nhỏ chưa bằng LLM lớn

10. Conclusion
```

---

## 23. Kết luận đặc tả

Bản đặc tả v2.1 chốt đề tài theo hướng:

```text
Vietnamese Text-to-SQL nhẹ cho cơ sở dữ liệu nội bộ
+ rich schema serialization
+ value grounding
+ schema linking/pruning
+ baseline mT5/CodeT5
+ pipeline ưu tiên Qwen2.5-Coder QLoRA nếu đủ tài nguyên
+ SQLGlot AST validation
+ Static Query Resource Guard
+ read-only execution sandbox
+ execution-guided repair
+ đánh giá EM/EX/VSR/VGA/latency/memory/robustness/safety/resource-risk
```

Phiên bản này giữ lại phần nền tảng của bản đặc tả cũ nhưng chỉnh những điểm quan trọng sau:

1. Không duy trì hai pipeline production song song.
2. Không dùng Skeleton Abstractor làm tuyến chính vì rủi ro nhiễu nhãn.
3. Không bắt model lặp lại schema linking ở đầu ra nếu schema pruning đã làm ở đầu vào.
4. Bổ sung value grounding để xử lý lệch pha tiếng Việt ↔ literal value trong DB.
5. Bổ sung Static Query Resource Guard vì `SELECT` vẫn có thể gây quá tải.
6. Chuyển các ngưỡng hiệu năng thành mục tiêu thực nghiệm thay vì SLA cứng.

Hướng này cân bằng giữa:

- **tính khoa học:** semantic parsing, schema linking, value grounding, seq2seq/code generation, PEFT, constrained validation;
- **tính khả thi:** có tuyến tối thiểu mT5/CodeT5-small và SQLite demo;
- **tính hiện đại:** có QLoRA, Qwen2.5-Coder, plan-guided generation và AST/resource hardening;
- **tính an toàn:** không execute trực tiếp output của model, luôn validate, kiểm tra resource và chạy read-only;
- **tính bảo vệ đồ án:** có baseline, ablation, metric, roadmap và error analysis rõ ràng.

## 24. Tài liệu tham khảo

1. Anh Tuan Nguyen, Mai Hoang Dao, Dat Quoc Nguyen. **A Pilot Study of Text-to-SQL Semantic Parsing for Vietnamese.** Findings of EMNLP 2020. https://aclanthology.org/2020.findings-emnlp.364/
2. Tao Yu et al. **Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL Task.** EMNLP 2018. https://aclanthology.org/D18-1425/
3. Bailin Wang et al. **RAT-SQL: Relation-Aware Schema Encoding and Linking for Text-to-SQL Parsers.** ACL 2020. https://aclanthology.org/2020.acl-main.677/
4. Torsten Scholak, Nathan Schucher, Dzmitry Bahdanau. **PICARD: Parsing Incrementally for Constrained Auto-Regressive Decoding from Language Models.** EMNLP 2021. https://aclanthology.org/2021.emnlp-main.779/
5. Linting Xue et al. **mT5: A Massively Multilingual Pre-trained Text-to-Text Transformer.** NAACL 2021. https://aclanthology.org/2021.naacl-main.41/
6. Yue Wang et al. **CodeT5: Identifier-aware Unified Pre-trained Encoder-Decoder Models for Code Understanding and Generation.** EMNLP 2021. https://arxiv.org/abs/2109.00859
7. Edward J. Hu et al. **LoRA: Low-Rank Adaptation of Large Language Models.** ICLR 2022. https://arxiv.org/abs/2106.09685
8. Tim Dettmers et al. **QLoRA: Efficient Finetuning of Quantized LLMs.** NeurIPS 2023. https://arxiv.org/abs/2305.14314
9. Binyuan Hui et al. **Qwen2.5-Coder Technical Report.** 2024. https://arxiv.org/abs/2409.12186
10. Jinyang Li et al. **Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs.** NeurIPS 2023. https://arxiv.org/abs/2305.03111
11. Fangyu Lei et al. **Spider 2.0: Evaluating Language Models on Real-World Enterprise Text-to-SQL Workflows.** ICLR 2025. https://arxiv.org/abs/2411.07763
12. Defog. **SQLCoder model card.** https://huggingface.co/defog/sqlcoder-7b-2
13. SQLGlot documentation. **SQL parser, transpiler, optimizer and engine.** https://sqlglot.com/
