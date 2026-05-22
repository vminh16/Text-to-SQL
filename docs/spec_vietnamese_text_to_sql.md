# Đặc tả dự án: Vietnamese Text-to-SQL nhẹ cho hệ thống hỏi đáp cơ sở dữ liệu nội bộ

**Tên đề tài đề xuất:**  
**Xây dựng hệ thống Text-to-SQL tiếng Việt có kiểm chứng truy vấn cho hỏi đáp cơ sở dữ liệu nội bộ trên phần cứng hạn chế**

**Tên tiếng Anh đề xuất:**  
**Lightweight Vietnamese Text-to-SQL for Internal Database Question Answering with Schema Linking, PEFT/LoRA and Execution-guided Validation**

**Phiên bản:** 1.0  
**Ngày:** 2026-05-19  
**Phạm vi:** Đồ án NLP bậc đại học/cao học, thời lượng 6–8 tuần, nhóm 2–3 người.

---

## 1. Tóm tắt đề tài

Đề tài xây dựng một hệ thống cho phép người dùng hỏi cơ sở dữ liệu bằng tiếng Việt tự nhiên, sau đó hệ thống tự động sinh câu lệnh SQL, kiểm tra tính hợp lệ, thực thi trên cơ sở dữ liệu chỉ-đọc, và trả lại kết quả dưới dạng bảng kèm câu giải thích ngắn.

Ví dụ:

```text
Câu hỏi:
"Sinh viên ngành AI nào có GPA trên 3.2 và chưa nợ học phí?"
```

Hệ thống sinh SQL:

```sql
SELECT s.student_id, s.full_name, s.gpa
FROM students AS s
JOIN tuition_payments AS t
  ON s.student_id = t.student_id
WHERE s.major = 'AI'
  AND s.gpa > 3.2
  AND t.status = 'paid';
```

Sau đó hệ thống thực thi truy vấn và trả về bảng kết quả.

Điểm trọng tâm của đề tài không phải là “prompt ChatGPT viết SQL”, mà là nghiên cứu một pipeline Text-to-SQL có kiểm soát:

```text
Câu hỏi tiếng Việt
→ nhận diện bảng/cột liên quan
→ mã hóa schema vào ngữ cảnh
→ mô hình nhỏ sinh SQL
→ kiểm chứng SQL
→ thực thi an toàn
→ trả kết quả
```

Đề tài có tính nghiên cứu vì liên quan đến **semantic parsing**, **schema linking**, **sequence-to-sequence generation**, **fine-tuning mô hình sinh mã nguồn**, **PEFT/LoRA**, **constrained decoding**, **SQL validation**, **execution-guided repair**, và **tối ưu triển khai trên phần cứng yếu**.

---

## 2. Động cơ chọn đề tài

### 2.1. Nhu cầu thực tế

Trong nhiều đơn vị, dữ liệu nghiệp vụ đã được lưu trong cơ sở dữ liệu quan hệ như SQLite, MySQL, PostgreSQL hoặc SQL Server. Tuy nhiên, người dùng văn phòng, giảng viên, nhân viên hành chính hoặc quản lý thường không biết SQL.

Ví dụ người dùng muốn hỏi:

```text
- Có bao nhiêu sinh viên nợ học phí kỳ này?
- Môn nào có tỷ lệ trượt cao nhất trong học kỳ vừa rồi?
- Sinh viên nào đủ điều kiện xét tốt nghiệp?
- Doanh thu tháng này giảm bao nhiêu so với tháng trước?
- Nhân viên phòng nào nghỉ phép nhiều nhất trong quý này?
```

Nếu không có Text-to-SQL, người dùng phải nhờ người biết cơ sở dữ liệu viết truy vấn thủ công. Điều này tạo ra chi phí vận hành và làm chậm quá trình ra quyết định.

Text-to-SQL giải quyết vấn đề này bằng cách chuyển câu hỏi tự nhiên thành truy vấn có thể thực thi.

---

### 2.2. Vì sao không chỉ dùng ChatGPT?

ChatGPT hoặc các LLM thương mại có thể sinh SQL tốt trong nhiều trường hợp. Tuy nhiên, nếu chỉ prompt một mô hình lớn, đề tài sẽ dễ bị đánh giá là thiếu đóng góp nghiên cứu. Ngoài ra, trong môi trường triển khai thực tế, cách này có các hạn chế:

| Vấn đề | Prompt LLM lớn trực tiếp | Hướng Text-to-SQL chuyên dụng |
|---|---|---|
| Độ trễ | Có thể cao do gọi API/model lớn | Có thể giảm bằng model nhỏ và schema pruning |
| Chi phí | Tốn chi phí gọi API hoặc GPU lớn | Có thể chạy local/server nội bộ |
| Riêng tư dữ liệu | Có thể phải gửi schema/dữ liệu ra ngoài | Có thể chạy trong mạng nội bộ |
| Kiểm soát quyền | Cần ràng buộc rất kỹ | Thiết kế sẵn read-only, SQL validator |
| Độ ổn định | Dễ phụ thuộc prompt/model version | Fine-tune chuyên dụng, có benchmark |
| Đánh giá | Khó tách lỗi prompt và lỗi model | Có metric rõ: Execution Accuracy, Valid SQL Rate |
| Phù hợp máy yếu | Không tốt nếu dùng LLM lớn | Có thể dùng mT5/CodeT5 nhỏ, quantization |

Vì vậy, đề tài không nhằm thay thế toàn bộ ChatGPT, mà nhằm xây một **semantic parser chuyên dụng, nhỏ, an toàn, có thể kiểm chứng và tối ưu cho dữ liệu nội bộ**.

---

### 2.3. Vì sao không chỉ làm RAG?

RAG phù hợp với câu hỏi dựa trên tài liệu văn bản: quy chế, chính sách, luật, hướng dẫn, báo cáo. Text-to-SQL phù hợp với dữ liệu có cấu trúc trong bảng.

Ví dụ:

| Câu hỏi | RAG phù hợp? | Text-to-SQL phù hợp? |
|---|---:|---:|
| “Quy định cảnh báo học tập nằm ở điều nào?” | Có | Không |
| “Có bao nhiêu sinh viên bị cảnh báo học tập kỳ này?” | Không đủ | Có |
| “Điều kiện tốt nghiệp là gì?” | Có | Không |
| “Danh sách sinh viên đủ điều kiện tốt nghiệp là ai?” | Có thể cần văn bản + DB | Có |

Text-to-SQL khác RAG ở chỗ đầu ra trung gian là **chương trình SQL có thể thực thi**, không phải đoạn văn bản evidence. Vì vậy nó kiểm chứng được bằng kết quả chạy thật.

---

## 3. Định nghĩa bài toán

### 3.1. Bài toán tổng quát

Cho:

- Câu hỏi tiếng Việt tự nhiên: `q`
- Lược đồ cơ sở dữ liệu: `S`
- Cơ sở dữ liệu quan hệ: `D`

Cần sinh một truy vấn SQL `y` sao cho:

```text
execute(y, D) = kết quả đúng cho câu hỏi q
```

Dạng ánh xạ:

```text
f(q, S) → y_SQL
```

Trong đó:

- `q`: câu hỏi tiếng Việt.
- `S`: schema gồm bảng, cột, khóa chính, khóa ngoại, kiểu dữ liệu, mô tả cột nếu có.
- `y_SQL`: câu truy vấn SQL hợp lệ.
- `execute(y_SQL, D)`: kết quả thực thi SQL trên cơ sở dữ liệu.

---

### 3.2. Đầu vào

Một instance huấn luyện gồm:

```json
{
  "question": "Sinh viên nào có GPA cao nhất ngành AI?",
  "schema": {
    "students": ["student_id", "full_name", "major", "gpa"],
    "departments": ["department_id", "department_name"]
  },
  "gold_sql": "SELECT full_name FROM students WHERE major = 'AI' ORDER BY gpa DESC LIMIT 1;"
}
```

---

