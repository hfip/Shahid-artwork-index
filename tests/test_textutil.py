from shahid_index.textutil import normalize_search_text, normalize_title


def test_normalize_search_text_folds_arabic_letters_and_marks():
    assert normalize_search_text("أحمد") == "احمد"
    assert normalize_search_text("إيمان") == "ايمان"
    assert normalize_search_text("آمال") == "امال"
    assert normalize_search_text("ٱقرأ") == "اقرا"
    assert normalize_search_text("مدرسة") == "مدرسه"
    assert normalize_search_text("مستشفى") == "مستشفي"
    assert normalize_search_text("مؤمن") == "مومن"
    assert normalize_search_text("سائل") == "سايل"
    assert normalize_search_text("مَدْرَسَة") == "مدرسه"
    assert normalize_search_text("مـدرسـة") == "مدرسه"
    assert normalize_search_text("Hello WORLD") == "hello world"


def test_normalize_title_still_used_for_matching():
    assert normalize_title("أحمد") == "احمد"
