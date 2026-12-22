# -*- coding: utf-8 -*-
"""
Dữ liệu mở rộng cho hệ thống học tiếng Nhật toàn diện:
1. Bài học theo cấp độ (Nhập môn -> Sơ cấp N5 -> Trung cấp N5+/N4)
2. Bài tập ngữ pháp điền từ kèm giải thích lý do đúng/sai chi tiết
3. Bài đọc hiểu phân tách từng từ (chạm vào từ để tra nghĩa nhanh)
4. Mẫu câu luyện Nói (thu âm) và luyện Viết
5. Ghi chú phân biệt chữ cái dễ nhầm & hệ thống Huy hiệu (thuần chữ, không icon)
"""

BADGE_DEFINITIONS = [
    {
        "code": "first_10_mastered",
        "title": "Khởi Đầu Vững Chắc",
        "tier": "Đồng",
        "description": "Đánh dấu thuộc ít nhất 10 chữ cái hoặc từ vựng.",
    },
    {
        "code": "kana_master_46",
        "title": "Làm Chủ Bảng Chữ Cái",
        "tier": "Bạc",
        "description": "Thuộc từ 46 chữ cái tiếng Nhật trở lên.",
    },
    {
        "code": "community_contributor",
        "title": "Đóng Góp Cộng Đồng",
        "tier": "Bạc",
        "description": "Đóng góp ít nhất 1 từ vựng mới vào kho dữ liệu công khai.",
    },
    {
        "code": "perfect_quiz_10",
        "title": "Chính Xác Tuyệt Đối",
        "tier": "Vàng",
        "description": "Đạt độ chính xác 100% trong bài tập từ 10 câu trở lên.",
    },
    {
        "code": "srs_reviewer_10",
        "title": "Bền Bỉ Ôn Tập SRS",
        "tier": "Bạc",
        "description": "Hoàn thành ít nhất 10 lượt ôn tập lặp lại ngắt quãng (SRS).",
    },
    {
        "code": "streak_3_days",
        "title": "Chuỗi Học 3 Ngày",
        "tier": "Vàng",
        "description": "Duy trì chuỗi ngày học liên tiếp từ 3 ngày trở lên.",
    },
    {
        "code": "four_skills_explorer",
        "title": "Toàn Diện 4 Kỹ Năng",
        "tier": "Vàng",
        "description": "Thực hành đủ cả 4 kỹ năng Nghe, Nói, Đọc, Viết.",
    },
    {
        "code": "level_completer",
        "title": "Chinh Phục Bài Học",
        "tier": "Đồng",
        "description": "Hoàn thành bài học theo cấp độ đầu tiên.",
    },
]