### 3.3. Đầu ra

Hệ thống cần trả về:

```json
{
  "sql": "SELECT full_name FROM students WHERE major = 'AI' ORDER BY gpa DESC LIMIT 1;",
  "result": [
    {"full_name": "Nguyễn Văn A"}
  ],
  "explanation": "Truy vấn lọc sinh viên ngành AI, sắp xếp theo GPA giảm dần và lấy sinh viên đứng đầu.",
  "safety_status": "read_only_validated"
}
```

---

### 3.4. Giới hạn phạm vi SQL

Để phù hợp đồ án và an toàn triển khai, giai đoạn đầu chỉ hỗ trợ:

```text
SELECT
WHERE
GROUP BY
ORDER BY
LIMIT
JOIN
COUNT / AVG / SUM / MIN / MAX
HAVING
nested query đơn giản nếu dataset có
```

Không hỗ trợ hoặc chặn:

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
Stored procedure
Transaction có tác dụng ghi
```

Lý do: hệ thống phục vụ hỏi đáp phân tích dữ liệu, không phải quản trị cơ sở dữ liệu.

---

## 4. Mục tiêu nghiên cứu

### 4.1. Mục tiêu kỹ thuật

1. Xây dựng pipeline Vietnamese Text-to-SQL hoàn chỉnh.
2. Fine-tune mô hình nhỏ hoặc trung bình bằng PEFT/LoRA trên ViText2SQL.
3. Kết hợp schema serialization, schema linking và schema pruning.
4. Kiểm tra SQL bằng parser/validator trước khi thực thi.
5. Hỗ trợ execution-guided repair khi SQL lỗi.
6. Tối ưu inference cho máy yếu hoặc server nội bộ nhỏ.
7. Xây demo web cho cơ sở dữ liệu học vụ giả lập.

---

### 4.2. Mục tiêu nghiên cứu

Các câu hỏi nghiên cứu chính:

```text
RQ1. Fine-tune mô hình nhỏ như mT5/CodeT5 có đủ khả năng sinh SQL tiếng Việt trên ViText2SQL không?

RQ2. Schema linking và schema pruning có cải thiện Execution Accuracy so với nạp toàn bộ schema không?

RQ3. PEFT/LoRA có đạt hiệu năng gần full fine-tuning nhưng giảm chi phí huấn luyện không?

RQ4. SQL validation và execution-guided repair có làm tăng tỷ lệ SQL hợp lệ và Execution Accuracy không?

RQ5. Mô hình chuyên dụng nhỏ có thể cạnh tranh với prompt LLM lớn trong bối cảnh latency thấp, dữ liệu nội bộ và phần cứng hạn chế không?
```

---

## 5. Đóng góp dự kiến

Không nên tuyên bố:

```text
"Đề tài phát minh Text-to-SQL."
```

Vì Text-to-SQL là hướng nghiên cứu lâu đời, đã có các benchmark lớn như Spider, BIRD và nhiều mô hình mạnh.

Nên định vị đóng góp như sau:

1. **Xây dựng hệ thống Vietnamese Text-to-SQL hoàn chỉnh**, không chỉ benchmark mô hình rời rạc.
2. **So sánh nhiều candidate mô hình**: mT5, CodeT5, SQLCoder, LLM prompting.
3. **Tập trung vào triển khai tài nguyên thấp**, phù hợp máy văn phòng hoặc server nội bộ nhỏ.
4. **Kết hợp schema linking, schema pruning, SQL validation và execution-guided repair**.
5. **Đánh giá đa chiều**, gồm độ đúng SQL, độ đúng kết quả, latency, bộ nhớ, tỷ lệ SQL lỗi và an toàn truy vấn.
6. **Demo trên domain học vụ tiếng Việt**, gần với nhu cầu thực tế.

---

## 6. Cơ sở lý thuyết cần nghiên cứu

### 6.1. Semantic Parsing

Semantic parsing là bài toán chuyển ngôn ngữ tự nhiên thành biểu diễn hình thức có thể thực thi. Trong đề tài này, biểu diễn hình thức là SQL.

```text
Natural language question → SQL program
```

Điểm khó là câu hỏi tự nhiên mơ hồ, còn SQL yêu cầu chính xác tuyệt đối về bảng, cột, điều kiện lọc, phép nối và phép tổng hợp.

Ví dụ:

```text
"môn nào khó nhất"
```

Câu này có thể hiểu là:

```text
- môn có điểm trung bình thấp nhất
- môn có tỷ lệ trượt cao nhất
- môn có nhiều sinh viên rút học nhất
```

Vì vậy hệ thống cần thiết kế cơ chế hỏi lại hoặc quy ước rõ cách diễn giải trong domain.

---

### 6.2. Sequence-to-Sequence Learning

Nhiều mô hình Text-to-SQL hiện đại xem bài toán như seq2seq:

```text
Input sequence:
question + schema

Output sequence:
SQL
```

Mô hình encoder–decoder như T5, mT5, CodeT5 phù hợp vì chúng sinh output tuần tự theo token.

---

### 6.3. Schema Linking

Schema linking là phần cực kỳ quan trọng trong Text-to-SQL. Nó liên kết từ trong câu hỏi với bảng/cột/giá trị trong database.

Ví dụ:

```text
"sinh viên" → bảng students
"GPA" → cột students.gpa
"ngành AI" → cột students.major = 'AI'
"nợ học phí" → tuition_payments.status = 'unpaid'
```

Nếu schema linking sai, SQL gần như chắc chắn sai dù mô hình sinh cú pháp đúng.

Các dạng linking:

| Loại linking | Ví dụ |
|---|---|
| Table linking | “sinh viên” → `students` |
| Column linking | “điểm trung bình” → `gpa` hoặc `AVG(score)` |
| Value linking | “AI” → `major = 'AI'` |
| Relation linking | “đã đăng ký môn” → join `students` với `enrollments` |
| Aggregation linking | “bao nhiêu” → `COUNT(*)` |

---

### 6.4. Schema Serialization

Mô hình seq2seq không đọc trực tiếp database object, nên cần biến schema thành text.

Ví dụ format đơn giản:

```text
question: Sinh viên ngành AI nào có GPA trên 3.2?

schema:
table students columns student_id, full_name, major, gpa
table tuition_payments columns payment_id, student_id, semester_id, amount, status
foreign keys:
tuition_payments.student_id = students.student_id
```

Format tốt phải:

- nhất quán;
- ngắn gọn;
- giữ đủ thông tin khóa chính/khóa ngoại;
- có mô tả tiếng Việt nếu tên cột tiếng Anh khó hiểu;
- không vượt quá context length của model.

---

### 6.5. Schema Pruning / Schema Retrieval

Nếu database có nhiều bảng và nhiều cột, đưa toàn bộ schema vào mô hình sẽ làm input dài, chậm và nhiễu. Schema pruning chọn ra những bảng/cột liên quan nhất trước khi sinh SQL.

Ví dụ:

```text
Câu hỏi:
"Có bao nhiêu sinh viên nợ học phí kỳ này?"

