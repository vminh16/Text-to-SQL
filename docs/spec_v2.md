# TÀI LIỆU ĐẶC TẢ KỸ THUẬT HỆ THỐNG (TECHNICAL SPECIFICATION)

## KIẾN TRÚC SEMANTIC PARSING CHUYỂN ĐỔI TIẾNG VIỆT SANG TRUY VẤN SQL CỤC BỘ

Tài liệu này quy định cấu trúc thiết kế dữ liệu, cấu hình mô hình học máy, quy trình suy luận tự hồi quy và cơ chế kiểm duyệt an toàn thuộc dự án Vietnamese Text-to-SQL. Toàn bộ nội dung tập trung vào kiến trúc logic và các ràng buộc kỹ thuật toán học để đảm bảo tính đồng nhất tuyệt đối khi triển khai hệ thống hệ thống trên môi trường sản xuất độc lập.

---

## 1. Định nghĩa bài toán toán học (Formal Problem Definition)

Bài toán Text-to-SQL được định nghĩa là một hệ thống phân tích cú pháp ngữ nghĩa (Semantic Parsing) nhằm ánh xạ một chuỗi ngôn ngữ tự nhiên không cấu trúc thành một chuỗi chương trình có cấu trúc mã nguồn máy tính.

### 1.1. Các không gian thực thể đầu vào (Input Spaces)

* **Không gian câu hỏi ($Q$):** Tập hợp tất cả các chuỗi ký tự biểu diễn câu hỏi bằng tiếng Việt tự nhiên tự do. Một mẫu câu hỏi ký hiệu là $q \in Q$.
* **Không gian lược đồ cơ sở dữ liệu ($S$):** Lược đồ mạng quan hệ của cơ sở dữ liệu mục tiêu, ký hiệu là $S = (T, C, R)$. Trong đó:
* $T = \{t_1, t_2, ..., t_m\}$ là tập hợp các bảng dữ liệu trong hệ thống.
* $C = \{C_1, C_2, ..., C_m\}$ là tập hợp các tập thuộc tính (cột) tương ứng với từng bảng, với $C_i = \{c_{i1}, c_{i2}, ..., c_{in}\}$ đi kèm kiểu dữ liệu nguyên thủy tương ứng.
* $R = \{(c_{ij}, c_{kl}) \mid c_{ij} \in C_i, c_{kl} \in C_k\}$ là tập hợp các ràng buộc liên kết toàn vẹn, bao gồm các cặp khóa chính (Primary Key) và khóa ngoại (Foreign Key) xác định mối quan hệ ràng buộc giữa các thực thể.


* **Không gian thực thể dữ liệu ($D$):** Tập hợp các bản ghi vật lý phân bố trong các bảng thuộc lược đồ $S$, đại diện cho trạng thái hiện thời của cơ sở dữ liệu hệ thống.

### 1.2. Không gian đầu ra và Hàm mục tiêu (Output Space & Objective Function)

* **Không gian đầu ra ($Y_{\text{SQL}}$):** Tập hợp các chuỗi ký tự đại diện cho các câu lệnh truy vấn SQL hợp lệ tuân thủ theo tiêu chuẩn của hệ quản trị cơ sở dữ liệu mục tiêu (SQLite hoặc PostgreSQL). Một câu lệnh đầu ra ký hiệu là $y \in Y_{\text{SQL}}$.

Hệ thống xây dựng một hàm ánh xạ tất định $f$ nhận đầu vào từ không gian $Q$ và $S$ để sinh ra một chuỗi thuộc không gian $Y_{\text{SQL}}$:

$$f(q, S) \rightarrow y_{\text{SQL}}$$

Hàm ánh xạ này được tối ưu hóa thông qua việc tìm kiếm chuỗi token có xác suất hậu nghiệm lớn nhất (Maximum A Posteriori - MAP) từ mô hình ngôn ngữ dựa trên ngữ cảnh đầu vào:

$$y_{\text{SQL}} = \arg\max_{y} \prod_{t=1}^{U} P(y_t \mid y_{<t}, q, S)$$

Trong đó $y_t$ là token được sinh ra tại bước thời gian $t$, và $y_{<t}$ là tập hợp các token đã được sinh ra trước thời gian $t$.