# Mẹo nhận diện & giải thích cho các chữ cái hay nhầm lẫn
KANA_NOTES = {
    "し": "Chữ し (shi) nét móc hướng lên sang phải; lưu ý phát âm nhẹ như 'shi', khác với ち (chi).",
    "ち": "Chữ ち (chi) thuộc hàng Ta (ta, chi, tsu, te, to), không đọc là 'ti'.",
    "つ": "Chữ つ (tsu) thuộc hàng Ta, đọc bật âm đầu lưỡi 'tsu'. Chữ つ nhỏ (っ) dùng làm âm ngắt gấp đôi phụ âm sau.",
    "ふ": "Chữ ふ (fu) thuộc hàng Ha (ha, hi, fu, he, ho), phát âm môi nhẹ giữa 'fu' và 'hu'.",
    "は": "Chữ は đọc là 'ha' trong từ vựng thông thường, nhưng khi làm trợ từ chủ đề trong câu thì đọc là 'wa'.",
    "へ": "Chữ へ đọc là 'he', nhưng khi đóng vai trò trợ từ chỉ phương hướng di chuyển thì đọc là 'e'.",
    "を": "Chữ を (wo/o) hầu như chỉ dùng làm trợ từ chỉ tân ngữ trực tiếp đứng trước động từ hành động.",
    "ん": "Chữ ん (n) là âm mũi duy nhất đứng độc lập, không bao giờ đứng đầu một từ tiếng Nhật chuẩn.",
    "シ": "Katakana シ (shi) có 2 nét chấm xếp dọc từ trên xuống và nét hất từ dưới lên (dễ nhầm với ツ).",
    "ツ": "Katakana ツ (tsu) có 2 nét chấm xếp ngang ở trên và nét phẩy kéo từ trên xuống dưới (dễ nhầm với シ).",
    "ソ": "Katakana ソ (so) có nét chấm trên nằm ngang gần nhau và nét phẩy kéo từ trên xuống (dễ nhầm với ン).",
    "ン": "Katakana ン (n) có nét chấm nằm nghiêng bên trái và nét hất kéo từ dưới lên trên (dễ nhầm với ソ).",
    "ぬ": "Hiragana ぬ (nu) có vòng xoắn nhỏ ở đuôi, khác với chữ め (me) không có vòng xoắn ở đuôi.",
    "め": "Hiragana め (me) kết thúc bằng nét vòng thoáng, không thắt nút ở cuối như chữ ぬ (nu).",
    "る": "Hiragana る (ru) có vòng khép tròn ở cuối nét, khác với ろ (ro) kết thúc mở.",
    "ろ": "Hiragana ろ (ro) giống chữ る nhưng phần đuôi không cuộn vòng lại.",
}

