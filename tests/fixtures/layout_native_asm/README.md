# Layout native assembly negative-control fixture

"rr_layout_kern.h" is the pre-fix header from commit
19f094bbdccd551850d4d8b84205076b61b20a23, immediately before 60db882190 changed
its list-view helpers from structure returns and by-value arguments to caller-owned
storage and pointer arguments.

The fixture preserves the unsafe MinGW AVX fixed-stack move that the assembly gate
must detect. It intentionally contains only this header: the two native C translation
units needed for the test ("realrun_fast.c" and "rr_layouts.c") did not change in that
fix and are copied from the checkout by "tests/test_layout_native_asm.py". Keeping the
negative control in the repository makes the test independent of Git history and
therefore runnable in shallow checkouts.

この fixture は 19f094bbdccd551850d4d8b84205076b61b20a23 の修正前
"rr_layout_kern.h" を固定したものです。assembly gate が検出すべき危険な MinGW AVX
固定スタック move を残します。変更されたのは header だけなので、負の対照に必要な最小限の
fixture はこの一ファイルとし、二つの C 翻訳単位はテスト時に checkout から複製します。これにより
浅い checkout でも Git 履歴を読まずに検証できます。