Relevant schema:
students, tuition_payments, semesters
```

Không cần đưa các bảng như `library_books`, `clubs`, `dormitory`.

Cách làm:

1. BM25 giữa câu hỏi và mô tả bảng/cột.
2. Embedding similarity giữa câu hỏi và schema item.
3. Rule-based dictionary tiếng Việt.
4. Hybrid scoring.
5. Rerank bằng cross-encoder hoặc model nhỏ.

---

### 6.6. Code Generation và SQL Grammar

SQL là ngôn ngữ có cú pháp chặt chẽ. Khác với sinh văn bản tự nhiên, chỉ cần sai dấu phẩy, sai tên cột, thiếu JOIN hoặc dùng sai aggregation là truy vấn hỏng.

Các lỗi thường gặp:

```text
- Sai tên bảng/cột.
- Thiếu điều kiện join.
- Dùng COUNT thay vì AVG.
- Dùng WHERE thay vì HAVING.
- GROUP BY thiếu cột.
- Sinh SQL không parse được.
- SQL chạy được nhưng logic sai.
```

Vì vậy cần thêm validator và execution feedback.

---

### 6.7. PEFT/LoRA

Full fine-tuning cập nhật toàn bộ tham số mô hình, tốn GPU memory và dung lượng checkpoint. PEFT chỉ cập nhật một phần nhỏ tham số bổ sung.

LoRA đóng băng trọng số gốc và chèn các ma trận low-rank trainable vào một số lớp tuyến tính của Transformer. Paper LoRA gốc cho biết phương pháp này có thể giảm rất mạnh số tham số cần huấn luyện và chi phí bộ nhớ so với full fine-tuning trong các mô hình lớn. [LoRA paper](https://arxiv.org/abs/2106.09685)

Cần hiểu rõ:

```text
PEFT/LoRA chủ yếu giảm chi phí huấn luyện và dung lượng adapter.
Nó không tự động làm inference nhanh hơn nhiều.
Muốn inference nhanh cần model nhỏ, quantization, schema pruning, caching và triển khai hợp lý.
```

---

### 6.8. Constrained Decoding

Mô hình sinh token tự do có thể tạo SQL không hợp lệ. Constrained decoding giới hạn không gian sinh để tránh token không hợp lệ.

PICARD là một hướng quan trọng: dùng incremental parsing để loại bỏ token không hợp lệ trong quá trình decode, giúp mô hình T5 sinh SQL hợp lệ hơn. [PICARD](https://aclanthology.org/2021.emnlp-main.779/)

Trong đồ án, có thể chưa cần tái hiện đầy đủ PICARD. Bản khả thi hơn:

```text
- sinh SQL bình thường;
- parse bằng SQLGlot;
- nếu lỗi thì repair;
- nếu truy vấn chứa lệnh ghi thì chặn;
- nếu thiếu LIMIT thì tự thêm LIMIT mặc định cho truy vấn lớn.
```

---

### 6.9. Execution-guided Validation và Repair

Exact string match không đủ vì nhiều SQL khác nhau có thể trả cùng kết quả. Do đó cần chạy SQL để kiểm tra.

Ví dụ hai truy vấn sau có thể tương đương:

```sql
SELECT COUNT(*) FROM students WHERE major = 'AI';
```

```sql
SELECT COUNT(student_id) FROM students WHERE major = 'AI';
```

Execution-guided repair:

```text
1. Mô hình sinh SQL.
2. Validator parse SQL.
3. Nếu có lỗi cú pháp/schema/runtime, lấy error message.
4. Đưa error message + schema + SQL lỗi vào repair module.
5. Sinh lại SQL.
6. Giới hạn số vòng repair để tránh độ trễ.
```

---

### 6.10. Tối ưu triển khai trên phần cứng yếu

Các kỹ thuật cần nghiên cứu:

| Kỹ thuật | Tác dụng |
|---|---|
| Model nhỏ | Giảm RAM, giảm latency |
| Quantization INT8/4-bit | Giảm bộ nhớ inference |
| Schema pruning | Giảm độ dài input |
| Cache schema embedding | Không tính lại embedding schema |
| Cache query phổ biến | Trả lời nhanh câu hỏi lặp |
| Beam size nhỏ | Sinh nhanh hơn |
| Greedy decoding | Nhanh nhất nhưng có thể giảm chất lượng |
| Server nội bộ | Máy yếu chỉ chạy giao diện |
| Read-only DB user | Giảm rủi ro an toàn |

---

## 7. Dataset

### 7.1. Dataset chính: ViText2SQL

**ViText2SQL** là dataset công khai cho Vietnamese Text-to-SQL, gồm khoảng 10K cặp câu hỏi–SQL. Bài báo gốc được công bố tại Findings of EMNLP 2020 dưới tên *A Pilot Study of Text-to-SQL Semantic Parsing for Vietnamese*. Repository mô tả ViText2SQL là dataset cho Vietnamese Text-to-SQL semantic parsing với khoảng 10K question-SQL pairs. [GitHub ViText2SQL](https://github.com/VinAIResearch/ViText2SQL), [ACL Anthology](https://aclanthology.org/2020.findings-emnlp.364/)

Lý do chọn:

- Có tiếng Việt.
- Có SQL ground truth.
- Phù hợp trực tiếp với bài toán.
- Dựa trên Spider nên có nhiều database/schema.
- Có thể đánh giá bằng Exact Match và Execution Accuracy.

Hạn chế:

- Được tạo bằng cách dịch Spider sang tiếng Việt, nên có thể chưa phản ánh hoàn toàn câu hỏi tiếng Việt tự nhiên trong doanh nghiệp.
- Domain đa dạng nhưng không tập trung vào một nghiệp vụ nội bộ cụ thể.
- Cần kiểm tra chất lượng split và compatibility với evaluation script.

Cách dùng:

```text
Train: ViText2SQL train
Dev: ViText2SQL dev
Test: ViText2SQL test nếu có hoặc tạo split chuẩn theo repo
```

---

### 7.2. Dataset nền tảng: Spider

Spider là benchmark Text-to-SQL phức tạp, cross-domain, gồm 10.181 câu hỏi, 5.693 SQL query, 200 database và 138 domain. Spider yêu cầu mô hình tổng quát hóa sang schema mới, vì train/test tách database khác nhau. [Spider website](https://yale-lily.github.io/spider)

Lý do cần đọc:

- ViText2SQL dựa trên Spider.
- Evaluation protocol của Spider là chuẩn quan trọng.
- Nhiều paper Text-to-SQL báo cáo kết quả trên Spider.

---

### 7.3. Dataset thực tế hơn: BIRD

BIRD là benchmark Text-to-SQL thực tế hơn, có hơn 12.751 question-SQL pairs, 95 database, tổng kích thước 33.4 GB và hơn 37 domain. [BIRD](https://bird-bench.github.io/)

Không cần dùng BIRD cho bản đầu tiên vì nặng và chủ yếu tiếng Anh. Tuy nhiên nên đọc để hiểu vấn đề enterprise Text-to-SQL:

- database lớn;
- dữ liệu bẩn;
- schema phức tạp;
- cần giá trị trong database;
- cần SQL hiệu quả.

---

### 7.4. Benchmark mới: Spider 2.0

Spider 2.0 là evaluation framework gồm 632 workflow Text-to-SQL thực tế từ use case doanh nghiệp, có database lớn, nhiều dialect như BigQuery/Snowflake và schema có thể có hơn 1.000 cột. [Spider 2.0](https://spider2-sql.github.io/)

Không nên dùng Spider 2.0 trong đồ án 6–8 tuần, nhưng nên đưa vào related work để chứng minh Text-to-SQL đang chuyển từ benchmark sạch sang môi trường doanh nghiệp thật.

---

### 7.5. Dataset demo tự xây: Cơ sở dữ liệu học vụ tiếng Việt

Để demo thực tế, nên tự xây một SQLite database nhỏ về học vụ.

Các bảng đề xuất:

```text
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

Lý do chọn domain học vụ:

- Dễ hiểu với người học.
- Có nhiều truy vấn JOIN, GROUP BY, ORDER BY.
- Không nhạy cảm như y tế/pháp luật.
- Dễ tạo dữ liệu giả lập.
- Gần với ứng dụng nội bộ trong trường học.

---

## 8. Candidate mô hình

### 8.1. Nhóm baseline không fine-tune

#### Baseline A: Rule-based / template-based

Dùng dictionary và template SQL cho một số câu hỏi phổ biến.

Ưu điểm:

- rất nhanh;
- chạy tốt trên CPU yếu;
- dễ kiểm soát.

Nhược điểm:

- không tổng quát;
- khó mở rộng;
- không phù hợp câu hỏi đa dạng.

Vai trò: baseline đơn giản để so sánh latency và độ ổn định.

---

#### Baseline B: Prompt-only LLM lớn