# Bài học theo cấp độ từ Cơ bản đến Nâng cao
LESSONS_BY_LEVEL = [
    {
        "id": "lesson_01",
        "levelOrder": 1,
        "levelName": "Cấp độ 1: Nhập môn Bảng chữ cái",
        "title": "Bài 1: Hiragana nền tảng (Hàng A đến Hàng Na)",
        "summary": "Làm quen 5 nguyên âm gốc và 25 chữ Hiragana đầu tiên cùng từ ghép cơ bản.",
        "xpReward": 30,
        "grammarPoint": {
            "title": "Nguyên âm gốc và nhịp phách (Mora) trong tiếng Nhật",
            "content": "Mỗi chữ Kana tương ứng với 1 phách âm thanh đều nhau. Năm nguyên âm あ (a), い (i), う (u), え (e), お (o) là nền tảng ghép nên toàn bộ các hàng phụ âm phía sau.",
        },
        "itemFilter": {
            "kanaScript": "hiragana",
            "kanaRows": ["a", "ka", "sa", "ta", "na"],
            "vocabTopics": ["Từ vựng Hàng A và Ka", "Từ vựng Hàng Sa - Ta - Na"],
        },
        "dialogue": [
            {
                "speaker": "A",
                "tokens": [
                    {"jp": "ここ", "romaji": "koko", "vi": "Chỗ này"},
                    {"jp": "は", "romaji": "wa", "vi": "Trợ từ chủ đề (đọc là wa)"},
                    {"jp": "えき", "romaji": "eki", "vi": "Nhà ga"},
                    {"jp": "です", "romaji": "desu", "vi": "Là (thể lịch sự)"},
                ],
                "vi": "Chỗ này là nhà ga.",
            },
            {
                "speaker": "B",
                "tokens": [
                    {"jp": "あき", "romaji": "aki", "vi": "Mùa thu"},
                    {"jp": "の", "romaji": "no", "vi": "Trợ từ sở hữu / nối danh từ (của)"},
                    {"jp": "つき", "romaji": "tsuki", "vi": "Mặt trăng"},
                    {"jp": "は", "romaji": "wa", "vi": "Trợ từ chủ đề"},
                    {"jp": "きれい", "romaji": "kirei", "vi": "Đẹp"},
                    {"jp": "です", "romaji": "desu", "vi": "Là / Thì (lịch sự)"},
                ],
                "vi": "Mặt trăng của mùa thu thì đẹp.",
            },
        ],
    },
    {
        "id": "lesson_02",
        "levelOrder": 1,
        "levelName": "Cấp độ 1: Nhập môn Bảng chữ cái",
        "title": "Bài 2: Hoàn thiện Hiragana (Hàng Ha đến Wa & Âm đục)",
        "summary": "Nắm trọn 46 chữ Hiragana cơ bản và quy tắc biến âm đục tenten, maru.",
        "xpReward": 35,
        "grammarPoint": {
            "title": "Quy tắc biến âm đục (Dakuon) và âm bán đục (Handakuon)",
            "content": "Thêm dấu hai phẩy (tenten) biến hàng K -> G, S -> Z, T -> D, H -> B. Thêm dấu tròn nhỏ (maru) biến hàng H -> P (pa, pi, pu, pe, po).",
        },
        "itemFilter": {
            "kanaScript": "hiragana",
            "kanaRows": ["ha", "ma", "ya", "ra", "wa", "ga", "za", "da", "ba", "pa"],
            "vocabTopics": ["Từ vựng Hàng Ha đến Wa"],
        },
        "dialogue": [
            {
                "speaker": "A",
                "tokens": [
                    {"jp": "わたし", "romaji": "watashi", "vi": "Tôi"},
                    {"jp": "は", "romaji": "wa", "vi": "Trợ từ chủ đề"},
                    {"jp": "ほん", "romaji": "hon", "vi": "Quyển sách"},
                    {"jp": "を", "romaji": "wo", "vi": "Trợ từ chỉ tân ngữ trực tiếp"},
                    {"jp": "よみます", "romaji": "yomimasu", "vi": "Đọc (lịch sự)"},
                ],
                "vi": "Tôi đọc sách.",
            },
            {
                "speaker": "B",
                "tokens": [
                    {"jp": "はる", "romaji": "haru", "vi": "Mùa xuân"},
                    {"jp": "の", "romaji": "no", "vi": "Của"},
                    {"jp": "さくら", "romaji": "sakura", "vi": "Hoa anh đào"},
                    {"jp": "が", "romaji": "ga", "vi": "Trợ từ nhấn mạnh chủ ngữ"},
                    {"jp": "すき", "romaji": "suki", "vi": "Yêu thích"},
                    {"jp": "です", "romaji": "desu", "vi": "Lịch sự"},
                ],
                "vi": "Tôi thích hoa anh đào mùa xuân.",
            },
        ],
    },
    {
        "id": "lesson_03",
        "levelOrder": 1,
        "levelName": "Cấp độ 1: Nhập môn Bảng chữ cái",
        "title": "Bài 3: Katakana & Từ vựng ngoại lai thông dụng",
        "summary": "Nhận diện bảng chữ cứng Katakana và cách đọc trường âm trong từ mượn tiếng Anh.",
        "xpReward": 40,
        "grammarPoint": {
            "title": "Cách dùng Katakana và dấu trường âm (ー)",
            "content": "Katakana dùng để phiên âm từ nước ngoài, tên quốc gia và từ tượng thanh. Dấu gạch ngang dài (ー) kéo dài nguyên âm đứng ngay trước nó thêm 1 phách (ví dụ: コーヒー = ko-o-hi-i).",
        },
        "itemFilter": {
            "kanaScript": "katakana",
            "kanaRows": ["a", "ka", "sa", "ta", "na", "ha", "ma", "ya", "ra", "wa"],
            "vocabTopics": ["Từ vựng Katakana thông dụng"],
        },
        "dialogue": [
            {
                "speaker": "A",
                "tokens": [
                    {"jp": "あさ", "romaji": "asa", "vi": "Buổi sáng"},
                    {"jp": "パン", "romaji": "pan", "vi": "Bánh mì"},
                    {"jp": "と", "romaji": "to", "vi": "Và (nối hai danh từ)"},
                    {"jp": "コーヒー", "romaji": "koohii", "vi": "Cà phê"},
                    {"jp": "を", "romaji": "wo", "vi": "Trợ từ tân ngữ"},
                    {"jp": "ください", "romaji": "kudasai", "vi": "Làm ơn cho tôi"},
                ],
                "vi": "Buổi sáng làm ơn cho tôi bánh mì và cà phê.",
            },
            {
                "speaker": "B",
                "tokens": [
                    {"jp": "コンビニ", "romaji": "konbini", "vi": "Cửa hàng tiện lợi"},
                    {"jp": "で", "romaji": "de", "vi": "Ở / Tại (nơi diễn ra hành động)"},
                    {"jp": "ノート", "romaji": "nooto", "vi": "Quyển vở"},
                    {"jp": "を", "romaji": "wo", "vi": "Trợ từ tân ngữ"},
                    {"jp": "かいます", "romaji": "kaimasu", "vi": "Mua (lịch sự)"},
                ],
                "vi": "Tôi mua quyển vở ở cửa hàng tiện lợi.",
            },
        ],
    },
    {
        "id": "lesson_04",
        "levelOrder": 2,
        "levelName": "Cấp độ 2: Giao tiếp Sơ cấp N5",
        "title": "Bài 4: Chào hỏi & Giới thiệu bản thân (A は B です)",
        "summary": "Mẫu câu khẳng định, phủ định, nghi vấn cơ bản và nghi thức giao tiếp hàng ngày.",
        "xpReward": 45,
        "grammarPoint": {
            "title": "Mẫu câu danh từ: N1 は N2 です / ですか",
            "content": "Trợ từ は (đọc là 'wa') đánh dấu chủ đề của câu. Đặt です ở cuối câu để thể hiện sự lịch sự. Thêm か vào sau です (ですか) để tạo câu hỏi nghi vấn mà không cần đảo ngữ.",
        },
        "itemFilter": {
            "kanaScript": "hiragana",
            "kanaRows": [],
            "vocabTopics": ["Chào hỏi và Giao tiếp"],
        },
        "dialogue": [
            {
                "speaker": "Nam",
                "tokens": [
                    {"jp": "はじめまして", "romaji": "hajimemashite", "vi": "Rất vui được làm quen"},
                    {"jp": "わたし", "romaji": "watashi", "vi": "Tôi"},
                    {"jp": "は", "romaji": "wa", "vi": "Thì / Là (trợ từ chủ đề)"},
                    {"jp": "ナム", "romaji": "Namu", "vi": "Nam (tên riêng)"},
                    {"jp": "です", "romaji": "desu", "vi": "Là (lịch sự)"},
                ],
                "vi": "Rất vui được làm quen. Tôi là Nam.",
            },
            {
                "speaker": "Tanaka",
                "tokens": [
                    {"jp": "こんにちは", "romaji": "konnichiwa", "vi": "Xin chào"},
                    {"jp": "にほんご", "romaji": "nihongo", "vi": "Tiếng Nhật"},
                    {"jp": "の", "romaji": "no", "vi": "Của / Thuộc về"},
                    {"jp": "せんせい", "romaji": "sensei", "vi": "Giáo viên"},
                    {"jp": "です", "romaji": "desu", "vi": "Là (lịch sự)"},
                ],
                "vi": "Xin chào. Tôi là giáo viên tiếng Nhật.",
            },
        ],
    },
    {
        "id": "lesson_05",
        "levelOrder": 2,
        "levelName": "Cấp độ 2: Giao tiếp Sơ cấp N5",
        "title": "Bài 5: Trường học, Đời sống & Trợ từ hành động",
        "summary": "Sử dụng trợ từ へ (phương hướng), を (tân ngữ), と (cùng với) trong sinh hoạt hàng ngày.",
        "xpReward": 50,
        "grammarPoint": {
            "title": "Phân biệt các trợ từ へ (e), を (o) và と (to)",
            "content": "1) Địa điểm + へ + いきます (Đi đến địa điểm). 2) Danh từ + を + Động từ (Thực hiện hành động lên tân ngữ, vd: ごはんを たべます). 3) Người + と + Động từ (Làm việc gì cùng với ai).",
        },
        "itemFilter": {
            "kanaScript": "hiragana",
            "kanaRows": [],
            "vocabTopics": ["Trường học và Đời sống N5"],
        },
        "dialogue": [
            {
                "speaker": "A",
                "tokens": [
                    {"jp": "あした", "romaji": "ashita", "vi": "Ngày mai"},
                    {"jp": "ともだち", "romaji": "tomodachi", "vi": "Bạn bè"},
                    {"jp": "と", "romaji": "to", "vi": "Cùng với"},
                    {"jp": "がっこう", "romaji": "gakkou", "vi": "Trường học"},
                    {"jp": "へ", "romaji": "e", "vi": "Đến (trợ từ chỉ hướng)"},
                    {"jp": "いきます", "romaji": "ikimasu", "vi": "Đi"},
                ],
                "vi": "Ngày mai tôi đi đến trường cùng với bạn.",
            },
            {
                "speaker": "B",
                "tokens": [
                    {"jp": "きょう", "romaji": "kyou", "vi": "Hôm nay"},
                    {"jp": "かぞく", "romaji": "kazoku", "vi": "Gia đình"},
                    {"jp": "と", "romaji": "to", "vi": "Cùng với"},
                    {"jp": "ごはん", "romaji": "gohan", "vi": "Bữa cơm"},
                    {"jp": "を", "romaji": "wo", "vi": "Trợ từ tân ngữ"},
                    {"jp": "たべます", "romaji": "tabemasu", "vi": "Ăn"},
                ],
                "vi": "Hôm nay tôi ăn cơm cùng với gia đình.",
            },
        ],
    },
    {
        "id": "lesson_06",
        "levelOrder": 3,
        "levelName": "Cấp độ 3: Ứng dụng Nâng cao (Âm ghép & Hội thoại mở rộng)",
        "title": "Bài 6: Âm ghép Yoon & Diễn đạt mong muốn (～たいです)",
        "summary": "Làm chủ 33 âm ghép (kya, sha, cha, ryo...) và cách nói mong muốn đi du lịch, học tập.",
        "xpReward": 60,
        "grammarPoint": {
            "title": "Âm ghép (Yoon) và cấu trúc mong muốn V-たいです",
            "content": "Khi ghép cột I (き, し, ち...) với ゃ, ゅ, ょ nhỏ, hai chữ đọc gộp thành 1 âm tiết (vd: りょこう = ryokou - du lịch, khác với りよ). Bỏ đuôi ます của động từ, thêm たいです để diễn tả 'muốn làm gì' (vd: いきます -> いきたいです: muốn đi).",
        },
        "itemFilter": {
            "kanaScript": "hiragana",
            "kanaRows": ["kya", "sha", "cha", "nya", "hya", "mya", "rya", "gya", "ja", "bya", "pya"],
            "vocabTopics": ["Trường học và Đời sống N5", "Từ vựng Katakana thông dụng"],
        },
        "dialogue": [
            {
                "speaker": "A",
                "tokens": [
                    {"jp": "らいねん", "romaji": "rainen", "vi": "Năm sau"},
                    {"jp": "にほん", "romaji": "nihon", "vi": "Nhật Bản"},
                    {"jp": "へ", "romaji": "e", "vi": "Đến (phương hướng)"},
                    {"jp": "りょこう", "romaji": "ryokou", "vi": "Du lịch"},
                    {"jp": "に", "romaji": "ni", "vi": "Để (mục đích di chuyển)"},
                    {"jp": "いきたいです", "romaji": "ikitai desu", "vi": "Muốn đi"},
                ],
                "vi": "Năm sau tôi muốn đi du lịch đến Nhật Bản.",
            },
            {
                "speaker": "B",
                "tokens": [
                    {"jp": "まいにち", "romaji": "mainichi", "vi": "Mỗi ngày"},
                    {"jp": "にほんご", "romaji": "nihongo", "vi": "Tiếng Nhật"},
                    {"jp": "を", "romaji": "wo", "vi": "Trợ từ tân ngữ"},
                    {"jp": "べんきょうします", "romaji": "benkyou shimasu", "vi": "Học tập"},
                ],
                "vi": "Mỗi ngày tôi đều học tiếng Nhật.",
            },
        ],
    },
]