### 1.3. Các ràng buộc ngữ pháp và Phạm vi vận hành (Grammar Constraints)

* **Văn phạm hợp lệ:** Hệ thống giới hạn không gian sinh của mô hình chỉ nằm trong tập hợp các toán tử cấu trúc đọc dữ liệu an toàn bao gồm: Phép chiếu dữ liệu, phép lọc điều kiện, phép gom nhóm, phép kiểm tra điều kiện nhóm, phép sắp xếp, phép giới hạn dòng, phép nối bảng, và các toán tử đại số gộp dữ liệu.
* **Ràng buộc loại trừ (Negative Constraints):** Hệ thống áp dụng một bộ lọc văn phạm thắt chặt để từ chối và chặn bắt tất cả các token thuộc ngôn ngữ định nghĩa dữ liệu (DDL) và ngôn ngữ thao tác dữ liệu (DML) có khả năng làm thay đổi, ghi đè hoặc phá hủy trạng thái vật lý của không gian dữ liệu $D$.

---

## 2. Cấu trúc dữ liệu và Pipeline tiền xử lý (Data & Preprocessing)

### 2.1. Phân rã cấu trúc tập dữ liệu nền tảng (ViText2SQL)

Hệ thống sử dụng cấu trúc phân bổ của tập dữ liệu ViText2SQL để làm tài nguyên huấn luyện căn chỉnh. Toàn bộ dữ liệu được quản lý qua hai thành phần logic độc lập:

* **Thành phần mô tả cấu trúc hệ thống:** Chứa mảng các đối tượng ánh xạ toàn bộ cơ sở dữ liệu trong hệ thống. Mỗi đối tượng lưu trữ danh sách tên bảng gốc, danh sách tên cột gốc bằng tiếng Anh, mảng kiểu dữ liệu số nguyên hoặc chuỗi ký tự của từng cột, cùng các chỉ số mảng biểu diễn cặp liên kết khóa chính - khóa ngoại.
* **Thành phần mẫu huấn luyện:** Chứa cấu trúc ánh xạ trực tiếp gồm mã định danh cơ sở dữ liệu, chuỗi văn bản câu hỏi bằng tiếng Việt tự nhiên mang sắc thái bản địa, và chuỗi truy vấn chuẩn đóng vai trò làm nhãn mục tiêu (Gold SQL).

### 2.2. Giao thức tuần tự hóa lược đồ mở rộng ngữ nghĩa (Rich Schema Serialization Protocol)

Để xóa bỏ khoảng cách ngôn ngữ giữa câu hỏi tiếng Việt và tên cột tiếng Anh thô, toàn bộ lược đồ cấu trúc $S$ bắt buộc phải được chuyển đổi sang dạng chuỗi văn bản giàu thông tin ngữ nghĩa (Rich Schema Text) trước khi nạp vào vùng đệm ngữ cảnh của mô hình. Quy trình chuyển đổi tuân thủ cấu trúc phân cấp tuần tự sau:

* **Định danh ngữ cảnh:** Gán nhãn tiêu đề xác định mã cơ sở dữ liệu mục tiêu.
* **Mô tả thực thể bảng:** Với mỗi bảng, thực hiện khai báo tên gốc của bảng kèm theo chuỗi văn bản mô tả tường minh bằng tiếng Việt về vai trò nghiệp vụ của bảng đó trong hệ thống.
* **Mô tả thuộc tính cột:** Liệt kê danh sách các cột thuộc bảng. Với từng cột, khai báo cấu trúc chứa: Tên gốc của cột, kiểu dữ liệu nguyên thủy, nhãn đánh dấu vai trò cấu trúc nếu cột đó là khóa chính hoặc khóa ngoại, và bắt buộc đi kèm chuỗi diễn giải nghĩa tiếng Việt của cột.
* **Khai báo liên kết:** Tổng hợp danh sách tất cả các cặp thuộc tính có quan hệ khóa ngoại, biểu diễn dưới dạng đẳng thức logic thể hiện mối quan hệ kết nối giữa các bảng.

### 2.3. Quy trình gán nhãn chuỗi giám sát trung gian (Multi-Stage Intermediate Labeling Pipeline)

