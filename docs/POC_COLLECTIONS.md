# PoC の台帳と追加手順

ViEW2026 の案内ページは発表時点で凍結します。`docs/view2026/exhibits.json` の `frozen_ids` と `all` がその名簿で、`tools/gen_view2026_pages.py`、`tools/gen_view2026_story_gifs.py`、`tools/gen_view2026_thumbs.py`、`docs/view2026/ask/` は名簿の外を受け付けません。

ViEW2026 の後に作る PoC は `docs/pocs/exhibits.json` が正本です。`tools/gen_poc_pages.py` が `docs/pocs/index.md` と `docs/pocs/en/index.md` を作ります。ページの書き方は ViEW ページと同じ UTF-8・ja/en の生成ページで、ページの同期処理は共通化しています。

## 新しい PoC を足すとき

1. `examples/poc_<id>.py` と門を追加し、`docs/POC_QUALITY_CRITERIA.md`（英語版は `.en.md`）の Template A で入力・出力・真値・失敗側を確認する。図と字幕の数値は同じ実行から取る。
2. `PYTHONPATH=<この clone> py -3.11 examples/poc_<id>.py` で実行し、図を `docs/articles/assets/poc/<id>/` に置く。
3. `docs/pocs/exhibits.json` に `id`、ja/en の `title` と `summary`、`category`、必要なら `media_path` を追加する。`docs/view2026/exhibits.json` には追加しない。
4. `PYTHONPATH=<この clone> py -3.11 tools/gen_poc_pages.py`、続けて `PYTHONPATH=<この clone> py -3.11 tools/regen_all.py --check` を実行する。`tools/regen_all.py` を使うときは途中で止めず、最後に 1 回だけ回す。
5. 博物館の記事にも載せるときだけ `docs/articles/exhibits/poc_captions.json` に記事用の字幕を追加する。これは所属台帳ではなく記事の正本で、収蔵番号は `tools/gen_exhibit_numbers.py` が `exhibit_numbers.json` に一度だけ発行する。収蔵番号は展示先や ViEW/PoC の一覧とは独立し、再利用しない。

台帳の門は、`examples/poc_*.py` の各 id が ViEW2026 の凍結名簿か `docs/pocs/exhibits.json` のちょうど一方にあることを確認します。既存の ViEW 名簿の行は履歴として残り、新しい一覧へ移すために削除しません。

## English

ViEW2026 is a frozen historical collection. Its `frozen_ids` roster is authoritative; post-ViEW PoCs belong in `docs/pocs/exhibits.json` and are rendered by `tools/gen_poc_pages.py`. Museum captions in `docs/articles/exhibits/poc_captions.json` are article metadata, not a page-membership switch. Accession numbers are issued once by `tools/gen_exhibit_numbers.py` and are independent of the page where an exhibit is listed.