# Bộ câu hỏi Điền từ & Ngữ pháp tương tác (kèm giải thích lý do đúng/sai chi tiết)
GRAMMAR_FILL_EXERCISES = [
    {
        "id": "gf_01",
        "level": "Sơ cấp N5",
        "sentence": "わたし [ ___ ] がくせいです。",
        "translation": "Tôi là học sinh.",
        "audioText": "わたしはがくせいです",
        "answer": "は",
        "accepted": ["は", "wa", "ha"],
        "choices": ["は", "を", "へ", "に"],
        "explanation": "Dùng trợ từ は (viết là は nhưng đọc là 'wa') để đánh dấu chủ đề 'わたし' (Tôi) trong mẫu câu danh từ A は B です.",
    },
    {
        "id": "gf_02",
        "level": "Sơ cấp N5",
        "sentence": "あさごはんの パン [ ___ ] たべます。",
        "translation": "Tôi ăn bánh mì bữa sáng.",
        "audioText": "あさごはんのパンをたべます",
        "answer": "を",
        "accepted": ["を", "wo", "o"],
        "choices": ["を", "は", "へ", "と"],
        "explanation": "Trợ từ を đứng sau danh từ 'パン' (bánh mì) để chỉ tân ngữ trực tiếp chịu tác động của động từ 'たべます' (ăn).",
    },
    {
        "id": "gf_03",
        "level": "Sơ cấp N5",
        "sentence": "あした がっこう [ ___ ] いきます。",
        "translation": "Ngày mai tôi đi đến trường.",
        "audioText": "あしたがっこうへいきます",
        "answer": "へ",
        "accepted": ["へ", "e", "he"],
        "choices": ["へ", "を", "の", "で"],
        "explanation": "Đi với động từ di chuyển 'いきます' (đi), ta dùng trợ từ へ (đọc là 'e') sau địa điểm 'がっこう' để chỉ hướng di chuyển.",
    },
    {
        "id": "gf_04",
        "level": "Sơ cấp N5",
        "sentence": "にほんご [ ___ ] せんせいです。",
        "translation": "Là giáo viên tiếng Nhật.",
        "audioText": "にほんごのせんせいです",
        "answer": "の",
        "accepted": ["の", "no"],
        "choices": ["の", "を", "へ", "が"],
        "explanation": "Trợ từ の dùng để nối hai danh từ (N1 の N2), trong đó N1 ('にほんご' - tiếng Nhật) bổ nghĩa chuyên môn/sở hữu cho N2 ('せんせい' - giáo viên).",
    },
    {
        "id": "gf_05",
        "level": "Sơ cấp N5",
        "sentence": "ともだち [ ___ ] えきへ いきます。",
        "translation": "Tôi đi đến nhà ga cùng với bạn.",
        "audioText": "ともだちとえきへいきます",
        "answer": "と",
        "accepted": ["と", "to"],
        "choices": ["と", "を", "の", "か"],
        "explanation": "Trợ từ と đặt sau danh từ chỉ người ('ともだち' - bạn bè) mang nghĩa 'cùng với ai đó' thực hiện hành động.",
    },
    {
        "id": "gf_06",
        "level": "Sơ cấp N5",
        "sentence": "コンビニ [ ___ ] コーヒーを かいます。",
        "translation": "Tôi mua cà phê ở cửa hàng tiện lợi.",
        "audioText": "コンビニでコーヒーをかいます",
        "answer": "で",
        "accepted": ["で", "de"],
        "choices": ["で", "へ", "を", "と"],
        "explanation": "Trợ từ で đặt sau địa điểm ('コンビニ') để chỉ nơi diễn ra hành động ('かいます' - mua). Không dùng へ vì đây không phải động từ di chuyển.",
    },
    {
        "id": "gf_07",
        "level": "Sơ cấp N5",
        "sentence": "ここ [ ___ ] えきですか。",
        "translation": "Chỗ này có phải là nhà ga không?",
        "audioText": "ここはえきですか",
        "answer": "は",
        "accepted": ["は", "wa", "ha"],
        "choices": ["は", "を", "と", "で"],
        "explanation": "Câu nghi vấn N1 は N2 ですか giữ nguyên trợ từ chủ đề は sau 'ここ' (chỗ này) và thêm か ở cuối câu.",
    },
    {
        "id": "gf_08",
        "level": "Nâng cao N5+",
        "sentence": "にほんへ りょこうに [ ___ ] です。",
        "translation": "Tôi muốn đi du lịch đến Nhật Bản.",
        "audioText": "にほんへりょこうにいきたいです",
        "answer": "いきたい",
        "accepted": ["いきたい", "ikitai"],
        "choices": ["いきたい", "いきます", "いって", "いく"],
        "explanation": "Để diễn tả mong muốn của bản thân, bỏ ます ở 'いきます' rồi cộng 'たいです' -> 'いきたいです' (muốn đi). Lưu ý 'いきます' không đứng trực tiếp trước 'です'.",
    },
]