Hệ thống không thực hiện huấn luyện mô hình sinh trực tiếp chuỗi SQL từ câu hỏi. Toàn bộ nhãn mục tiêu (Target Output) trong tập dữ liệu huấn luyện phải được tái cấu trúc thành một chuỗi logic đa giai đoạn (Chain-of-Metadata) nhằm ép mô hình hội tụ phân phối chú ý vào việc ánh xạ thực thể trước khi xây dựng cấu trúc cú pháp lệnh. Chuỗi đầu ra mục tiêu bao gồm ba khối thông tin logic liên tiếp:

1. **Khối liên kết lược đồ (Schema Linking Block):** Bắt đầu bằng thẻ định danh khối. Nội dung chứa danh sách chính xác các bảng và các cột có khả năng cần trích xuất dữ liệu, được suy ra từ việc đối chiếu câu hỏi tiếng Việt và lược đồ cơ sở dữ liệu.
2. **Khối khung xương truy vấn (Skeleton Block):** Bắt đầu bằng thẻ định danh khối. Nội dung chứa cấu trúc ngữ pháp trừu tượng của câu lệnh SQL, trong đó tất cả các tên bảng, tên cột và giá trị cụ thể được thay thế bằng các biến ký hiệu tượng trưng, chỉ giữ lại các từ khóa cú pháp cốt lõi.
3. **Khối truy vấn hoàn chỉnh (SQL Block):** Bắt đầu bằng thẻ định danh khối. Nội dung chứa toàn bộ câu lệnh truy vấn SQL hoàn chỉnh, có cú pháp chuẩn xác và sẵn sàng thực thi trực tiếp trên công cụ cơ sở dữ liệu.

---

## 3. Lựa chọn mô hình và Phương pháp tinh chỉnh kiến trúc (Model & Training)

### 3.1. Đặc tả mô hình nền tảng (Base Model Specification)

* **Mô hình được chọn:** Phiên bản mô hình ngôn ngữ lớn chuyên trách sinh mã nguồn mã nguồn mở kích thước nhỏ: `Qwen2.5-Coder-1.5B-Instruct` (hoặc cấu hình nâng cấp hệ thống sử dụng phiên bản `7B-Instruct` nếu hạ tầng đáp ứng).
* **Đặc tính cấu trúc mạng:** Kiến trúc Transformer dạng chỉ giải mã (Decoder-only), tích hợp cơ chế chú ý đa truy vấn (Multi-Query Attention) và mã hóa vị trí dạng quay (Rotary Position Embedding). Mô hình sở hữu năng lực hiểu chuỗi token đa ngữ và có sẵn tri thức biểu diễn văn phạm mã nguồn máy tính chuyên sâu nhờ pha tiền huấn luyện trên các kho dữ liệu lập trình quy mô lớn.

### 3.2. Cấu hình nén lượng tử hóa hậu huấn luyện (Post-Training Quantization Configuration)

Để đảm bảo hệ thống vận hành cô lập trên tài nguyên phần cứng hạn chế mà không làm suy giảm nghiêm trọng độ chính xác của mô hình, toàn bộ trọng số của mô hình nền tảng được nén và lưu trữ ở định dạng số nguyên 4-bit thông qua kỹ thuật Lượng tử hóa dạng phân phối chuẩn NormalFloat4 (NF4):

* Trọng số gốc của mô hình được nén và cố định hoàn toàn ở không gian lưu trữ 4-bit.
* Mọi tính toán trạng thái ẩn (Hidden States) trong quá trình lan truyền xuôi (Forward Pass) được thực thi trong không gian dữ liệu dấu phẩy động BFloat16 để duy trì độ ổn định động học của mạng nơ-ron.
* Kích hoạt cơ chế lượng tử hóa kép (Double Quantization) để tiếp tục nén các hằng số lượng tử hóa sơ cấp, tối ưu hóa tối đa dung lượng bộ nhớ RAM/VRAM chiếm dụng.

### 3.3. Cấu trúc liên kết ma trận thích ứng hiệu quả tham số (QLoRA Target Hyperparameters)

Hệ thống giữ nguyên trạng thái đóng băng của các tham số nền đã lượng tử hóa và thực hiện tối ưu hóa cấu trúc thông qua việc tích hợp các ma trận bổ sung rank thấp (Low-Rank Adapters). Cấu hình các siêu tham số của mạng LoRA được thiết lập cố định như sau:

* **Hạng ma trận ($r$):** Thiết lập cố định bằng 16.
* **Hệ số tỷ lệ ($\alpha$):** Thiết lập cố định bằng 32 nhằm duy trì tỷ trọng đóng góp của tri thức mới fine-tune.
* **Tỷ lệ triệt tiêu node (LoRA Dropout):** Thiết lập bằng 0.05 để kiểm soát hiện tượng quá khớp dữ liệu (Overfitting).
* **Danh sách module đích (Target Modules):** Ma trận LoRA được chèn bắt buộc vào toàn bộ các lớp biến đổi tuyến tính (Linear Layers) thuộc khối cơ chế chú ý (Attention) và khối mạng lan truyền thẳng (Feed-Forward Network) trong cấu trúc mạng Transformer, bao gồm các phép chiếu: Truy vấn, khóa, giá trị, đầu ra chú ý, cổng kích hoạt, chiếu lên và chiếu xuống.

### 3.4. Thiết lập hàm mục tiêu huấn luyện (Training Loss Formulation)

Quá trình huấn luyện tinh chỉnh sử dụng phương pháp học có giám sát (Supervised Fine-Tuning) để tối ưu hóa trọng số của các ma trận Adapter. Hàm mất mát được sử dụng là hàm Cross-Entropy tính toán trên các token thuộc chuỗi nhãn mục tiêu đa giai đoạn:

$$\mathcal{L} = -\frac{1}{M} \sum_{m=1}^{M} \log P(x_m \mid x_{<m}, I)$$

Trong đó:

* $I$ là chuỗi token ngữ cảnh đầu vào, bao gồm toàn bộ chuỗi câu hỏi tiếng Việt kết hợp cùng Rich Schema văn bản đã được xây dựng ở pha tiền xử lý.
* $x_m$ là token thứ $m$ thuộc chuỗi nhãn mục tiêu đầu ra bao gồm cả ba phần thông tin logic liên tiếp.
* $M$ là tổng độ dài token của chuỗi đầu ra mục tiêu.

---

## 4. Pipeline suy luận và Giao thức hộp cát thực thi (Inference & Sandbox)

### 4.1. Quy trình xử lý chuỗi và Trích xuất cú pháp tĩnh (String Processing & Parsing)

Khi hệ thống tiếp nhận một câu hỏi tiếng Việt mới từ phía người dùng, quy trình suy luận runtime được thực hiện tuần tự qua các bước logic sau:

1. **Xây dựng Prompt ngữ cảnh:** Thực hiện đóng gói câu hỏi của người dùng vào cấu trúc prompt chuẩn cùng với Rich Schema của cơ sở dữ liệu hiện tại.
2. **Sinh tự hồi quy (Autoregressive Generation):** Mô hình thực hiện giải mã sinh chuỗi ký tự đầu ra đầu tiên. Kỹ thuật giải mã được thiết lập mặc định ở chế độ tìm kiếm tham lam (Greedy Decoding) nhằm đảm bảo tính ổn định tái lập và giảm thiểu tối đa độ trễ xử lý.
3. **Tách chuỗi dựa trên biểu thức chính quy:** Hệ thống áp dụng một module phân tách chuỗi tĩnh sử dụng thuật toán khớp biểu thức chính quy (Regular Expression) để tìm kiếm và cô lập riêng đoạn văn bản nằm phía sau thẻ định danh khối truy vấn SQL hoàn chỉnh. Chuỗi văn bản trích xuất được này ký hiệu là chuỗi truy vấn thô.

### 4.2. Thẩm định cây cú pháp trừu tượng và Bộ lọc an toàn dữ liệu (AST Safety Filter)

Chuỗi truy vấn thô thu được từ bước trước bắt buộc phải trải qua một bộ kiểm duyệt tĩnh cấu trúc cây cú pháp trừu tượng (Abstract Syntax Tree - AST) thông qua trình biên dịch của thư viện `SQLGlot` trước khi có bất kỳ tác động nào xuống tầng vật lý. Quy trình kiểm duyệt được thực thi theo các luật sau:

