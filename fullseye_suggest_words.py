# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""fullseye_suggest_words — the words of the suggestion box, in the languages of the other windows."""

#: In this order after English.
LANGUAGES = ("ja", "zh", "tw", "ko", "de", "hi")
WORDS = {
    "Suggestion box": ("目安箱", "意见箱", "意見箱", "의견함", "Kummerkasten", "सुझाव पेटी"),
    "Suggestion box…": ("目安箱…", "意见箱…", "意見箱…", "의견함…", "Kummerkasten…", "सुझाव पेटी…"),
    "Tell in a few words what is troublesome, what you wish for or what you liked. Any language is fine.": (
        "困った事・ほしい物・よかった事を、ひとことどうぞ。日本語のままで構いません。", "遇到的困难、希望有的功能、觉得好的地方，请写一句。用中文写即可。", "遇到的困難、希望有的功能、覺得好的地方，請寫一句。用中文寫即可。",
        "곤란했던 점, 있으면 좋겠다는 것, 좋았던 점을 한마디 적어 주세요. 한국어로 쓰셔도 됩니다.", "Was stört, was wünschen Sie sich, was war gut? Ein paar Worte genügen, gern auf Deutsch.",
        "परेशानी, इच्छा या अच्छी लगी बात, कुछ शब्दों में लिखें। हिन्दी में लिख सकते हैं।"),
    "Mail is read by the author only, GitHub by everybody.": (
        "メールは作者だけ、GitHub は誰でも読めます。", "邮件只有作者能看到，GitHub 所有人都能看到。", "郵件只有作者能看到，GitHub 所有人都能看到。", "메일은 만든 사람만, GitHub는 누구나 읽을 수 있습니다.",
        "E-Mail liest nur der Autor, GitHub können alle lesen.", "मेल केवल लेखक पढ़ता है, GitHub सब पढ़ सकते हैं।"),
    "GitHub can be read by everybody.": ("GitHub は誰でも読めます。", "GitHub 所有人都能看到。", "GitHub 所有人都能看到。", "GitHub는 누구나 읽을 수 있습니다.", "GitHub können alle lesen.", "GitHub सब पढ़ सकते हैं।"),
    "Something is troublesome": ("困った", "遇到困难", "遇到困難", "곤란했다", "Etwas stört", "परेशानी हुई"),
    "I wish for something": ("ほしい", "希望有", "希望有", "있으면 좋겠다", "Ich wünsche mir etwas", "कुछ चाहिए"),
    "I liked something": ("よかった", "觉得很好", "覺得很好", "좋았다", "Etwas war gut", "अच्छा लगा"),
    "In a few words": ("ひとこと", "一句话", "一句話", "한마디", "In wenigen Worten", "कुछ शब्दों में"),
    "Add the versions, the operator and the message": (
        "版・機能の名前・出た言葉を添える", "附上版本、功能名称和出现的提示", "附上版本、功能名稱和出現的提示", "버전, 기능 이름, 표시된 메시지를 덧붙이기", "Versionen, Operator und Meldung beifügen",
        "संस्करण, ऑपरेटर और संदेश जोड़ें"),
    "This text will be handed over. You can change it": (
        "送る文(ここで直せます)", "将要交出的文字（可在此修改）", "將要交出的文字（可在此修改）", "넘길 글(여기서 고칠 수 있습니다)", "Dieser Text wird übergeben. Sie können ihn ändern",
        "यह पाठ सौंपा जाएगा। इसे यहाँ बदल सकते हैं"),
    "Title": ("題", "标题", "標題", "제목", "Titel", "शीर्षक"),
    "Make it again from the fields above": ("上の欄から作り直す", "根据上面的栏重新生成", "依上面的欄位重新產生", "위 칸에서 다시 만들기", "Aus den Feldern oben neu erstellen", "ऊपर के खानों से फिर बनाएँ"),
    "Pictures, names of files and folders, your name and the name of the computer are left out, written as […].": (
        "画像は入りません。ファイルとフォルダの名前、利用者名、コンピュータ名は […] に伏せます。", "不包含图像。文件名、文件夹名、用户名和计算机名写作 […]。", "不包含影像。檔案名稱、資料夾名稱、使用者名稱和電腦名稱寫作 […]。",
        "이미지는 들어가지 않습니다. 파일과 폴더 이름, 사용자 이름, 컴퓨터 이름은 […]로 가립니다.",
        "Bilder kommen nicht hinein. Namen von Dateien und Ordnern, Ihr Name und der des Computers werden zu […].",
        "चित्र नहीं जाते। फ़ाइल, फ़ोल्डर, उपयोगकर्ता और कंप्यूटर के नाम […] लिखे जाते हैं।"),
    "Send to the author only (mail)": ("作者だけに送る(メール)", "只发给作者（邮件）", "只寄給作者（郵件）", "만든 사람에게만 보내기(메일)", "Nur an den Autor senden (E-Mail)", "केवल लेखक को भेजें (मेल)"),
    "Write where everybody can read it (GitHub)": (
        "みんなに見える所に書く(GitHub)", "写在大家都能看到的地方（GitHub）", "寫在大家都能看到的地方（GitHub）", "모두가 볼 수 있는 곳에 쓰기(GitHub)", "Schreiben, wo alle es lesen (GitHub)",
        "जहाँ सब पढ़ सकें वहाँ लिखें (GitHub)"),
    "Copy the text": ("文をコピー", "复制文字", "複製文字", "글 복사", "Text kopieren", "पाठ कॉपी करें"),
    "Cancel": ("やめる", "取消", "取消", "그만두기", "Abbrechen", "रद्द करें"),
    "Nothing is sent by itself. A button only opens a draft in your browser or mail program; you send it there.": (
        "自動では何も送りません。ボタンは、ブラウザやメールの道具に下書きを開くだけです。送るのはそこでご自身が行います。", "不会自动发送任何内容。按钮只在浏览器或邮件程序中打开草稿，由您自己发送。",
        "不會自動傳送任何內容。按鈕只在瀏覽器或郵件程式中開啟草稿，由您自己傳送。", "자동으로 보내는 것은 없습니다. 버튼은 브라우저나 메일 프로그램에 초안을 열 뿐이며, 보내는 것은 직접 합니다.",
        "Nichts wird von selbst gesendet. Ein Knopf öffnet nur einen Entwurf im Browser oder Mailprogramm; senden müssen Sie dort selbst.",
        "अपने आप कुछ नहीं भेजा जाता। बटन केवल ब्राउज़र या मेल प्रोग्राम में मसौदा खोलता है; भेजते आप स्वयं हैं।"),
    "The text is too long for a link: %s copies it and opens an empty page, where you paste it.": (
        "文が長くてリンクに入りません。「%s」を押すと、文をコピーして空の用紙を開きます。そこに貼り付けてください。", "文字太长，放不进链接。按“%s”会复制文字并打开空白页面，请在那里粘贴。",
        "文字太長，放不進連結。按「%s」會複製文字並開啟空白頁面，請在那裡貼上。", "글이 길어 링크에 들어가지 않습니다. “%s”를 누르면 글을 복사하고 빈 양식을 엽니다. 거기에 붙여 넣으세요.",
        "Der Text ist zu lang für einen Link: „%s“ kopiert ihn und öffnet ein leeres Formular, in das Sie ihn einfügen.",
        "पाठ लिंक के लिए बहुत लंबा है: “%s” उसे कॉपी करके खाली पन्ना खोलता है, वहाँ चिपकाएँ।"),
    "Mail goes to: %s": ("メールの宛先: %s", "收件人：%s", "收件人：%s", "받는 사람: %s", "E-Mail geht an: %s", "मेल यहाँ जाएगा: %s"),
    "Something that should not go out was replaced by […]. Read the text again, then press once more.": (
        "外に出さない物が見つかったので […] に直しました。文をもう一度見てから、もう一度押してください。", "发现不应外传的内容，已替换为 […]。请再看一遍文字，然后再按一次。", "發現不應外傳的內容，已替換為 […]。請再看一遍文字，然後再按一次。",
        "밖으로 나가면 안 되는 내용을 […]로 바꾸었습니다. 글을 다시 읽고 한 번 더 누르세요.", "Etwas, das nicht hinausgehen soll, wurde durch […] ersetzt. Lesen Sie den Text noch einmal und drücken Sie erneut.",
        "जो बाहर नहीं जाना चाहिए उसे […] से बदला गया। पाठ फिर पढ़ें, फिर एक बार और दबाएँ।"),
    "Copied. Nothing has been sent.": ("コピーしました。まだ何も送っていません。", "已复制。尚未发送任何内容。", "已複製。尚未傳送任何內容。", "복사했습니다. 아직 아무것도 보내지 않았습니다.", "Kopiert. Es wurde nichts gesendet.",
                                       "कॉपी हो गया। अभी कुछ नहीं भेजा गया।"),
    "The draft is open. You send it there.": ("下書きを開きました。送るのは、開いた先でご自身が行います。", "草稿已打开。请在那里自行发送。", "草稿已開啟。請在那裡自行傳送。", "초안을 열었습니다. 보내는 것은 거기서 직접 합니다.",
                                              "Der Entwurf ist offen. Senden Sie ihn dort.", "मसौदा खुल गया। वहाँ से आप स्वयं भेजें।"),
    "The text is copied and the page is open. Paste the text there.": (
        "文をコピーして、用紙を開きました。そこに貼り付けてください。", "文字已复制，页面已打开。请在那里粘贴。", "文字已複製，頁面已開啟。請在那裡貼上。", "글을 복사하고 양식을 열었습니다. 거기에 붙여 넣으세요.",
        "Der Text ist kopiert, die Seite ist offen. Fügen Sie ihn dort ein.", "पाठ कॉपी हो गया और पन्ना खुल गया। वहाँ चिपकाएँ।"),
    "It could not be opened. Copy the text instead.": ("開けませんでした。「文をコピー」を使ってください。", "无法打开。请改用复制文字。", "無法開啟。請改用複製文字。", "열 수 없습니다. 글을 복사해 주세요.",
                                                       "Es ließ sich nicht öffnen. Kopieren Sie stattdessen den Text.", "नहीं खुल सका। इसके बदले पाठ कॉपी करें।"),
    "The text is not kept. Close once more to throw it away.": ("文は残りません。消してよければ、もう一度閉じてください。", "文字不会保留。再关闭一次即丢弃。", "文字不會保留。再關閉一次即捨棄。", "글은 남지 않습니다. 버리려면 한 번 더 닫으세요.",
                                                                "Der Text wird nicht aufbewahrt. Noch einmal schließen, um ihn zu verwerfen.", "पाठ रखा नहीं जाता। छोड़ने के लिए एक बार और बंद करें।"),
}


def _word(text, code="en"):
    """*text* in the language *code*; English for a language without words."""
    return WORDS[text][LANGUAGES.index(code)] if code in LANGUAGES else text