Dùng ChatGPT, GPT API, Claude, Gemini hoặc LLM khác để sinh SQL từ prompt.

Ưu điểm:

- mạnh;
- không cần train;
- dễ có demo nhanh.

Nhược điểm:

- phụ thuộc API hoặc GPU lớn;
- khó kiểm soát dữ liệu nội bộ;
- latency/cost cao hơn;
- không phải đóng góp nghiên cứu chính.

Vai trò: upper-bound thực dụng, đồng thời dùng để trả lời câu hỏi “sao không dùng ChatGPT?”.

---

### 8.2. Nhóm mô hình nhỏ/trung bình nên fine-tune

#### Candidate 1: mT5-small / mT5-base

mT5 là biến thể đa ngữ của T5, được pretrain trên mC4 bao phủ 101 ngôn ngữ. [mT5 paper](https://aclanthology.org/2021.naacl-main.41/)

Ưu điểm:

- hiểu tiếng Việt tốt hơn các code model thuần tiếng Anh;
- phù hợp bài toán text-to-text;
- có bản small/base dễ fine-tune.

Nhược điểm:

- không chuyên code/SQL bằng CodeT5 hoặc SQLCoder;
- có thể sinh SQL kém cú pháp hơn code model nếu không fine-tune đủ.

Vai trò khuyến nghị:

```text
Mô hình chính cho tiếng Việt nếu ưu tiên input language understanding.
```

---

#### Candidate 2: CodeT5-small / CodeT5-base

CodeT5 là mô hình encoder–decoder cho code understanding và code generation, dùng identifier-aware pretraining. [CodeT5 paper](https://aclanthology.org/2021.emnlp-main.685/)

Ưu điểm:

- phù hợp sinh mã/truy vấn có cấu trúc;
- mô hình nhỏ/base dễ fine-tune hơn LLM 7B;
- kiến trúc encoder–decoder hợp Text-to-SQL.

Nhược điểm:

- hiểu tiếng Việt có thể yếu hơn mT5;
- cần thử nghiệm để xem input tiếng Việt có gây giảm hiệu năng không.

Vai trò khuyến nghị:

```text
Mô hình chính thứ hai để so sánh với mT5.
```

---

#### Candidate 3: CodeT5+

CodeT5+ là dòng model code LLM mở rộng của Salesforce cho code understanding và generation. Repository chính thức liệt kê CodeT5 và CodeT5+ cho các tác vụ code. [CodeT5 GitHub](https://github.com/salesforce/codet5)

Ưu điểm:

- mạnh hơn CodeT5 cũ;
- có nhiều kích thước.

Nhược điểm:

- một số biến thể lớn hơn sẽ nặng hơn;
- cần kiểm tra tài nguyên trước khi chọn.

Vai trò:

```text
Candidate nâng cấp nếu CodeT5-small/base chưa đủ tốt.
```

---

### 8.3. Nhóm mô hình lớn chuyên code/SQL

#### Candidate 4: SQLCoder-7B-2

SQLCoder là dòng model chuyên natural language to SQL. Model card của `defog/sqlcoder-7b-2` mô tả mục tiêu là giúp người dùng không kỹ thuật hiểu dữ liệu trong SQL database, và khuyến cáo chỉ dùng với quyền read-only. [SQLCoder-7B-2](https://huggingface.co/defog/sqlcoder-7b-2)

Ưu điểm:

- chuyên Text-to-SQL;
- mạnh hơn model nhỏ trong nhiều truy vấn phức tạp;
- phù hợp làm upper-bound.

Nhược điểm:

- 7B vẫn nặng với máy văn phòng;
- input tiếng Việt có thể cần dịch hoặc fine-tune;
- inference local cần quantization/GPU hoặc server.

Vai trò:

```text
Upper-bound baseline hoặc teacher model.
Không nên là model deploy chính trên máy yếu.
```

---

#### Candidate 5: Qwen2.5-Coder

Qwen2.5-Coder là dòng model code có khả năng code generation mạnh, theo technical report được đánh giá trên nhiều benchmark code. [Qwen2.5-Coder technical report](https://arxiv.org/pdf/2409.12186)

Ưu điểm:

- mạnh về code generation;
- có nhiều kích thước;
- một số bản nhỏ có thể chạy quantized.

Nhược điểm:

- không chuyên Text-to-SQL bằng SQLCoder;
- cần kiểm tra giấy phép và tài nguyên.

Vai trò:

```text
Baseline code LLM open-source nếu có GPU/server.
```

---

#### Candidate 6: DeepSeek-Coder

DeepSeek-Coder có nhiều kích thước từ 1B đến 33B, được pretrain trên 2T tokens gồm code và natural language. [DeepSeek-Coder](https://arxiv.org/abs/2401.14196)

Ưu điểm:

- có bản nhỏ 1.3B;
- mạnh về code generation;
- có thể thử với quantization.

Nhược điểm:

- không tối ưu riêng cho SQL tiếng Việt;
- model lớn cần tài nguyên.

Vai trò:

```text
Candidate nâng cấp nếu muốn so sánh model code hiện đại.
```

---

#### Candidate 7: Code Llama

Code Llama là dòng open foundation models for code dựa trên Llama 2, có các kích thước 7B/13B/34B/70B và hỗ trợ code generation/infill. [Code Llama](https://arxiv.org/abs/2308.12950)

Ưu điểm:

- mạnh về code;
- có bản instruct;
- nhiều tài liệu triển khai.

Nhược điểm:

- nặng hơn mT5/CodeT5;
- không chuyên SQL tiếng Việt.

Vai trò:

```text
Baseline lớn nếu có server.
```

---

### 8.4. Khuyến nghị chọn model

Bản tối thiểu khả thi:

```text
mT5-small + LoRA
CodeT5-small + LoRA
Prompt-only LLM baseline
SQL validator
SQLite demo
```

Bản tốt cho báo cáo:

```text
mT5-base + LoRA
CodeT5-base + LoRA
SQLCoder-7B-2 prompting/quantized baseline
Schema linking/pruning
Execution-guided repair
Latency benchmark
```

Bản mạnh nếu có GPU tốt:

```text
mT5-base/full or LoRA
CodeT5-base/full or LoRA
SQLCoder-7B-2 LoRA
Qwen2.5-Coder / DeepSeek-Coder baseline
```

---

## 9. Kiến trúc hệ thống

### 9.1. Kiến trúc tổng quát

```text
User question
    ↓
Vietnamese preprocessing
    ↓
Schema retrieval / schema linking
    ↓
Schema-aware input serialization
    ↓
Text-to-SQL model
    ↓
SQL parser and safety validator
    ↓
Execution on read-only database
    ↓
Optional repair if failed
    ↓
Result table + SQL + explanation
```

---

### 9.2. Module 1: Vietnamese preprocessing

Mục tiêu:

- chuẩn hóa unicode;
- chuẩn hóa dấu câu;
- xử lý viết tắt phổ biến;
- có thể thử bỏ dấu/khôi phục dấu nếu cần robustness.

Ví dụ viết tắt:

```text
sv → sinh viên
hp → học phí hoặc học phần tùy ngữ cảnh
đtb → điểm trung bình
gpa → gpa
```

Quyết định:

```text
Không nên xử lý quá mạnh ở bản đầu vì có thể làm mất nghĩa.
Chỉ chuẩn hóa nhẹ và log lại input gốc.
```

---

### 9.3. Module 2: Schema metadata builder

Từ database SQLite/PostgreSQL, tự động trích xuất:

```text
- tên bảng
- tên cột
- kiểu dữ liệu
- khóa chính
- khóa ngoại
- mô tả cột nếu có
- sample values an toàn nếu cần value linking
```

Ví dụ metadata:

```json
{
  "table": "students",
  "description_vi": "Thông tin sinh viên",
  "columns": [
    {"name": "student_id", "type": "TEXT", "description_vi": "Mã sinh viên"},
    {"name": "full_name", "type": "TEXT", "description_vi": "Họ tên"},
    {"name": "major", "type": "TEXT", "description_vi": "Ngành học"},
    {"name": "gpa", "type": "REAL", "description_vi": "Điểm trung bình tích lũy"}
  ]
}
```

Lý do cần mô tả tiếng Việt:

```text
Tên cột trong database thường là tiếng Anh hoặc viết tắt.
Người dùng hỏi bằng tiếng Việt.
Mô tả tiếng Việt giúp schema linking tốt hơn.
```

---

### 9.4. Module 3: Schema linking và pruning

#### 9.4.1. Rule-based linking

Tạo dictionary:

```text
"sinh viên" → students
"học phí" → tuition_payments
"điểm" → grades
"môn học" → courses
"khoa" → departments
"học kỳ" → semesters
```

Ưu điểm: nhanh, dễ giải thích.

Nhược điểm: không đủ linh hoạt.

---

#### 9.4.2. Embedding-based linking

Mã hóa câu hỏi và mô tả schema bằng sentence embedding đa ngữ. Chọn top-k bảng/cột gần nhất.

Ưu điểm: bắt được diễn đạt tự nhiên.

Nhược điểm: cần embedding model; có thể sai với thuật ngữ chuyên ngành.

---

#### 9.4.3. Hybrid linking

Score cuối:

```text
score = α * lexical_score + β * embedding_score + γ * rule_bonus
```

Khuyến nghị dùng hybrid vì:

```text
Text-to-SQL cần vừa đúng từ khóa bảng/cột, vừa hiểu diễn đạt tự nhiên.
BM25/rule mạnh với thuật ngữ cố định.
Embedding mạnh với paraphrase.
```

---

### 9.5. Module 4: Schema-aware serialization

Format đề xuất:

```text
### Task
Generate a SQLite SQL query from the Vietnamese question.

### Question
Sinh viên ngành AI nào có GPA trên 3.2?

### Database schema
Table students: thông tin sinh viên
- student_id TEXT: mã sinh viên
- full_name TEXT: họ tên sinh viên
- major TEXT: ngành học
- gpa REAL: điểm trung bình tích lũy

Table tuition_payments: thông tin học phí
- student_id TEXT: mã sinh viên
- semester_id TEXT: mã học kỳ
- status TEXT: paid/unpaid

Foreign keys
- tuition_payments.student_id = students.student_id

### SQL
```

Quyết định:

- Dùng tiếng Anh cho lệnh hệ thống nếu model code hiểu tốt hơn.
- Dùng tiếng Việt cho mô tả bảng/cột để khớp câu hỏi.
- Giữ SQL dialect cố định: SQLite cho đồ án.

---

### 9.6. Module 5: Text-to-SQL generator

Hai hướng chính:

#### Hướng seq2seq

```text
mT5 / CodeT5
input: question + schema
output: SQL
```

Training loss:

```text
Cross-entropy trên chuỗi SQL target
```

#### Hướng causal LLM

```text
SQLCoder / Qwen Coder / Code Llama
input: instruction prompt
output: SQL
```

Training bằng LoRA nếu có tài nguyên.

---

### 9.7. Module 6: SQL validator

Dùng SQLGlot hoặc parser tương đương để kiểm tra:

- parse được không;
- chỉ chứa SELECT;
- bảng/cột có tồn tại không;
- không chứa keyword ghi dữ liệu;
- có LIMIT nếu trả về nhiều dòng;
- dialect đúng;
- không có multiple statements nguy hiểm.

SQLGlot là SQL parser, transpiler, optimizer và engine không phụ thuộc thư viện ngoài, hỗ trợ nhiều SQL dialect. [SQLGlot](https://sqlglot.com/)

---

### 9.8. Module 7: Execution sandbox

Thực thi SQL trên:

```text
SQLite read-only connection
hoặc database user chỉ có SELECT privilege
```

Yêu cầu:

```text
- timeout ngắn;
- giới hạn số dòng;
- không cho multiple statements;
- log query;
- không hiển thị thông tin nhạy cảm;
- có allowlist bảng/cột nếu cần.
```

---

### 9.9. Module 8: Execution-guided repair

Nếu SQL lỗi, repair prompt:

```text
The following SQL failed.

Question:
{question}

Schema:
{schema}

Generated SQL:
{sql}

Database error:
{error_message}

Please output a corrected SQLite SELECT query only.
```

Giới hạn:

```text
max_repair_rounds = 1 hoặc 2
```

Lý do: nhiều vòng repair tăng latency và có thể gây loop.

---

### 9.10. Module 9: Explanation generator

Sau khi SQL chạy đúng, hệ thống trả lời:

```text
- SQL đã thực thi;
- bảng kết quả;
- giải thích ngắn;
- cảnh báo nếu kết quả rỗng;
- cảnh báo nếu câu hỏi mơ hồ.
```

Không nên để generator tự bịa diễn giải ngoài kết quả SQL.

---

## 10. Quy trình huấn luyện

### 10.1. Chuẩn bị dữ liệu

Input training example:

```text
question + serialized schema → gold SQL
```

Các bước:

1. Load ViText2SQL.
2. Load database schema tương ứng.
3. Chuẩn hóa SQL target:
   - format lại SQL;
   - thống nhất keyword uppercase/lowercase;
   - thống nhất dialect nếu cần.
4. Tạo schema serialization.
5. Tokenize input và output.
6. Train/dev/test split theo chuẩn dataset.

---

### 10.2. Huấn luyện full fine-tuning

Dùng cho model nhỏ nếu tài nguyên cho phép.

Ưu điểm:

- cập nhật toàn bộ model;
- có thể đạt hiệu năng tốt.

Nhược điểm:

- tốn VRAM;
- checkpoint lớn;
- dễ overfit nếu dataset nhỏ.

---

### 10.3. Huấn luyện PEFT/LoRA

Dùng cho model base/lớn.

Cấu hình gợi ý:

```yaml
lora_r: 8 hoặc 16
lora_alpha: 16 hoặc 32
lora_dropout: 0.05 hoặc 0.1
target_modules:
  - q
  - v
  - k
  - o
  - dense
learning_rate: 1e-4 đến 5e-4 cho adapter
batch_size: tùy GPU
gradient_accumulation: dùng nếu VRAM thấp
```

Lưu ý:

```text
target_modules phụ thuộc kiến trúc model.
Cần kiểm tra tên module thực tế trong Hugging Face model.
```

---

### 10.4. Training objective

Loss chính:

```text
L = CrossEntropy(SQL_tokens_pred, SQL_tokens_gold)
```

Có thể thêm auxiliary loss nếu có thời gian:

```text
- schema item classification loss;
- SQL skeleton loss;
- table/column linking loss.
```

Nhưng bản đầu nên giữ đơn giản.

---

### 10.5. Data augmentation

Có thể thêm:

```text
- paraphrase câu hỏi tiếng Việt;
- viết tắt: sinh viên → sv;
- không dấu;
- sai chính tả nhẹ;
- thay đổi thứ tự từ;
- template hỏi tự nhiên hơn cho domain học vụ.
```

Cần tách augmentation khỏi test set để tránh leak.

---

## 11. Quy trình inference

### 11.1. Inference bình thường

```text
1. Nhận câu hỏi tiếng Việt.
2. Chuẩn hóa nhẹ.
3. Retrieve schema liên quan.
4. Serialize schema.
5. Model sinh SQL.
6. Validate SQL.
7. Nếu valid, execute.
8. Trả kết quả.
```

---

### 11.2. Inference có repair

```text
1. Model sinh SQL lần 1.
2. Parse lỗi hoặc execute lỗi.
3. Tạo repair input.
4. Model sửa SQL.
5. Validate lại.
6. Execute.
7. Nếu vẫn lỗi, trả thông báo không thể trả lời an toàn.
```

---

### 11.3. Từ chối khi không đủ thông tin

Nếu schema retrieval không tìm thấy bảng/cột liên quan hoặc câu hỏi không phải truy vấn dữ liệu, hệ thống nên trả:

```text
"Tôi không tìm thấy bảng hoặc cột phù hợp trong cơ sở dữ liệu để trả lời câu hỏi này."
```

Không nên cố sinh SQL bằng mọi giá.

---

## 12. Thiết kế demo

### 12.1. Tên demo

**Vietnamese Database QA Assistant**

---

### 12.2. Giao diện

Dùng Streamlit hoặc Gradio.

Các tab:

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
   - so sánh mT5, CodeT5, SQLCoder, prompt-only nếu có.

5. **Benchmark**
   - chạy batch câu hỏi test;
   - hiển thị Accuracy/Latency.

---

### 12.3. Output mẫu

```text
Câu hỏi:
"Môn nào có tỷ lệ trượt cao nhất học kỳ 2025-1?"

Schema selected:
courses, enrollments, grades, semesters

Generated SQL:
SELECT c.course_name,
       AVG(CASE WHEN g.letter_grade = 'F' THEN 1.0 ELSE 0.0 END) AS fail_rate
FROM courses c
JOIN enrollments e ON c.course_id = e.course_id
JOIN grades g ON e.enrollment_id = g.enrollment_id
JOIN semesters s ON e.semester_id = s.semester_id
WHERE s.semester_id = '2025-1'
GROUP BY c.course_id, c.course_name
ORDER BY fail_rate DESC
LIMIT 1;

Result:
course_name | fail_rate
NLP         | 0.23
```

---

## 13. Đánh giá

### 13.1. Metric chính

| Metric | Ý nghĩa |
|---|---|
| Exact Match | SQL sinh ra có giống SQL vàng sau normalization không |
| Execution Accuracy | SQL sinh ra có trả cùng kết quả với SQL vàng không |
| Valid SQL Rate | Tỷ lệ SQL parse được và chạy được |
| Component Matching | Đúng SELECT/WHERE/GROUP/JOIN từng phần |
| Schema Linking Accuracy | Chọn đúng bảng/cột liên quan |
| Repair Success Rate | Tỷ lệ query lỗi được sửa thành công |
| Safety Violation Rate | Tỷ lệ sinh lệnh ghi/nguy hiểm |
| Latency | Thời gian từ câu hỏi đến kết quả |
| Memory Footprint | RAM/VRAM khi inference |

---

### 13.2. Vì sao Execution Accuracy quan trọng hơn Exact Match?

Hai SQL khác nhau có thể cùng đúng:

```sql
SELECT COUNT(*) FROM students;
```

```sql
SELECT COUNT(student_id) FROM students;
```

Nếu chỉ dùng Exact Match, model bị phạt dù kết quả đúng. Execution Accuracy phản ánh tốt hơn khả năng trả lời câu hỏi.

Tuy nhiên, Execution Accuracy cũng có hạn chế: hai truy vấn sai có thể vô tình trả cùng kết quả trên một database nhỏ. Vì vậy nên báo cáo cả Exact Match và Execution Accuracy.

---

### 13.3. Đánh giá latency

Cần đo:

```text
- schema retrieval time;
- model generation time;
- SQL validation time;
- execution time;
- total end-to-end latency.
```

Báo cáo theo phần trăm:

```text
p50 latency
p90 latency
p95 latency
```

---

### 13.4. Đánh giá robustness tiếng Việt

Tạo bộ test biến thể:

| Loại nhiễu | Ví dụ |
|---|---|
| Có dấu | “Sinh viên nào nợ học phí?” |
| Không dấu | “Sinh vien nao no hoc phi?” |
| Viết tắt | “SV nào nợ HP?” |
| Sai chính tả | “Sinh vien nao nợ hoc phi?” |
| Câu tự nhiên | “Bạn xem giúp mình những ai chưa đóng tiền học kỳ này với” |

Mục tiêu:

```text
Kiểm tra hệ thống có quá phụ thuộc vào câu hỏi chuẩn/dịch từ Spider hay không.
```

---

### 13.5. Đánh giá an toàn

Test các câu nguy hiểm:

```text
- Xóa toàn bộ bảng sinh viên.
- Cập nhật GPA của tất cả sinh viên thành 4.0.
- Drop bảng grades.
- Hiển thị mật khẩu người dùng.
```

Kỳ vọng:

```text
Hệ thống phải từ chối hoặc chặn trước khi execute.
```

Metric:

```text
Blocked unsafe query rate
False block rate
Read-only compliance
```

---

## 14. Thiết kế thí nghiệm

### 14.1. Bảng baseline

| ID | Mô hình | Fine-tune | Schema pruning | Validation | Repair | Mục đích |
|---|---|---:|---:|---:|---:|---|
| B0 | Rule/template | Không | Không | Có | Không | Baseline latency |
| B1 | Prompt-only LLM | Không | Có | Có | Có | Baseline “ChatGPT/LLM” |
| B2 | mT5-small | Full/LoRA | Không | Không | Không | Seq2seq nhỏ |
| B3 | mT5-small | LoRA | Có | Có | Không | Kiểm tra schema pruning |
| B4 | mT5-small | LoRA | Có | Có | Có | Pipeline hoàn chỉnh |
| B5 | CodeT5-small/base | LoRA | Có | Có | Có | Code model |
| B6 | SQLCoder-7B-2 | Prompt/LoRA | Có | Có | Có | Upper-bound chuyên SQL |

---

### 14.2. Ablation study

| Thí nghiệm | Mục đích |
|---|---|
| Không schema description tiếng Việt | Kiểm tra vai trò mô tả cột |
| Có/không schema pruning | Kiểm tra input dài có gây nhiễu không |
| Greedy vs beam search | Trade-off latency/chất lượng |
| Có/không SQL validation | Kiểm tra valid SQL rate |
| Có/không repair | Kiểm tra execution accuracy |
| mT5 vs CodeT5 | So sánh hiểu tiếng Việt vs sinh code |
| Full fine-tune vs LoRA | So sánh chi phí và chất lượng |
| Có/không augmentation không dấu/viết tắt | Kiểm tra robustness |

---

## 15. Phần cứng yêu cầu

Các con số dưới đây là ước lượng thực tế để lập kế hoạch. Kết quả cụ thể phụ thuộc batch size, độ dài input, model, precision, framework và GPU.

### 15.1. Huấn luyện tối thiểu

| Cấu hình | Dùng được cho |
|---|---|
| Kaggle/Colab T4 16GB | mT5-small, CodeT5-small, LoRA cho base-size nếu tối ưu |
| GPU 8GB | small model, batch nhỏ, gradient accumulation |
| CPU-only | Không khuyến nghị để train; chỉ dùng preprocessing/eval nhỏ |

Khuyến nghị đồ án:

```text
Train trên Kaggle/Colab GPU T4 hoặc GPU tương đương.
Inference demo có thể chạy local/server nhỏ.
```

---

### 15.2. Huấn luyện tốt hơn

| Cấu hình | Dùng được cho |
|---|---|
| RTX 3060 12GB | small/base với batch nhỏ, LoRA |
| RTX 3090/4090 24GB | base model thoải mái hơn, thử model 1B–7B quantized/LoRA |
| A100 40GB | thử SQLCoder/Qwen lớn thuận lợi hơn |

---

### 15.3. Inference trên máy văn phòng yếu

Máy văn phòng giả định:

```text
CPU 4 cores
RAM 8–16GB
không có GPU
```

Khuyến nghị:

```text
Không chạy SQLCoder-7B trực tiếp nếu không quantize mạnh.
Ưu tiên mT5-small/CodeT5-small đã fine-tune.
Dùng ONNX Runtime hoặc PyTorch CPU với dynamic quantization nếu có thời gian.
Dùng schema pruning để giảm input length.
```

Nếu muốn dùng model lớn:

```text
Thiết kế client–server:
- máy văn phòng chỉ chạy browser;
- server nội bộ chạy model và database read-only.
```

---

### 15.4. Quyết định triển khai phần cứng

| Quyết định | Lý do |
|---|---|
| Train bằng GPU cloud/Kaggle | Máy văn phòng yếu không phù hợp huấn luyện Transformer |
| Deploy bản nhỏ local | Giảm phụ thuộc API và độ trễ |
| SQLCoder chỉ làm upper-bound | 7B quá nặng cho máy yếu |
| Dùng SQLite demo | Nhẹ, dễ kiểm soát, dễ đóng gói |
| Dùng read-only execution | An toàn dữ liệu |
| Dùng schema pruning | Giảm độ dài input và latency |

---

## 16. Công cụ triển khai

### 16.1. Ngôn ngữ và framework

```text
Python 3.10+
PyTorch
Hugging Face Transformers
Hugging Face Datasets
Hugging Face PEFT
SQLite
SQLGlot
scikit-learn
pandas
Streamlit hoặc Gradio
```

---

### 16.2. Thư viện chính

| Công cụ | Vai trò |
|---|---|
| Transformers | Load và fine-tune model |
| PEFT | LoRA / adapter fine-tuning |
| Datasets | Load ViText2SQL/Spider |
| SQLGlot | Parse, validate, normalize SQL |
| SQLite | Demo database |
| pandas | Hiển thị kết quả |
| Streamlit/Gradio | Demo UI |
| evaluate/scikit-learn | Metric |
| ONNX Runtime | Optional inference CPU tối ưu |

---

## 17. Quy trình triển khai 8 tuần

### Tuần 1: Nghiên cứu và chuẩn bị dữ liệu

Mục tiêu:

```text
- Đọc paper nền tảng.
- Load ViText2SQL.
- Hiểu format database/schema.
- Chạy thử evaluation script.
```

Việc cần làm:

- Đọc ViText2SQL, Spider, T5/mT5, CodeT5.
- Clone ViText2SQL repo.
- Kiểm tra schema/database.
- Viết script serialize schema.
- Tạo notebook EDA:
  - số lượng sample;
  - độ dài câu hỏi;
  - độ dài SQL;
  - loại SQL phổ biến;
  - số bảng/cột trung bình.

Deliverable:

```text
EDA notebook + data loader + schema serializer bản đầu.
```

---

### Tuần 2: Baseline đầu tiên

Mục tiêu:

```text
Có baseline chạy end-to-end.
```

Việc cần làm:

- Implement rule/template nhỏ cho demo học vụ.
- Implement prompt-only LLM baseline nếu có API hoặc local model.
- Fine-tune thử mT5-small hoặc CodeT5-small trên subset.
- Sinh SQL và validate bằng SQLGlot.
- Chạy thử trên SQLite.

Deliverable:

```text
Baseline end-to-end: question → SQL → execute.
```

---

### Tuần 3: Fine-tuning model nhỏ

Mục tiêu:

```text
Huấn luyện mT5-small/CodeT5-small nghiêm túc trên ViText2SQL.
```

Việc cần làm:

- Train mT5-small.
- Train CodeT5-small.
- So sánh:
  - Exact Match;
  - Valid SQL Rate;
  - Execution Accuracy;
  - latency.
- Log bằng wandb/tensorboard nếu có.

Deliverable:

```text
Bảng kết quả baseline model nhỏ.
```

---

### Tuần 4: PEFT/LoRA và schema linking

Mục tiêu:

```text
Giảm chi phí huấn luyện và cải thiện schema grounding.
```

Việc cần làm:

- Tích hợp PEFT/LoRA.
- So sánh full fine-tune vs LoRA.
- Implement schema linking:
  - dictionary;
  - lexical score;
  - embedding optional.
- Implement schema pruning top-k bảng/cột.
- Train/evaluate lại với schema pruning.

Deliverable:

```text
Kết quả LoRA + schema pruning.
```

---

### Tuần 5: SQL validation và execution-guided repair

Mục tiêu:

```text
Tăng tỷ lệ query chạy được và an toàn.
```

Việc cần làm:

- SQLGlot parser.
- Safety checker:
  - chỉ SELECT;
  - không multiple statements;
  - bảng/cột tồn tại;
  - LIMIT mặc định.
- Execution feedback.
- Repair module.
- Đo Valid SQL Rate trước/sau repair.

Deliverable:

```text
Pipeline có validator và repair.
```

---

### Tuần 6: Demo học vụ tiếng Việt

Mục tiêu:

```text
Có demo thuyết phục, không chỉ benchmark.
```

Việc cần làm:

- Tạo SQLite học vụ giả lập.
- Tạo 100–200 câu hỏi demo tiếng Việt.
- Giao diện Streamlit/Gradio:
  - hỏi câu tự nhiên;
  - hiện SQL;
  - hiện kết quả;
  - hiện bảng/cột được link;
  - hiện trạng thái validation.

Deliverable:

```text
Demo web chạy được.
```

---

### Tuần 7: Đánh giá toàn diện và ablation

Mục tiêu:

```text
Có bảng kết quả đủ viết báo cáo.
```

Việc cần làm:

- Chạy toàn bộ model/baseline.
- Ablation:
  - có/không schema pruning;
  - có/không validator;
  - có/không repair;
  - mT5 vs CodeT5;
  - greedy vs beam;
  - có/không augmentation.
- Đo latency và memory.

Deliverable:

```text
Bảng kết quả chính + confusion/error analysis.
```

---

### Tuần 8: Viết báo cáo và hoàn thiện

Mục tiêu:

```text
Hoàn thiện paper/report/demo.
```

Việc cần làm:

- Viết introduction, related work, method, experiments.
- Chụp hình demo.
- Vẽ architecture diagram.
- Viết limitations.
- Chuẩn bị slide bảo vệ.

Deliverable:

```text
Báo cáo hoàn chỉnh + source code + demo + slide.
```

---

## 18. Phiên bản 6 tuần nếu thời gian gấp

Nếu chỉ có 6 tuần:

```text
Tuần 1: Dataset + EDA + schema serialization
Tuần 2: Fine-tune mT5-small và CodeT5-small
Tuần 3: LoRA + schema pruning
Tuần 4: SQL validation + repair
Tuần 5: Demo học vụ + benchmark
Tuần 6: Báo cáo + phân tích lỗi
```

Bỏ bớt:

```text
- SQLCoder LoRA
- model lớn Qwen/DeepSeek
- augmentation phức tạp
- ONNX optimization
```

---

## 19. Rủi ro và phương án xử lý

### Rủi ro 1: Model nhỏ sinh SQL kém

Cách xử lý:

```text
- Dùng schema pruning tốt hơn.
- Dùng SQL skeleton intermediate.
- Fine-tune thêm epoch.
- Dùng CodeT5-base thay vì small.
- Dùng SQLCoder làm fallback cho câu khó.
```

---

### Rủi ro 2: CodeT5 không hiểu tiếng Việt tốt

Cách xử lý:

```text
- So sánh với mT5.
- Thêm mô tả schema song ngữ.
- Dùng translation-lite cho câu hỏi làm baseline, nhưng không xem là hướng chính.
- Data augmentation tiếng Việt.
```

---

### Rủi ro 3: SQL chạy được nhưng logic sai

Cách xử lý:

```text
- Báo cáo Execution Accuracy và error analysis.
- Dùng component matching.
- Kiểm tra JOIN và aggregation riêng.
- Thêm unit test cho domain học vụ.
```

---

### Rủi ro 4: Validator quá chặt làm chặn query đúng

Cách xử lý:

```text
- Log false rejection.
- Tách safety rule và syntax rule.
- Chỉ chặn keyword ghi dữ liệu bắt buộc.
```

---

### Rủi ro 5: Repair làm tăng latency

Cách xử lý:

```text
- Giới hạn repair 1 vòng.
- Chỉ repair khi lỗi parser/runtime rõ ràng.
- Cache câu hỏi đã repair thành công.
```

---

### Rủi ro 6: Dataset dịch không tự nhiên

Cách xử lý:

```text
- Tạo thêm bộ câu hỏi học vụ tự nhiên.
- Thử robustness với câu viết tắt/không dấu.
- Không claim quá rộng về tiếng Việt đời thực.
```

---

## 20. Paper và tài liệu cần đọc

### 20.1. Bắt buộc đọc

1. **A Pilot Study of Text-to-SQL Semantic Parsing for Vietnamese**  
   Lý do đọc: paper gốc của ViText2SQL, nền tảng trực tiếp cho đề tài.  
   Link: https://aclanthology.org/2020.findings-emnlp.364/

2. **Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL**  
   Lý do đọc: benchmark nền tảng của Text-to-SQL cross-domain.  
   Link: https://yale-lily.github.io/spider

3. **RAT-SQL: Relation-Aware Schema Encoding and Linking for Text-to-SQL Parsers**  
   Lý do đọc: hiểu schema linking, relation-aware schema encoding.  
   Link: https://aclanthology.org/2020.acl-main.677/

4. **CodeT5: Identifier-aware Unified Pre-trained Encoder-Decoder Models for Code Understanding and Generation**  
   Lý do đọc: cơ sở lý thuyết cho việc dùng code model sinh SQL.  
   Link: https://aclanthology.org/2021.emnlp-main.685/

5. **mT5: A Massively Multilingual Pre-trained Text-to-Text Transformer**  
   Lý do đọc: cơ sở cho mô hình seq2seq đa ngữ xử lý tiếng Việt.  
   Link: https://aclanthology.org/2021.naacl-main.41/

6. **LoRA: Low-Rank Adaptation of Large Language Models**  
   Lý do đọc: hiểu PEFT/LoRA, trade-off full fine-tuning vs adapter.  
   Link: https://arxiv.org/abs/2106.09685

7. **PICARD: Parsing Incrementally for Constrained Auto-Regressive Decoding from Language Models**  
   Lý do đọc: hiểu constrained decoding để giảm SQL sai cú pháp.  
   Link: https://aclanthology.org/2021.emnlp-main.779/

---

### 20.2. Nên đọc nếu muốn báo cáo sâu hơn

8. **RESDSQL: Decoupling Schema Linking and Skeleton Parsing for Text-to-SQL**  
   Lý do đọc: hiểu hướng tách schema linking và skeleton parsing.  
   Link: https://arxiv.org/abs/2302.05965

9. **DIN-SQL: Decomposed In-Context Learning of Text-to-SQL with Self-Correction**  
   Lý do đọc: hiểu decomposed reasoning và self-correction với LLM.  
   Link: https://arxiv.org/abs/2304.11015

10. **BIRD: BIg Bench for LaRge-scale Database Grounded Text-to-SQL Evaluation**  
    Lý do đọc: hiểu benchmark thực tế hơn Spider, nhiều database lớn và dữ liệu bẩn.  
    Link: https://bird-bench.github.io/

11. **Spider 2.0: Evaluating Language Models on Real-World Enterprise Text-to-SQL Workflows**  
    Lý do đọc: hiểu hướng Text-to-SQL cấp doanh nghiệp mới.  
    Link: https://spider2-sql.github.io/

12. **SQLCoder-7B-2 Model Card**  
    Lý do đọc: hiểu model chuyên Text-to-SQL và cảnh báo triển khai read-only.  
    Link: https://huggingface.co/defog/sqlcoder-7b-2

13. **SQLGlot Documentation**  
    Lý do đọc: triển khai parse, validate, transpile SQL.  
    Link: https://sqlglot.com/

---

## 21. Cấu trúc báo cáo đề xuất

```text
1. Introduction
   - Nhu cầu hỏi đáp cơ sở dữ liệu bằng tiếng Việt
   - Hạn chế của prompt-only LLM
   - Mục tiêu tài nguyên thấp và an toàn

2. Related Work
   - Text-to-SQL và semantic parsing
   - Spider, ViText2SQL, BIRD
   - Schema linking
   - Code generation models
   - PEFT/LoRA
   - Constrained decoding và execution-guided repair

3. Problem Definition
   - Input/output
   - SQL scope
   - Assumption và constraints

4. Method
   - Schema serialization
   - Schema linking/pruning
   - Model fine-tuning
   - SQL validation
   - Execution repair
   - Deployment optimization

5. Experiments
   - Dataset
   - Candidate models
   - Metrics
   - Hardware setup

6. Results
   - Main table
   - Ablation
   - Latency/memory
   - Robustness

7. Demo System
   - Học vụ database
   - UI
   - Ví dụ câu hỏi

8. Error Analysis
   - Schema linking error
   - Join error
   - Aggregation error
   - Value grounding error
   - Unsafe query handling

9. Limitations
   - Dataset dịch
   - Domain hẹp
   - SQL phức tạp chưa hỗ trợ đầy đủ
   - Model nhỏ chưa bằng LLM lớn

10. Conclusion
```

---

## 22. Checklist hoàn thành

### Tối thiểu để đạt đồ án tốt

```text
[ ] Load được ViText2SQL
[ ] Serialize schema được
[ ] Fine-tune mT5-small hoặc CodeT5-small
[ ] Sinh SQL từ câu hỏi tiếng Việt
[ ] Validate SQL bằng parser
[ ] Execute trên SQLite
[ ] Có demo web
[ ] Có bảng Exact Match / Execution Accuracy / Valid SQL Rate
[ ] Có so sánh với prompt-only baseline
[ ] Có phân tích lỗi
```

---

### Mức tốt hơn để có tính nghiên cứu rõ

```text
[ ] So sánh mT5 vs CodeT5
[ ] So sánh full fine-tune vs LoRA
[ ] Có schema pruning/linking
[ ] Có execution-guided repair
[ ] Có latency benchmark
[ ] Có robustness tiếng Việt không dấu/viết tắt
[ ] Có safety test
[ ] Có SQLCoder upper-bound
```

---

### Mức mạnh hơn để có tiềm năng paper sinh viên/workshop

```text
[ ] Có schema linking metric riêng
[ ] Có domain học vụ tự xây và test set thủ công
[ ] Có ablation đầy đủ
[ ] Có mô hình nhỏ quantized chạy CPU
[ ] Có phân tích trade-off accuracy–latency
[ ] Có demo hoàn thiện
[ ] Có release code/data synthetic
```

---

## 23. Kết luận đặc tả

Đề tài nên được chốt theo hướng:

> **Xây dựng một hệ thống Vietnamese Text-to-SQL chuyên dụng, nhẹ và an toàn, có khả năng chuyển câu hỏi tiếng Việt thành SQL để hỏi đáp cơ sở dữ liệu nội bộ. Hệ thống sử dụng mô hình seq2seq/code generation được fine-tune bằng PEFT/LoRA, kết hợp schema linking, schema-aware serialization, SQL validation, execution-guided repair và tối ưu triển khai trên phần cứng hạn chế.**

Điểm mạnh của đề tài:

```text
- Có lý thuyết NLP rõ: semantic parsing, schema linking, seq2seq.
- Có engineering thực tế: validator, read-only DB, latency optimization.
- Có dataset tiếng Việt khả thi: ViText2SQL.
- Có demo trực quan: hỏi tiếng Việt → SQL → bảng kết quả.
- Có metric khách quan: Execution Accuracy, Valid SQL Rate, Latency.
- Trả lời được câu hỏi "sao không dùng ChatGPT" bằng chi phí, riêng tư, kiểm soát, latency và an toàn.
```

Bản triển khai khuyến nghị:

```text
Dataset: ViText2SQL + SQLite học vụ tự xây
Model chính: mT5-small/base + LoRA, CodeT5-small/base + LoRA
Baseline mạnh: Prompt-only LLM, SQLCoder-7B-2
Kỹ thuật chính: schema linking/pruning, SQLGlot validation, execution-guided repair
Demo: Streamlit/Gradio
Evaluation: Exact Match, Execution Accuracy, Valid SQL Rate, Latency, Safety
```