* **Kiểm tra tính hợp lệ cú pháp (Syntax Validation):** Trình biên dịch thực hiện chuyển đổi chuỗi truy vấn thô thành một đối tượng cây AST. Nếu quá trình dịch cây trả về ngoại lệ lỗi biên dịch (Parse Error), hệ thống lập tức ngắt quy trình và chuyển sang nhánh xử lý sửa lỗi.
* **Duyệt cây kiểm tra nút độc hại (Node Inspection):** Hệ thống thực hiện một thuật toán duyệt cây toàn cục trên đối tượng AST để kiểm tra kiểu của tất cả các nút (Nodes) thuộc cây. Nếu phát hiện bất kỳ một nút nào thuộc cấu trúc lệnh sửa đổi dữ liệu hoặc lệnh cấu trúc định nghĩa hệ thống (nằm trong danh sách đen loại trừ đã định nghĩa tại mục 1.3), hệ thống lập tức hủy bỏ truy vấn và trả về trạng thái vi phạm an ninh dữ liệu.

### 4.3. Ràng buộc cấu hình môi trường Hộp cát thực thi (Execution Sandbox Constraints)

Câu lệnh SQL sau khi vượt qua bộ lọc an toàn AST sẽ được đưa vào thực thi trong một môi trường hộp cát (Sandbox) cách ly. Hộp cát này là một driver kết nối cơ sở dữ liệu vật lý được cấu hình thắt chặt với các tham số hệ thống sau:

* **Chế độ kết nối (Connection Driver Mode):** Thiết lập trạng thái kết nối ở chế độ chỉ đọc (Read-Only). Mọi thao tác ghi xuống đĩa đều bị từ chối ở cấp độ hạt nhân của trình quản trị cơ sở dữ liệu.
* **Ràng buộc thời gian sống (Execution Timeout Limit):** Thời gian thực thi tối đa của một câu lệnh truy vấn trong hộp cát không được phép vượt quá ngưỡng $2000\text{ ms}$. Nếu vượt quá thời gian này, driver hệ thống sẽ tự động gửi lệnh hủy ngắt (Kill Signal) để giải phóng tài nguyên máy chủ.
* **Giới hạn số lượng dòng kết quả (Implicit Row Truncation):** Để tránh hiện tượng tràn bộ nhớ khi mô hình sinh ra các câu lệnh truy vấn quét toàn bộ các bảng lớn (Full Table Scan), hệ thống tự động can thiệp vào AST để bổ sung hoặc sửa đổi thuộc tính giới hạn dòng về giá trị cố định là 100 dòng đầu ra.

### 4.4. Quy trình sửa lỗi tự động hướng thực thi (Execution-Guided Feedback Loop)

Trong trường hợp câu lệnh SQL vượt qua bộ lọc an toàn nhưng khi chạy trong môi trường hộp cát vật lý lại trả về một ngoại lệ lỗi hệ thống (ví dụ: Lỗi thiếu cột, lỗi ép sai kiểu dữ liệu, lỗi join không đồng nhất khóa ngoại), hệ thống sẽ kích hoạt một chu trình tự sửa lỗi tự động (Self-Repair Loop) với các ràng buộc logic sau:

* Hệ thống thu thập toàn bộ chuỗi thông báo lỗi chi tiết (Error Trace Message) do lỗi hệ quản trị cơ sở dữ liệu trả về.
* Xây dựng một prompt ngữ cảnh sửa lỗi mới chứa: Lược đồ cơ sở dữ liệu gốc, câu lệnh SQL lỗi vừa sinh ra, đi kèm chuỗi thông báo lỗi hệ thống vừa thu thập. Prompt này yêu cầu mô hình sinh lại một câu lệnh SQL chính xác duy nhất.
* **Ràng buộc số vòng lặp:** Chu trình sửa lỗi này chỉ được phép thực thi tối đa đúng 1 vòng duy nhất (Max Repair Rounds = 1) để đảm bảo không làm phát sinh chi phí tính toán luân hồi và khống chế độ trễ hệ thống nằm trong ngưỡng an toàn. Nếu sau 1 vòng sửa lỗi câu lệnh vẫn thất bại, hệ thống sẽ dừng lại và trả về thông báo từ chối truy cập an toàn.

---

## 5. Hệ thống Metric đo lường và Công thức toán học (Evaluation Metrics)

Chất lượng của toàn bộ hệ thống Semantic Parsing được kiểm thử định lượng một cách khách quan trên tập dữ liệu Test độc lập gồm $N$ mẫu thử nghiệm thông qua các chỉ số toán học sau:

### 5.1. Chỉ số Khớp cấu trúc tuyệt đối (Exact Set Match - $EM$)

Đo lường tỷ lệ trùng khớp hoàn toàn về mặt cấu trúc thành phần giữa câu lệnh truy vấn do mô hình sinh ra ($y_{\text{pred}}$) và câu lệnh nhãn tiêu chuẩn ($y_{\text{gold}}$). Trước khi thực hiện phép so sánh, cả hai câu lệnh đều được đưa qua trình biên dịch chuẩn hóa để loại bỏ nhiễu khoảng trắng, đưa các từ khóa về cùng một định dạng viết hoa, và sắp xếp lại thứ tự các vị trí cột trong các mệnh đề độc lập nhằm đảm bảo tính khách quan:

$$EM = \frac{1}{N} \sum_{i=1}^{N} \mathbb{I}\left(\text{Normalize}(y_{\text{pred}}^{(i)}) \equiv \text{Normalize}(y_{\text{gold}}^{(i)})\right)$$

Trong đó $\mathbb{I}$ là hàm chỉ thị nhận giá trị bằng 1 nếu hai chuỗi cấu trúc sau chuẩn hóa trùng khớp hoàn toàn, và nhận giá trị bằng 0 nếu ngược lại.

### 5.2. Chỉ số Độ chính xác thực thi (Execution Accuracy - $EX$)

Đo lường năng lực thực tế của hệ thống bằng cách so sánh trực tiếp tập hợp các bản ghi kết quả thu được khi chạy câu lệnh dự đoán và câu lệnh nhãn tiêu chuẩn trên cùng một thực thể cơ sở dữ liệu vật lý $D$. Chỉ số này công nhận tính chính xác của các câu lệnh có cách viết cú pháp khác nhau nhưng mang logic thuật toán tương đương nhau:

$$EX = \frac{1}{N} \sum_{i=1}^{N} \mathbb{I}\left(\text{execute}(y_{\text{pred}}^{(i)}, D) \equiv \text{execute}(y_{\text{gold}}^{(i)}, D)\right)$$

### 5.3. Tỷ lệ câu lệnh SQL hợp lệ văn phạm (Valid SQL Rate - $VSR$)

Đo lường năng lực sinh chuỗi tuân thủ các quy tắc văn phạm của ngôn ngữ máy tính từ mô hình SLM, được xác định bằng tỷ lệ câu lệnh vượt qua pha phân tích cây cú pháp của trình biên dịch `SQLGlot` mà không sinh ra lỗi cú pháp:

$$VSR = \frac{1}{N} \sum_{i=1}^{N} \mathbb{I}\left(\text{SQLGlotParse}(y_{\text{pred}}^{(i)}) \neq \text{Error}\right)$$

### 5.4. Các chỉ số kiểm soát tài nguyên phần cứng và Tải hệ thống (System Resource Metrics)

Hệ thống đo lường hiệu năng runtime của pipeline dựa trên hai tham số vật lý cốt lõi:

* **Ngưỡng phân vị độ trễ dịch vụ ($p50$ và $p95$ Latency):** Thời gian xử lý end-to-end tính bằng mili-giây bắt đầu từ thời điểm hệ thống tiếp nhận chuỗi câu hỏi tiếng Việt cho đến khi trả ra mảng cấu trúc kết quả dữ liệu hoàn chỉnh. Hệ thống yêu cầu kiểm soát nghiêm ngặt chỉ số phân vị thứ 95 ($p95$) phải nằm dưới ngưỡng $2500\text{ ms}$ dưới mọi điều kiện tải thử nghiệm chuẩn.
* **Dấu chân bộ nhớ (VRAM/RAM Footprint):** Dung lượng bộ nhớ đồ họa hoặc bộ nhớ RAM hệ thống bị chiếm dụng tĩnh khi nạp mô hình nền tảng kèm các ma trận LoRA Adapter ở trạng thái sẵn sàng suy luận. Chỉ số này được khống chế nghiêm ngặt không được vượt quá ngưỡng $2.0\text{ GB}$ đối với cấu hình chạy mô hình 1.5B lượng tử hóa 4-bit, đảm bảo khả năng triển khai diện rộng trên các hạ tầng văn phòng thông thường.