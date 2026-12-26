# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Every word about times that a window shows, in one table. English is the key.

UNREVIEWED: the translations were written together with the program and have not been read by a native speaker. ``REVIEWED`` names the
languages that somebody has checked; it is empty.
"""
from __future__ import annotations

LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "fr")           # English, Japanese, Simplified and Traditional Chinese, Korean, German, French
REVIEWED = ()

WORDS = {
    # the picture window
    "first run %s": ("初回 %s", "首次 %s", "首次 %s", "첫 실행 %s", "erster Lauf %s", "premier passage %s"),
    "all steps %s": ("全ステップ %s", "全部步骤 %s", "全部步驟 %s", "전체 단계 %s", "alle Schritte %s", "toutes les étapes %s"),
    "slowest: %s %s %%": ("最も遅い: %s %s %%", "最慢: %s %s %%", "最慢: %s %s %%", "가장 느림: %s %s %%", "am langsamsten: %s %s %%",
                          "la plus lente : %s %s %%"),
    "%s MP/s": ("%s MP/s", "%s MP/s", "%s MP/s", "%s MP/s", "%s MP/s", "%s MP/s"),
    "%s pictures/s": ("%s 枚/秒", "%s 张/秒", "%s 張/秒", "%s장/초", "%s Bilder/s", "%s images/s"),
    "running %s": ("実行中 %s", "运行中 %s", "執行中 %s", "실행 중 %s", "läuft %s", "en cours %s"),
    "step %s of %s: %s": ("ステップ %s / %s: %s", "步骤 %s / %s: %s", "步驟 %s / %s: %s", "단계 %s / %s: %s", "Schritt %s von %s: %s",
                          "étape %s sur %s : %s"),
    "about %s left": ("残り約 %s", "剩余约 %s", "剩餘約 %s", "약 %s 남음", "noch etwa %s", "encore environ %s"),
    "limit %s: pass": ("上限 %s: 合格", "上限 %s: 合格", "上限 %s: 合格", "한도 %s: 합격", "Grenze %s: erfüllt", "limite %s : respectée"),
    "limit %s: fail": ("上限 %s: 不合格", "上限 %s: 不合格", "上限 %s: 不合格", "한도 %s: 불합격", "Grenze %s: verfehlt", "limite %s : dépassée"),
    "%s of %s over": ("%s / %s 回が超過", "%s / %s 次超限", "%s / %s 次超限", "%s / %s회 초과", "%s von %s darüber", "%s sur %s au-dessus"),
    "min": ("最小", "最小", "最小", "최소", "min", "min"),
    "mean": ("平均", "平均", "平均", "평균", "Mittel", "moyenne"),
    "max": ("最大", "最大", "最大", "최대", "max", "max"),
    "p99": ("p99", "p99", "p99", "p99", "p99", "p99"),
    "jitter": ("ジッタ", "抖动", "抖動", "지터", "Schwankung", "gigue"),
    "Show megapixels per second": ("メガピクセル/秒を表示", "显示每秒百万像素", "顯示每秒百萬像素", "초당 메가픽셀 표시", "Megapixel pro Sekunde anzeigen",
                                   "Afficher les mégapixels par seconde"),
    # the pane "timing": what is told apart
    "start": ("起動", "启动", "啟動", "시작", "Start", "démarrage"),
    "load": ("準備", "加载", "載入", "로드", "Laden", "chargement"),
    "read": ("読み込み", "读取", "讀取", "읽기", "Lesen", "lecture"),
    "compute": ("計算", "计算", "計算", "계산", "Rechnen", "calcul"),
    "write": ("書き込み", "写入", "寫入", "쓰기", "Schreiben", "écriture"),
    "display": ("表示", "显示", "顯示", "표시", "Anzeige", "affichage"),
    "repeat": ("測定の反復", "测量重复", "測量重複", "측정 반복", "Messwiederholung", "répétitions de mesure"),
    "other": ("その他", "其他", "其他", "기타", "Sonstiges", "autre"),
    "whole": ("全体の待ち時間", "总等待时间", "總等待時間", "전체 대기 시간", "gesamte Wartezeit", "attente totale"),
    # headline
    "median of %s runs": ("%s 回の中央値", "%s 次的中位数", "%s 次的中位數", "%s회의 중앙값", "Median aus %s Läufen", "médiane de %s passages"),
    "one run": ("1 回のみ", "仅一次", "僅一次", "1회 실행", "ein Lauf", "un seul passage"),
    "first run, cold: not the speed": ("初回 (準備を含む): 速度ではない", "首次运行(冷): 不代表速度", "首次執行(冷): 不代表速度", "첫 실행(콜드): 속도가 아님",
                                      "erster Lauf, kalt: nicht das Tempo", "premier passage, à froid : pas la vitesse"),
    "mean of %s cycles": ("%s サイクルの平均", "%s 个周期的平均值", "%s 個週期的平均值", "%s 사이클의 평균", "Mittel aus %s Zyklen", "moyenne de %s cycles"),
    "%s threads busy": ("稼働スレッド %s", "忙碌线程 %s", "忙碌執行緒 %s", "사용 중 스레드 %s", "%s Threads aktiv", "%s threads actifs"),
    "%s × faster than before": ("以前の %s 倍速い", "比之前快 %s 倍", "比之前快 %s 倍", "이전보다 %s배 빠름", "%s × schneller als vorher", "%s × plus rapide qu'avant"),
    "%s × slower than before": ("以前の %s 倍遅い", "比之前慢 %s 倍", "比之前慢 %s 倍", "이전보다 %s배 느림", "%s × langsamer als vorher", "%s × plus lent qu'avant"),
    "no clear difference": ("明確な差なし", "无明显差异", "無明顯差異", "뚜렷한 차이 없음", "kein klarer Unterschied", "pas de différence nette"),
    "too few runs to compare": ("比較には回数が不足", "次数太少, 无法比较", "次數太少, 無法比較", "비교하기에 횟수 부족", "zu wenige Läufe zum Vergleich",
                                "trop peu de passages pour comparer"),
    "different: %s": ("条件が異なる: %s", "条件不同: %s", "條件不同: %s", "조건이 다름: %s", "verschieden: %s", "différent : %s"),
    "picture size": ("画像サイズ", "图像大小", "影像大小", "이미지 크기", "Bildgröße", "taille d'image"),
    "data type": ("データ型", "数据类型", "資料類型", "데이터 형식", "Datentyp", "type de données"),
    "device": ("装置", "设备", "裝置", "장치", "Gerät", "appareil"),
    "threads": ("スレッド", "线程", "執行緒", "스레드", "Threads", "threads"),
    "steps": ("ステップ", "步骤", "步驟", "단계", "Schritte", "étapes"),
    # the drawing
    "this run": ("今回", "本次", "本次", "이번", "jetzt", "maintenant"),
    "earlier run": ("以前", "之前", "之前", "이전", "vorher", "avant"),
    "thread %s": ("スレッド %s", "线程 %s", "執行緒 %s", "스레드 %s", "Thread %s", "thread %s"),
    "computing": ("計算中", "计算中", "計算中", "계산 중", "rechnet", "calcule"),
    "waiting": ("待機", "等待", "等待", "대기", "wartet", "attend"),
    "slowest": ("最も遅い", "最慢", "最慢", "가장 느림", "am langsamsten", "la plus lente"),
    "limit": ("上限", "上限", "上限", "한도", "Grenze", "limite"),
    "median": ("中央値", "中位数", "中位數", "중앙값", "Median", "médiane"),
    "run %s": ("%s 回目", "第 %s 次", "第 %s 次", "%s회차", "Lauf %s", "passage %s"),
    "+ %s more": ("他 %s", "另有 %s", "另有 %s", "외 %s개", "+ %s weitere", "+ %s autres"),
    "no bars were recorded": ("棒の記録なし", "没有记录时间条", "沒有記錄時間條", "기록된 막대 없음", "keine Balken aufgezeichnet", "aucune barre enregistrée"),
    # the table
    "Step": ("ステップ", "步骤", "步驟", "단계", "Schritt", "Étape"),
    "Time": ("時間", "时间", "時間", "시간", "Zeit", "Durée"),
    "Share": ("割合", "占比", "佔比", "비율", "Anteil", "Part"),
    "Middle half": ("中央の半数", "中间一半", "中間一半", "가운데 절반", "Mittlere Hälfte", "Moitié centrale"),
    "First": ("初回", "首次", "首次", "처음", "Erster", "Premier"),
    "Waiting": ("待機", "等待", "等待", "대기", "Wartet", "Attente"),
    "Before": ("以前", "之前", "之前", "이전", "Vorher", "Avant"),
    "Change": ("変化", "变化", "變化", "변화", "Änderung", "Écart"),
    # the criterion of the limit
    "99 % of the runs must keep it (p99 %s)": (
        "判定: 99 % の回が上限以内 (p99 %s)", "判定: 99 % 的次数须在上限内 (p99 %s)", "判定: 99 % 的次數須在上限內 (p99 %s)", "판정: 99 % 가 한도 이내 (p99 %s)",
        "99 % der Läufe müssen sie einhalten (p99 %s)", "99 % des passages doivent la respecter (p99 %s)"),
    "every run must keep it (longest %s)": (
        "判定: 1 回でも超えたら不合格 (最長 %s)", "判定: 超过一次即不合格 (最长 %s)", "判定: 超過一次即不合格 (最長 %s)", "판정: 한 번이라도 넘으면 불합격 (최장 %s)",
        "jeder Lauf muss sie einhalten (längster %s)", "chaque passage doit la respecter (le plus long %s)"),
    "One run over the limit fails": ("1 回でも上限を超えたら不合格", "超过上限一次即不合格", "超過上限一次即不合格", "한 번이라도 한도를 넘으면 불합격",
                                     "Ein Lauf über der Grenze: verfehlt", "Un seul passage au-delà : échec"),
    # buttons and menu
    "Show the computation": ("計算だけを表示", "仅显示计算", "僅顯示計算", "계산만 표시", "Nur das Rechnen zeigen", "Afficher le calcul"),
    "Show everything": ("すべて表示", "显示全部", "顯示全部", "모두 표시", "Alles zeigen", "Tout afficher"),
    "Zoom in": ("拡大", "放大", "放大", "확대", "Vergrößern", "Zoom avant"),
    "Zoom out": ("縮小", "缩小", "縮小", "축소", "Verkleinern", "Zoom arrière"),
    "Next drawing": ("次の図", "下一个图", "下一個圖", "다음 그림", "Nächste Darstellung", "Vue suivante"),
    "Copy table": ("表をコピー", "复制表格", "複製表格", "표 복사", "Tabelle kopieren", "Copier le tableau"),
    "Copy selected step": ("選択したステップをコピー", "复制所选步骤", "複製所選步驟", "선택한 단계 복사", "Gewählten Schritt kopieren", "Copier l'étape choisie"),
    "Copy as picture": ("画像としてコピー", "复制为图片", "複製為圖片", "그림으로 복사", "Als Bild kopieren", "Copier comme image"),
    "Save…": ("保存…", "保存…", "儲存…", "저장…", "Speichern…", "Enregistrer…"),
    "copied": ("コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "copié"),
    "saved: %s": ("保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "enregistré : %s"),
    "not possible: %s": ("できませんでした: %s", "无法完成: %s", "無法完成: %s", "할 수 없습니다: %s", "nicht möglich: %s", "impossible : %s"),
    "no step is selected": ("ステップが選択されていません", "未选择步骤", "未選擇步驟", "선택한 단계가 없습니다", "kein Schritt ist gewählt", "aucune étape choisie"),
}


def tr(text, code="en"):
    """*text* in the language *code*; English where a language or a word is missing."""
    if code not in LANGUAGES[1:] or text not in WORDS:
        return text
    return WORDS[text][LANGUAGES.index(code) - 1]