# Các câu mẫu luyện Nói (Thu âm & Nhận diện giọng nói) và luyện Viết
SPEAKING_PRACTICE_ITEMS = [
    {
        "id": "sp_01",
        "level": "Nhập môn",
        "jp": "おはようございます",
        "romaji": "ohayou gozaimasu",
        "vi": "Chào buổi sáng (lịch sự)",
        "tip": "Kéo dài trường âm 'you' thêm 1 nhịp và hạ giọng nhẹ ở cuối câu 'masu'.",
    },
    {
        "id": "sp_02",
        "level": "Nhập môn",
        "jp": "ありがとうございます",
        "romaji": "arigatou gozaimasu",
        "vi": "Xin cảm ơn rất nhiều",
        "tip": "Âm 'ga' đọc nhẹ, chú ý trường âm 'tou' kéo dài rõ ràng.",
    },
    {
        "id": "sp_03",
        "level": "Sơ cấp N5",
        "jp": "はじめまして、よろしくおねがいします",
        "romaji": "hajimemashite, yoroshiku onegaishimasu",
        "vi": "Rất vui được làm quen, mong nhận được sự giúp đỡ",
        "tip": "Âm 'shi' trong 'mashite' và 'yoroshiku' lướt nhanh, rõ chữ 'onegai'.",
    },
    {
        "id": "sp_04",
        "level": "Sơ cấp N5",
        "jp": "すみません、えきはどこですか",
        "romaji": "sumimasen, eki wa doko desu ka",
        "vi": "Xin lỗi, cho hỏi nhà ga ở đâu ạ?",
        "tip": "Lên giọng nhẹ ở chữ 'ka' cuối câu để biểu thị câu hỏi lịch sự.",
    },
    {
        "id": "sp_05",
        "level": "Sơ cấp N5",
        "jp": "まいにちにほんごをべんきょうします",
        "romaji": "mainichi nihongo wo benkyou shimasu",
        "vi": "Mỗi ngày tôi đều học tiếng Nhật",
        "tip": "Chú ý âm ghép 'kyou' đọc liền một hơi và kéo dài trường âm 'u'.",
    },
    {
        "id": "sp_06",
        "level": "Nâng cao N5+",
        "jp": "らいねんにほんへいきたいです",
        "romaji": "rainen nihon e ikitai desu",
        "vi": "Năm sau tôi muốn đi Nhật Bản",
        "tip": "Âm 'n' cuối chữ 'rainen' và 'nihon' giữ đủ 1 nhịp phách.",
    },
]
